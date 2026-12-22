"""Test that adding a factor from the profile cannot be used to log in."""

import datetime
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from webauthn.helpers import bytes_to_base64url

from canaille.app import models
from tests.core.test_auth_otp import generate_otp


@pytest.fixture
def passkey(user, backend):
    if backend.__class__.__name__ == "LDAPBackend":
        pytest.skip("FIDO2 is not supported with LDAP backend")

    credential = models.WebAuthnCredential(
        credential_id=b"credential_id", public_key=b"public_key", sign_count=0
    )
    credential.user = user
    backend.save(credential)
    backend.reload(user)
    return credential


@pytest.fixture(autouse=True)
def configuration(configuration):
    configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["password", "fido2"]
    configuration["CANAILLE"]["JAVASCRIPT"] = True
    configuration["WTF_CSRF_ENABLED"] = False
    return configuration


@pytest.mark.parametrize("logout", ["/logout", "/logout/user"])
@patch("webauthn.verify_authentication_response")
def test_passkey_after_abandoned_enrollment(
    mock_verify, testclient, logged_user, passkey, logout
):
    """Users who stop adding a passkey and log out must use all the factors again."""
    mock_verify.return_value = MagicMock(new_sign_count=1)
    testclient.get("/auth/fido2-setup", status=200)
    testclient.get(logout, status=302)

    testclient.post_json(
        "/auth/fido2",
        {"rawId": bytes_to_base64url(passkey.credential_id)},
        status=302,
    )
    assert not mock_verify.called
    with testclient.session_transaction() as session:
        assert not session.get("sessions")


@pytest.mark.usefixtures("totp_window")
def test_otp_after_abandoned_enrollment(testclient, backend, logged_user):
    """Users who stop adding an OTP and log out must use all the factors again."""
    testclient.app.config["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["password", "otp"]
    secret_token = logged_user.secret_token
    logged_user.secret_token = None
    backend.save(logged_user)
    testclient.get("/profile/user/auth/otp", status=302)
    logged_user.secret_token = secret_token
    backend.save(logged_user)
    testclient.get("/logout/user", status=302)

    testclient.post(
        "/auth/otp", {"otp": generate_otp("TOTP", secret_token)}, status=302
    )
    with testclient.session_transaction() as session:
        assert not session.get("sessions")


def test_logged_in_user_cannot_authenticate_with_an_enrollment(
    testclient, logged_user, passkey
):
    """An enrollment cannot be used to renew the login."""
    testclient.get("/auth/fido2-setup", status=200)
    res = testclient.get("/auth/fido2", status=302)
    assert res.location == "/"


@pytest.mark.parametrize("logout", [True, False])
def test_login_after_abandoned_enrollment(
    testclient, logged_user, admin, passkey, logout
):
    """Users can log in normally after they stopped adding a passkey."""
    testclient.get("/auth/fido2-setup", status=200)
    if logout:
        testclient.get("/logout/user", status=302)

    res = testclient.post("/login", {"login": "admin"}, status=302)
    assert res.location == "/auth/password"
    res = testclient.post("/auth/password", {"password": "admin"}, status=302)
    assert res.location == "/auth/fido2"


@pytest.mark.usefixtures("totp_window")
def test_adding_an_otp_is_not_a_login(testclient, backend, logged_user):
    """The login date and methods do not change when users add an OTP."""
    testclient.app.config["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["password", "otp"]
    logged_user.secret_token = None
    backend.save(logged_user)
    with testclient.session_transaction() as session:
        sessions = session["sessions"]

    testclient.get("/profile/user/auth/otp", status=302)
    testclient.get("/auth/otp-setup", status=200)
    with testclient.session_transaction() as session:
        secret = session["auth"]["data"]["otp_user_secret"]
    res = testclient.post(
        "/auth/otp-setup", {"otp": generate_otp("TOTP", secret)}, status=302
    )
    assert res.location == "/profile/user/auth/otp"

    with testclient.session_transaction() as session:
        assert session["sessions"] == sessions
        assert "auth" not in session
        assert "redirect-after-login" not in session


def test_otp_secret_is_not_shared_between_users(testclient, backend, user, admin):
    """The OTP secret displayed to a user is not displayed to the next one."""
    testclient.app.config["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["password", "otp"]
    secrets = []
    for account, password in (
        (admin, "admin"),
        (user, "correct horse battery staple"),
    ):
        account.secret_token = None
        backend.save(account)
        testclient.post("/login", {"login": account.user_name}, status=302)
        testclient.post("/auth/password", {"password": password}, status=302)
        testclient.get("/auth/otp-setup", status=200)
        with testclient.session_transaction() as session:
            secrets.append(session["auth"]["data"]["otp_user_secret"])

    assert secrets[0] != secrets[1]


@pytest.mark.parametrize("factor", ["otp", "fido2"])
def test_locked_users_cannot_enroll_a_factor(testclient, backend, user, smtpd, factor):
    """Locked users cannot set up a factor during the login."""
    if backend.__class__.__name__ == "LDAPBackend":
        pytest.skip("Neither passkeys nor account locking are tested with LDAP")

    testclient.app.config["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["email", factor]
    user.secret_token = None
    user.lock_date = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    backend.save(user)

    testclient.post("/login", {"login": "user"}, status=302)
    testclient.get("/auth/email", status=200)
    backend.reload(user)
    res = testclient.post("/auth/email", {"otp": user.one_time_password}, status=302)
    assert res.location == f"/auth/{factor}"

    res = testclient.get(f"/auth/{factor}-setup", status=302)
    assert res.location == f"/auth/{factor}"
    res = testclient.get(f"/auth/{factor}", status=302)
    assert res.location == "/login"
