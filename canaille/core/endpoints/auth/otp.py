import datetime

from flask import Blueprint
from flask import abort
from flask import current_app
from flask import flash
from flask import g
from flask import redirect
from flask import request
from flask import session
from flask import url_for

from canaille.app import get_b64encoded_qr_image
from canaille.app.i18n import gettext as _
from canaille.app.templating import render_template
from canaille.backends import Backend
from canaille.core.auth import abort_passcode_authentication
from canaille.core.auth import auth_step
from canaille.core.auth import can_enroll_factor
from canaille.core.auth import clear_passcode_failures
from canaille.core.auth import has_too_many_passcode_failures
from canaille.core.auth import record_passcode_failure
from canaille.core.auth import redirect_to_next_auth_step
from canaille.core.auth import refuse_factor_enrollment
from canaille.core.endpoints.forms import TwoFactorForm

bp = Blueprint("otp", __name__)


@bp.context_processor
def global_processor():
    return {
        "menu": False,
    }


@bp.route("/auth/otp", methods=["GET", "POST"])
@auth_step("otp")
def otp():
    from canaille.app.otp import is_otp_valid

    if g.auth.user and not g.auth.user.secret_token:
        if not can_enroll_factor("otp", has_factor=False):
            return refuse_factor_enrollment()
        return redirect(url_for(".setup"))

    if g.auth.user and has_too_many_passcode_failures(g.auth.user, "otp"):
        return abort_passcode_authentication()

    form = TwoFactorForm(request.form or None)

    if not form.validate_on_submit() or not g.auth.user:
        if not request.form or form.mutated:
            return render_template("core/auth/otp.html", form=form)

        flash(
            _("The passcode you entered is invalid. Please try again."),
            "error",
        )
        current_app.logger.security(f"Failed OTP authentication for {g.auth.user_name}")
        return render_template("core/auth/otp.html", form=form)

    otp_valid, hotp_counter = is_otp_valid(
        form.otp.data,
        current_app.config["CANAILLE"]["OTP_METHOD"],
        g.auth.user.secret_token,
        g.auth.user.hotp_counter,
    )
    if not otp_valid:
        current_app.logger.security(f"Failed OTP authentication for {g.auth.user_name}")
        if record_passcode_failure(g.auth.user, "otp"):
            return abort_passcode_authentication()

        flash(
            _("The passcode you entered is invalid. Please try again."),
            "error",
        )
        return render_template("core/auth/otp.html", form=form)

    clear_passcode_failures(g.auth.user, "otp")
    g.auth.user.last_otp_login = datetime.datetime.now(datetime.UTC)
    g.auth.user.hotp_counter = hotp_counter
    Backend.instance.save(g.auth.user)

    current_app.logger.security(f"Successful OTP authentication for {g.auth.user_name}")
    g.auth.set_step_finished("otp")
    return redirect_to_next_auth_step()


@bp.route("/auth/otp-setup", methods=["GET", "POST"])
def setup():
    if not current_app.features.has_otp:  # pragma: no cover
        abort(404)

    from canaille.app.otp import get_otp_authentication_setup_uri
    from canaille.app.otp import is_otp_valid
    from canaille.app.otp import make_otp_secret

    if not g.auth:
        flash(
            _("Cannot remember the login you attempted to sign in with."),
            "warning",
        )
        return redirect(
            url_for("core.account.profile_settings", edited_user=g.session.user)
            if g.session
            else url_for("core.auth.login")
        )

    has_otp = bool(g.auth.user and g.auth.user.secret_token)
    if not can_enroll_factor("otp", has_factor=has_otp):
        return redirect_to_next_auth_step()

    if "otp_user_secret" not in g.auth.data:
        g.auth.data["otp_user_secret"] = make_otp_secret()

    form = TwoFactorForm(request.form or None)
    uri, secret = get_otp_authentication_setup_uri(
        g.auth.user, g.auth.data["otp_user_secret"]
    )
    base64_qr_image = get_b64encoded_qr_image(uri)

    valid = form.validate_on_submit()
    if not request.form or form.mutated:
        return render_template(
            "core/auth/setup-otp.html",
            secret=secret,
            qr_image=base64_qr_image,
            otp_uri=uri,
            form=form,
            menu=bool(g.session),
        )

    otp_valid, hotp_counter = is_otp_valid(
        form.otp.data,
        current_app.config["CANAILLE"]["OTP_METHOD"],
        g.auth.data["otp_user_secret"],
    )
    if not valid or not otp_valid:
        flash(_("The passcode you entered is invalid. Please try again."), "error")
        return render_template(
            "core/auth/setup-otp.html",
            secret=secret,
            qr_image=base64_qr_image,
            otp_uri=uri,
            form=form,
            menu=bool(g.session),
        )

    g.auth.user.last_otp_login = datetime.datetime.now(datetime.UTC)
    g.auth.user.secret_token = g.auth.data["otp_user_secret"]
    g.auth.user.hotp_counter = hotp_counter
    Backend.instance.save(g.auth.user)

    current_app.logger.security(
        f"OTP authentication factor reset for {g.auth.user.user_name}"
    )
    flash(_("Authenticator application correctly configured."), "success")

    if g.auth.is_enrollment:
        g.auth = None
        session.pop("redirect-after-login", None)
        return redirect(
            url_for("core.account.auth.profile_auth_otp", edited_user=g.session.user)
        )

    g.auth.set_step_finished("otp")
    return redirect_to_next_auth_step()
