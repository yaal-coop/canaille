import datetime
from dataclasses import dataclass
from functools import wraps

from flask import current_app
from flask import flash
from flask import g
from flask import redirect
from flask import session
from flask import url_for

from canaille.app.flask import cache
from canaille.app.i18n import gettext as _
from canaille.app.session import is_user_in_login_history
from canaille.app.session import login_user
from canaille.backends import Backend
from canaille.core.configuration import get_authentication_paths
from canaille.core.models import User

AUTHENTICATION_FACTORS = {}

PASSCODE_MAX_FAILURES = 5
"""Number of wrong passcodes after which a user cannot try passcodes anymore."""

PASSCODE_LOCK_DURATION = datetime.timedelta(minutes=15)
"""How long wrong passcodes are counted after the last one."""


def authentication_paths() -> list[list[str]]:
    """Return the configured authentication paths."""
    return get_authentication_paths(
        current_app.config["CANAILLE"]["AUTHENTICATION_FACTORS"]
    )


def is_factor_configured(factor) -> bool:
    """Indicate whether an authentication path uses the factor."""
    return any(factor in path for path in authentication_paths())


def passkey_path() -> list[str] | None:
    """Return the path that users can start with a passkey, without a login."""
    return next(
        (path for path in authentication_paths() if path[:1] == ["fido2"]), None
    )


def login_path() -> list[str]:
    """Return the path of the users who type their login."""
    paths = authentication_paths()
    return next((path for path in paths if path[:1] != ["fido2"]), paths[0])


def warn_about_weak_passkey_login(app) -> None:
    """Warn when passkeys can replace the other factors without user verification."""
    verification = app.config["CANAILLE"]["FIDO_USER_VERIFICATION"]
    with app.app_context():
        if verification in (None, "required") or not passkey_path():
            return

    app.logger.warning(
        "Users can log in with a passkey as first authentication factor, "
        f"but FIDO_USER_VERIFICATION is '{verification}'. "
        "A stolen security key can be enough to pass this step. "
        "Unset FIDO_USER_VERIFICATION or set it to 'required'."
    )


def needs_password_initialization(user):
    """Whether the user must be sent to the password initialization flow.

    This needs the password recovery feature, as both flows hand out a
    password over a secret sent by mail.
    """
    return (
        user is not None
        and not user.has_password()
        and current_app.features.has_smtp
        and current_app.features.has_password_recovery
    )


def auth_step(step_name=None):
    """Decorate authentication steps and perform basic checks."""

    def wrapper(view_function):
        AUTHENTICATION_FACTORS[step_name] = view_function

        @wraps(view_function)
        def decorator(*args, **kwargs):
            if g.auth and g.auth.is_enrollment:
                g.auth = None

            if not g.auth:
                if g.session:
                    return redirect(url_for("core.account.index"))

                flash(
                    _("Cannot remember the login you attempted to sign in with."),
                    "warning",
                )
                return redirect(url_for("core.auth.login"))

            if (
                isinstance(g.auth.current_step, str)
                and step_name != g.auth.current_step
            ) or (
                isinstance(g.auth.current_step, list)
                and step_name not in g.auth.current_step
            ):
                return redirect_to_next_auth_step()

            return view_function(*args, **kwargs)

        return decorator

    return wrapper


@dataclass
class AuthenticationSession:
    user_name: str | None
    """The user name attempting to log-in.

    It is unset until a passkey identifies the user.
    """

    remaining: list[str]
    """The remaining auth factors to succeed before logging in."""

    achieved: list[str]
    """The achieved auth factors."""

    current_step_start_dt: datetime.datetime | None
    """The time when the current step has been started."""

    current_step_try_dt: datetime.datetime | None
    """The time when the current try of the current step has started."""

    welcome_flash: bool
    """Display a welcom flash when users are logged in."""

    data: dict[str, str]
    """Custom auth factor data."""

    template: str | None = None
    """Path to base template for authentication pages."""

    known_user: bool = False
    """Whether the user has already logged-in on this device."""

    remember: bool = True
    """Whether to create permanent session and add to login history."""

    ui_locales: str | None = None
    """Space-separated list of preferred UI languages."""

    user_id: str | None = None
    """The identifier of the user, when a passkey identified them."""

    _user: User | None = None

    def __init__(
        self,
        user_name=None,
        remaining=None,
        achieved=None,
        current_step_start_dt=None,
        current_step_try_dt=None,
        welcome_flash=None,
        data=None,
        template=None,
        known_user=None,
        remember=None,
        ui_locales=None,
        user_id=None,
    ):
        self.user_name = user_name
        self.user_id = user_id
        self.data = data or {}
        self.template = template or "core/auth/base.html"
        self.welcome_flash = welcome_flash if welcome_flash is not None else True
        self.known_user = known_user or is_user_in_login_history(user_name)
        self.remember = remember if remember is not None else True
        self.ui_locales = ui_locales
        self.reset_auth_steps(
            remaining, achieved, current_step_start_dt, current_step_try_dt
        )

    def reset_auth_steps(
        self,
        remaining=None,
        achieved=None,
        current_step_start_dt=None,
        current_step_try_dt=None,
    ) -> None:
        self.remaining = remaining or list(login_path())
        self.achieved = achieved or []
        self.current_step_start_dt = current_step_start_dt or None
        self.current_step_try_dt = current_step_try_dt or None

    def serialize(self):
        payload = {
            "user_name": self.user_name,
            "welcome_flash": self.welcome_flash,
            "remaining": self.remaining,
            "known_user": self.known_user,
            "remember": self.remember,
            "template": self.template,
        }

        if self.current_step_start_dt:
            payload["current_step_start_dt"] = self.current_step_start_dt.isoformat()

        if self.current_step_try_dt:
            payload["current_step_try_dt"] = self.current_step_try_dt.isoformat()

        if self.achieved:
            payload["achieved"] = self.achieved

        if self.data:
            payload["data"] = self.data

        if self.ui_locales:
            payload["ui_locales"] = self.ui_locales

        if self.user_id:
            payload["user_id"] = self.user_id

        return payload

    @classmethod
    def deserialize(cls, payload):
        if "current_step_start_dt" in payload:
            payload["current_step_start_dt"] = datetime.datetime.fromisoformat(
                payload["current_step_start_dt"]
            )

        if "current_step_try_dt" in payload:
            payload["current_step_try_dt"] = datetime.datetime.fromisoformat(
                payload["current_step_try_dt"]
            )

        return cls(**payload)

    @classmethod
    def load(cls):
        if "auth" in session:
            return AuthenticationSession.deserialize(session.pop("auth"))

    @classmethod
    def update(cls, **kwargs):
        """Update existing AuthenticationSession from g.auth or create a new one with given parameters."""
        if g.auth and not g.auth.is_enrollment:
            # Update existing session with new parameters
            for key, value in kwargs.items():
                setattr(g.auth, key, value)
            if "user_name" in kwargs:
                # Never reuse for a user what was generated for another one.
                g.auth.data.pop("otp_user_secret", None)
                g.auth.data.pop("fido_challenge", None)
                g.auth.known_user = is_user_in_login_history(g.auth.user_name)
            return g.auth
        else:
            # Create new session
            return cls(**kwargs)

    def save(self) -> None:
        session["auth"] = self.serialize()

    @property
    def is_enrollment(self) -> bool:
        """Whether a logged-in user is adding a factor from their profile.

        Such a session skips the other factors, so it must never be used to log in.
        """
        return bool(self.data.get("enrollment"))

    @property
    def current_step(self):
        return self.remaining[0] if self.remaining else None

    @property
    def user(self):
        if self._user or self.user_name is None:
            return self._user

        if self.user_id:
            from canaille.app import models

            self._user = Backend.instance.get(models.User, id=self.user_id)
        else:
            self._user = get_user_from_login(self.user_name)
        return self._user

    def identify(self, user) -> None:
        """Set the user, when a passkey identified them."""
        self.user_name = user.user_name
        self.user_id = user.id
        self.known_user = is_user_in_login_history(user.user_name)
        self._user = user

    def set_step_started(self) -> None:
        self.current_step_start_dt = datetime.datetime.now(datetime.UTC)
        self.current_step_try_dt = self.current_step_start_dt

    def is_current_step(self, step) -> bool:
        if isinstance(self.current_step, list):
            return step in self.current_step
        return step == self.current_step

    def set_step_finished(self, step) -> None:
        if not self.is_current_step(step):
            raise ValueError(f"'{step}' is not the current authentication step")

        self.achieved.append(step)
        self.remaining.pop(0)


def _has_factor(user, factor) -> bool:
    match factor:
        case "password":
            return user.has_password()
        case "otp":
            return bool(user.secret_token)
        case "email":
            return bool(user.emails)
        case "sms":
            return bool(user.phone_numbers)
        case "fido2":
            return current_app.features.has_fido and user.has_webauthn_credential()
    return False


def _can_complete_a_path(user) -> bool:
    return any(
        all(_has_factor(user, factor) for factor in path)
        for path in authentication_paths()
    )


def can_enroll_factor(step, has_factor) -> bool:
    """Indicate whether the user of the authentication session can enroll a factor.

    Logged-in users can enroll factors on their own account from their profile.
    During the login, users can only enroll their first factor of a kind,
    at the matching step, after another step succeeded.
    Users who can already log in with another path cannot enroll factors during
    the login. Else a stolen password would be enough to skip their passkey.
    """
    if not g.auth.user or not g.auth.is_current_step(step):
        return False

    if current_app.features.has_account_lockability and g.auth.user.locked:
        return False

    if g.auth.is_enrollment:
        return bool(g.session) and g.session.user.id == g.auth.user.id

    return (
        bool(g.auth.achieved)
        and not has_factor
        and not _can_complete_a_path(g.auth.user)
    )


def refuse_factor_enrollment():
    """End the login of a user who has no factor of a kind and cannot enroll one."""
    current_app.logger.security(
        f"Authentication factor enrollment refused for {g.auth.user_name}"
    )
    if _can_complete_a_path(g.auth.user):
        message = _(
            "This authentication method is not set up for your account. "
            "Please use another method to log in."
        )
    else:
        message = _(
            "This authentication method is not set up for your account. "
            "Please contact your administrator."
        )
    del g.auth
    flash(message, "error")
    return redirect(url_for("core.auth.login"))


def _passcode_failures_key(user, kind):
    return f"passcode-failures:{kind}:{user.id}"


def has_too_many_passcode_failures(user, kind) -> bool:
    """Indicate whether the user made too many wrong passcodes of a kind recently.

    The ``otp`` kind is for authenticator applications. The ``code`` kind is for
    the codes sent by email or SMS, for the login and for the password reset.
    """
    failures = cache.get(_passcode_failures_key(user, kind)) or 0
    return failures >= PASSCODE_MAX_FAILURES


def record_passcode_failure(user, kind) -> bool:
    """Count a wrong passcode, and indicate whether the user made too many."""
    key = _passcode_failures_key(user, kind)
    failures = (cache.get(key) or 0) + 1
    cache.set(key, failures, timeout=int(PASSCODE_LOCK_DURATION.total_seconds()))
    return failures >= PASSCODE_MAX_FAILURES


def clear_passcode_failures(user, kind) -> None:
    cache.delete(_passcode_failures_key(user, kind))


def refuse_passcode(user_name):
    """Refuse a passcode after too many wrong ones."""
    current_app.logger.security(f"Too many wrong passcodes for {user_name}")
    flash(_("Too many failed attempts. Please try again later."), "error")
    return redirect(url_for("core.auth.login"))


def abort_passcode_authentication():
    """End the login after too many wrong passcodes."""
    user_name = g.auth.user_name
    del g.auth
    return refuse_passcode(user_name)


def redirect_to_next_auth_step():
    if not g.auth.remaining:
        login_user(g.auth.user, remember=g.auth.remember)

        redirection = session.pop("redirect-after-login", None)
        if g.auth.welcome_flash and not redirection:
            flash(
                _("Connection successful. Welcome %(user)s", user=g.session.user.name),
                "success",
            )

        current_app.logger.security(f"Successful authentication for {g.auth.user_name}")

        del g.auth
        return redirect(redirection or url_for("core.account.index"))

    try:
        func = AUTHENTICATION_FACTORS[g.auth.current_step]
    except KeyError:
        del g.auth
        flash(
            _(
                "An error happened during your authentication process. Please try again."
            ),
            "error",
        )
        return redirect(url_for("core.auth.login"))

    g.auth.set_step_started()
    return redirect(url_for(f"core.auth.{g.auth.current_step}.{func.__name__}"))


def get_user_from_login(login=None):
    from canaille.app import models

    login_attributes = current_app.config["CANAILLE"]["LOGIN_ATTRIBUTES"]

    if isinstance(login_attributes, list):
        for attr_name in login_attributes:
            if user := Backend.instance.get(models.User, **{attr_name: login}):
                return user

    if isinstance(login_attributes, dict):
        for attr_name, template in login_attributes.items():
            login_value = current_app.jinja_env.from_string(template).render(
                login=login
            )
            if user := Backend.instance.get(models.User, **{attr_name: login_value}):
                return user

    return None


def login_placeholder():
    """Build a placeholder string for the login form, based on the attributes users can use to identify themselves."""
    default_values = {
        "formatted_name": _("John Doe"),
        "user_name": _("jdoe"),
        "emails": _("john.doe@example.com"),
    }
    placeholders = [
        default_values[attr_name]
        for attr_name in current_app.config["CANAILLE"]["LOGIN_ATTRIBUTES"]
        if default_values.get(attr_name)
    ]
    return _(" or ").join(placeholders)
