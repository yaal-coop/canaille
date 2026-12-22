import datetime
import uuid

from flask import Blueprint
from flask import abort
from flask import current_app
from flask import flash
from flask import g
from flask import jsonify
from flask import redirect
from flask import request
from flask import session
from flask import url_for
from flask_wtf.csrf import CSRFError

from canaille.app import models
from canaille.app.i18n import gettext as _
from canaille.app.templating import render_template
from canaille.backends import Backend
from canaille.core.auth import AuthenticationSession
from canaille.core.auth import auth_step
from canaille.core.auth import can_enroll_factor
from canaille.core.auth import passkey_path
from canaille.core.auth import redirect_to_next_auth_step
from canaille.core.auth import refuse_factor_enrollment

bp = Blueprint("fido2", __name__)


@bp.errorhandler(CSRFError)
def csrf_error(error):
    """Return CSRF errors as JSON, so the WebAuthn script can display them."""
    return jsonify(
        {"success": False, "error": _("This page has expired. Please reload it.")}
    ), 400


@bp.context_processor
def global_processor():
    show_menu = bool(
        g.get("session") and g.get("auth") and g.session.user == g.auth.user
    )
    return {
        "menu": show_menu,
    }


@bp.route("/auth/passkey")
def passkey():
    """Start a login with a passkey, without asking for a login."""
    path = passkey_path()
    if not current_app.features.has_fido or not path:
        abort(404)

    g.auth = AuthenticationSession.update(user_name=None, user_id=None)
    g.auth.reset_auth_steps(remaining=list(path))
    return redirect_to_next_auth_step()


@bp.route("/auth/fido2", methods=("GET", "POST"))
@auth_step("fido2")
def webauthn():
    if not current_app.features.has_fido:
        abort(404)

    if g.auth.user and not g.auth.user.has_webauthn_credential():
        if not can_enroll_factor("fido2", has_factor=False):
            return refuse_factor_enrollment()
        return redirect(url_for(".setup"))

    if request.method == "GET":
        return generate_auth_options()

    return verify_auth_response()


def generate_auth_options():
    """Generate WebAuthn authentication options (challenge)."""
    from webauthn import generate_authentication_options
    from webauthn import options_to_json
    from webauthn.helpers.bytes_to_base64url import bytes_to_base64url
    from webauthn.helpers.structs import PublicKeyCredentialDescriptor

    from canaille.app.fido import deserialize_transports
    from canaille.app.fido import get_fake_credential
    from canaille.app.fido import get_rp_id
    from canaille.app.fido import get_user_verification

    rp_id = get_rp_id()

    if g.auth.user_name is None:
        allowed_credentials = []
    elif not g.auth.user:
        allowed_credentials = [get_fake_credential(g.auth.user_name)]
    else:
        allowed_credentials = [
            PublicKeyCredentialDescriptor(
                id=credential.credential_id,
                transports=deserialize_transports(credential.transports)
                if credential.transports
                else None,
            )
            for credential in g.auth.user.webauthn_credentials
        ]

    timeout_ms = int(
        current_app.config["CANAILLE"]["FIDO_TIMEOUT"].total_seconds() * 1000
    )
    options = generate_authentication_options(
        rp_id=rp_id,
        timeout=timeout_ms,
        allow_credentials=allowed_credentials,
        user_verification=get_user_verification(is_first_factor=not g.auth.achieved),
    )

    g.auth.data["fido_challenge"] = bytes_to_base64url(options.challenge)
    g.auth.save()

    return render_template(
        "core/auth/fido.html",
        options_json=options_to_json(options),
        auto_authenticate=g.auth.user_name is None,
    )


def find_credential(credential_id, credential_data):
    """Find the passkey used for the authentication.

    When the user is not identified yet, the passkey tells who they are.
    Per WebAuthn Level 3 §7.2, the user handle must then match the owner of the passkey.
    """
    from webauthn.helpers.base64url_to_bytes import base64url_to_bytes

    if g.auth.user_name is not None:
        credentials = g.auth.user.webauthn_credentials if g.auth.user else []
        return next((c for c in credentials if c.credential_id == credential_id), None)

    credential = Backend.instance.get(
        models.WebAuthnCredential, credential_id=credential_id
    )
    if not credential:
        return None

    try:
        user_handle = base64url_to_bytes(credential_data["response"]["userHandle"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return None

    return credential if user_handle == credential.user.id.encode("utf-8") else None


def verify_auth_response():
    """Verify WebAuthn authentication response."""
    from webauthn import verify_authentication_response
    from webauthn.helpers.base64url_to_bytes import base64url_to_bytes
    from webauthn.helpers.exceptions import InvalidAuthenticationResponse
    from webauthn.helpers.structs import UserVerificationRequirement

    from canaille.app.fido import get_origin
    from canaille.app.fido import get_rp_id
    from canaille.app.fido import get_user_verification

    challenge = g.auth.data.get("fido_challenge")
    if not challenge:
        return jsonify({"success": False, "error": "No challenge found"}), 400

    credential_data = request.get_json()
    if not credential_data:
        return jsonify({"success": False, "error": "Invalid JSON"}), 400

    try:
        credential_raw_id = base64url_to_bytes(credential_data["rawId"])
    except (KeyError, ValueError) as e:
        return jsonify({"success": False, "error": f"Invalid credential ID: {e}"}), 400

    credential = find_credential(credential_raw_id, credential_data)
    if not credential:
        return jsonify({"success": False, "error": "Credential not found"}), 400

    user = credential.user
    user_verification = get_user_verification(is_first_factor=not g.auth.achieved)
    try:
        verification = verify_authentication_response(
            credential=credential_data,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=get_rp_id(),
            expected_origin=get_origin(),
            credential_public_key=credential.public_key,
            credential_current_sign_count=credential.sign_count,
            require_user_verification=user_verification
            == UserVerificationRequirement.REQUIRED,
        )
    except InvalidAuthenticationResponse as e:
        current_app.logger.security(
            f"Failed WebAuthn authentication for {user.user_name}: {e}"
        )
        return jsonify({"success": False, "error": str(e)}), 400

    if current_app.features.has_account_lockability and user.locked:
        current_app.logger.security(
            f"Failed WebAuthn authentication for {user.user_name}: the account is locked"
        )
        return jsonify(
            {"success": False, "error": _("Your account has been locked.")}
        ), 400

    if g.auth.user_name is None:
        g.auth.identify(user)

    credential.sign_count = verification.new_sign_count
    credential.last_used_at = datetime.datetime.now(datetime.UTC)
    Backend.instance.save(credential)

    current_app.logger.security(
        f"Successful WebAuthn authentication for {g.auth.user_name}"
    )
    g.auth.set_step_finished("fido2")

    redirect_response = redirect_to_next_auth_step()
    return jsonify({"success": True, "redirect": redirect_response.location})


@bp.route("/auth/fido2-setup", methods=("GET", "POST"))
def setup():
    """Register a new WebAuthn credential during authentication flow."""
    if not current_app.features.has_fido:
        abort(404)

    if not g.auth and g.get("session"):
        session["redirect-after-login"] = url_for(
            "core.account.auth.profile_auth_fido2",
            edited_user=g.session.user,
        )
        g.auth = AuthenticationSession(
            user_name=g.session.user.user_name,
            welcome_flash=False,
            remaining=["fido2"],
            data={"enrollment": True},
        )
        g.auth.save()

    has_credential = bool(
        g.auth and g.auth.user and g.auth.user.has_webauthn_credential()
    )
    if not g.auth or not can_enroll_factor("fido2", has_factor=has_credential):
        if request.method == "POST":
            return jsonify({"success": False, "error": "Invalid session"}), 400

        if not g.auth:
            return redirect(url_for("core.auth.login"))

        return redirect_to_next_auth_step()

    if request.method == "GET":
        return generate_registration_options_view()

    return verify_registration_response_view()


def generate_registration_options_view():
    """Generate WebAuthn registration options."""
    from webauthn import generate_registration_options
    from webauthn import options_to_json
    from webauthn.helpers.bytes_to_base64url import bytes_to_base64url
    from webauthn.helpers.structs import AttestationConveyancePreference
    from webauthn.helpers.structs import AuthenticatorSelectionCriteria
    from webauthn.helpers.structs import PublicKeyCredentialDescriptor
    from webauthn.helpers.structs import ResidentKeyRequirement

    from canaille.app.fido import deserialize_transports
    from canaille.app.fido import get_rp_id
    from canaille.app.fido import get_rp_name
    from canaille.app.fido import get_user_verification

    if not g.auth.user:
        abort(400)

    max_credentials = current_app.config["CANAILLE"]["FIDO_MAX_CREDENTIALS"]
    if len(g.auth.user.webauthn_credentials) >= max_credentials:
        flash(
            _(
                "Maximum number of passkeys reached ({max}). Please remove one before adding another."
            ).format(max=max_credentials),
            "error",
        )
        return redirect(
            url_for(
                "core.account.auth.profile_auth_fido2",
                edited_user=g.auth.user,
            )
        )

    rp_id = get_rp_id()
    rp_name = get_rp_name()

    exclude_credentials = []
    for credential in g.auth.user.webauthn_credentials:
        transports = (
            deserialize_transports(credential.transports)
            if credential.transports
            else None
        )
        descriptor = PublicKeyCredentialDescriptor(
            id=credential.credential_id, transports=transports
        )
        exclude_credentials.append(descriptor)

    timeout_ms = int(
        current_app.config["CANAILLE"]["FIDO_TIMEOUT"].total_seconds() * 1000
    )
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name=rp_name,
        user_id=g.auth.user.id.encode("utf-8"),
        user_name=g.auth.user.user_name,
        user_display_name=g.auth.user.display_name or g.auth.user.user_name,
        timeout=timeout_ms,
        attestation=AttestationConveyancePreference(
            current_app.config["CANAILLE"]["FIDO_ATTESTATION"]
        ),
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED if passkey_path() else None,
            user_verification=get_user_verification(
                is_first_factor=bool(passkey_path())
            ),
        ),
        exclude_credentials=exclude_credentials if exclude_credentials else None,
    )

    g.auth.data["fido_challenge"] = bytes_to_base64url(options.challenge)
    g.auth.save()

    return render_template(
        "core/auth/fido-setup.html",
        options_json=options_to_json(options),
    )


def verify_registration_response_view():
    """Verify WebAuthn registration response and create credential."""
    from webauthn import verify_registration_response
    from webauthn.helpers.base64url_to_bytes import base64url_to_bytes
    from webauthn.helpers.exceptions import InvalidRegistrationResponse
    from webauthn.helpers.structs import UserVerificationRequirement

    from canaille.app.fido import get_origin
    from canaille.app.fido import get_rp_id
    from canaille.app.fido import get_user_verification
    from canaille.app.fido import serialize_transports

    challenge = g.auth.data.get("fido_challenge")

    if not challenge or not g.auth.user:
        return jsonify({"success": False, "error": "Invalid session"}), 400

    max_credentials = current_app.config["CANAILLE"]["FIDO_MAX_CREDENTIALS"]
    if len(g.auth.user.webauthn_credentials) >= max_credentials:
        return (
            jsonify(
                {
                    "success": False,
                    "error": f"Maximum number of passkeys reached ({max_credentials})",
                }
            ),
            400,
        )

    credential_data = request.get_json()
    if not credential_data:
        return jsonify({"success": False, "error": "Invalid JSON"}), 400

    credential_response = credential_data.get("credential")
    if not credential_response:
        return jsonify({"success": False, "error": "Missing credential data"}), 400

    try:
        verification = verify_registration_response(
            credential=credential_response,
            expected_challenge=base64url_to_bytes(challenge),
            expected_origin=get_origin(),
            expected_rp_id=get_rp_id(),
            require_user_verification=get_user_verification(
                is_first_factor=bool(passkey_path())
            )
            == UserVerificationRequirement.REQUIRED,
        )
    except InvalidRegistrationResponse as e:
        current_app.logger.security(
            f"Failed WebAuthn registration for {g.auth.user_name}: {e}"
        )
        return jsonify({"success": False, "error": str(e)}), 400

    credential = models.WebAuthnCredential()
    credential.credential_id = verification.credential_id
    credential.public_key = verification.credential_public_key
    credential.sign_count = verification.sign_count
    aaguid = verification.aaguid
    if aaguid is not None:
        if isinstance(aaguid, str):
            aaguid = uuid.UUID(aaguid).bytes
        elif hasattr(aaguid, "bytes"):
            aaguid = aaguid.bytes
    credential.aaguid = aaguid
    credential.transports = serialize_transports(
        credential_response.get("response", {}).get("transports", [])
    )
    credential.name = _("My passkey")
    credential.created_at = datetime.datetime.now(datetime.UTC)
    credential.user = g.auth.user

    Backend.instance.save(credential)

    current_app.logger.security(
        f"WebAuthn credential registered for {g.auth.user_name}"
    )
    flash(_("Passkey successfully registered."), "success")

    if g.auth.is_enrollment:
        g.auth = None
        session.pop("auth", None)
        session.pop("redirect-after-login", None)
        redirect_url = url_for(
            "core.account.auth.profile_auth_fido2",
            edited_user=g.session.user,
        )
    else:
        g.auth.set_step_finished("fido2")
        redirect_response = redirect_to_next_auth_step()
        redirect_url = redirect_response.location

    return jsonify({"success": True, "redirect": redirect_url})
