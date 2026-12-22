import datetime
import importlib.util
import ipaddress
import smtplib
from enum import StrEnum
from typing import Literal
from typing import Self

from pydantic import DirectoryPath
from pydantic import Field
from pydantic import ValidationInfo
from pydantic import field_validator
from pydantic import model_validator

from canaille.app.configuration import BaseModel
from canaille.app.configuration import CommaSeparatedList

DEFAULT_SMTP_PORT = 25


def get_authentication_paths(factors: list[str] | list[list[str]]) -> list[list[str]]:
    """Return the authentication paths, for a single path or a list of paths."""
    if factors and isinstance(factors[0], list):
        return factors
    return [factors]


class SMTPSettings(BaseModel):
    """The SMTP configuration. Belong in the ``CANAILLE.SMTP`` namespace.

    If unset, mail related features will be disabled, such as mail verification or
    password recovery emails.

    By default, Canaille will try to send mails from localhost without
    authentication.
    """

    HOST: str | None = "localhost"
    """The SMTP host."""

    PORT: int | None = DEFAULT_SMTP_PORT
    """The SMTP port."""

    TLS: bool | None = False
    """Whether to use TLS to connect to the SMTP server."""

    SSL: bool | None = False
    """Whether to use SSL to connect to the SMTP server."""

    LOGIN: str | None = None
    """The SMTP login."""

    PASSWORD: str | None = None
    """The SMTP password."""

    FROM_ADDR: str | None = None
    """The sender for Canaille mails.

    Some mail provider might require a valid sender address.
    """

    @classmethod
    def default_smtp_config(cls):
        """Attempt to connect to a local SMTP server without authentication.

        If it succeeds, then use it as default SMTP configuration.
        """
        try:
            conn = smtplib.SMTP("localhost", DEFAULT_SMTP_PORT)
            conn.ehlo()
            config = SMTPSettings(HOST="localhost", PORT=DEFAULT_SMTP_PORT)
            conn.quit()
            return config

        except (OSError, smtplib.SMTPException):
            return None


class SMPPSettings(BaseModel):
    """The SMPP configuration. Belong in the ``CANAILLE.SMPP`` namespace.

    If not set, sms related features such as sms one-time passcodes will be disabled.
    """

    HOST: str | None = "localhost"
    """The SMPP host."""

    PORT: int | None = 2775
    """The SMPP port. Use 8775 for SMPP over TLS (recommended)."""

    LOGIN: str | None = None
    """The SMPP login."""

    PASSWORD: str | None = None
    """The SMPP password."""


class Permission(StrEnum):
    """The permissions that can be assigned to users.

    The permissions are intended to be used in :attr:`ACLSettings <canaille.core.configuration.ACLSettings.PERMISSIONS>`.
    """

    EDIT_SELF = "edit_self"
    """Allows users to edit their own profile."""

    USE_OIDC = "use_oidc"
    """Allows OpenID Connect authentication."""

    MANAGE_OIDC = "manage_oidc"
    """Allows OpenID Connect client managements."""

    MANAGE_USERS = "manage_users"
    """Allows other users management."""

    MANAGE_ALL_GROUPS = "manage_all_groups"
    """Allows edition and creation of all groups (administrator permission)."""

    MANAGE_OWN_GROUPS = "manage_own_groups"
    """Allows users to create their own groups and manage groups they own."""

    MANAGE_OWN_CLIENTS = "manage_own_clients"
    """Allows users to create their own OIDC clients and manage clients they own."""

    DELETE_ACCOUNT = "delete_account"
    """Allows users to delete their account.

    If used with :attr:`~canaille.core.configuration.Permission.MANAGE_USERS`, users can delete any account.
    """

    IMPERSONATE_USERS = "impersonate_users"
    """Allows users to take the identity of another user."""


class ACLSettings(BaseModel):
    """Access Control List settings. Belong in the ``CANAILLE.ACL`` namespace.

    You can define access controls that define what users can do on canaille.
    An access control consists in a :attr:`FILTER` to match users, a list of :attr:`PERMISSIONS`
    matched users will be able to perform, and fields users will be able
    to :attr:`READ` and :attr:`WRITE`. Users matching several filters will cumulate permissions.
    """

    PERMISSIONS: list[Permission] = [
        Permission.EDIT_SELF,
        Permission.USE_OIDC,
        Permission.MANAGE_OWN_GROUPS,
    ]
    """A list of :class:`Permission` users in the access control will be able
    to manage.

    By default, users can edit their own profile, use OpenID Connect, and manage their own groups.

    For example:

    .. code-block:: toml

        PERMISSIONS = [
            "manage_users",
            "manage_all_groups",
            "manage_oidc",
            "delete_account",
            "impersonate_users",
        ]
    """

    READ: list[str] = [
        "user_name",
        "groups",
        "lock_date",
    ]
    """A list of :class:`~canaille.core.models.User` attributes that users in
    the ACL will be able to read."""

    WRITE: list[str] = [
        "photo",
        "given_name",
        "family_name",
        "display_name",
        "password",
        "phone_numbers",
        "emails",
        "profile_url",
        "formatted_address",
        "street",
        "postal_code",
        "locality",
        "region",
        "preferred_language",
        "employee_number",
        "department",
        "title",
        "organization",
    ]
    """A list of :class:`~canaille.core.models.User` attributes that users in
    the ACL will be able to edit."""

    @field_validator("READ")
    def validate_read_values(
        cls,
        read: list[str],
        info: ValidationInfo,
    ) -> list[str]:
        from canaille.core.models import User

        assert all(field in User.attributes for field in read)
        return read

    @field_validator("WRITE")
    def validate_write_values(
        cls,
        write: list[str],
        info: ValidationInfo,
    ) -> list[str]:
        from canaille.core.models import User

        assert all(field in User.attributes for field in write)
        return write

    FILTER: dict[str, str] | list[dict[str, str]] | None = None
    """:attr:`FILTER` can be:

    - :py:data:`None`, in which case all the users will match this access control
    - a mapping where keys are user attributes name and the values those user
      attribute values. All the values must be matched for the user to be part
      of the access control.
    - a list of those mappings. If a user values match at least one mapping,
      then the user will be part of the access control

    Here are some examples:

    .. code-block:: rst

        FILTER = {user_name = 'admin'}
        FILTER = [
            {groups = 'admin},
            {groups = 'moderators'},
        ]
    """

    @classmethod
    def default_config(cls):
        return {
            "DEFAULT": ACLSettings(),
            "ADMIN": ACLSettings(
                PERMISSIONS=[
                    Permission.MANAGE_OIDC,
                    Permission.MANAGE_USERS,
                    Permission.MANAGE_ALL_GROUPS,
                    Permission.DELETE_ACCOUNT,
                    Permission.IMPERSONATE_USERS,
                ],
                WRITE=["groups", "lock_date"],
                FILTER=[
                    {"user_name": "admin"},
                    {"groups": "admin"},
                ],
            ),
        }


class OTPMethod(StrEnum):
    TOTP = "TOTP"
    """Time-based one time password."""

    HOTP = "HOTP"
    """HMAC-based one time password."""


class CoreSettings(BaseModel):
    """The settings from the ``CANAILLE`` namespace.

    Those are all the configuration parameters that controls the
    behavior of Canaille.
    """

    NAME: str = "Canaille"
    """Your organization name.

    Used for display purpose.
    """

    @staticmethod
    def default_database_config():
        try:
            import sqlalchemy  # noqa: F401

            return "sql"
        except ImportError:
            return "memory"

    DATABASE: str = Field(
        ...,
        examples=["memory", "sql", "ldap"],
        default_factory=default_database_config,
    )
    """The database backend to use.

    Default is "sql" if available, else "memory"."""

    LOGO: str | None = "/static/img/canaille-head.webp"
    """The logo of your organization, this is useful to make your organization
    recognizable on login screens."""

    FAVICON: str | None = "/static/img/canaille-c.webp"
    """You favicon.

    If unset and :attr:`LOGO` is set, then the logo will be used.
    """

    THEME: DirectoryPath | None = None
    """A path to a theme.

    See the :doc:`theming documentation </howtos/theming>` for more details.
    """

    LANGUAGE: str | None = None
    """If a language code is set, it will be used for every user.

    If unset, the language is guessed according to the users browser.
    """

    TIMEZONE: str | None = None
    """The timezone in which datetimes will be displayed to the users (e.g.
    ``CEST``).

    If unset, the server timezone will be used.
    """

    SENTRY_DSN: str | None = None
    """A `Sentry <https://sentry.io>`_ DSN to collect the exceptions.

    This is useful for tracking errors in test and production environments.
    """

    FORCE_HTTPS: bool = False
    """Whether to force the rediction of http requests to https."""

    JAVASCRIPT: bool = True
    """Enables Javascript to smooth the user experience."""

    HTMX: bool = True
    """Accelerates webpages loading with asynchronous requests."""

    EMAIL_CONFIRMATION: bool | None = None
    """If :py:data:`True`, users will need to click on a confirmation link sent
    by email when they want to add a new email.

    By default, this is true
    if ``SMTP`` is configured, else this is false. If explicitly set to true
    and ``SMTP`` is disabled, the email field will be read-only.
    """

    ENABLE_REGISTRATION: bool = False
    """If :py:data:`True`, then users can freely create an account at this
    instance.

    If email verification is available, users must confirm their email
    before the account is created.
    """

    LOGIN_ATTRIBUTES: list[str] | dict[str, str] = ["user_name", "emails"]
    """The attributes users can use to identify themselves,
    generally a combination of :attr:`~canaille.core.models.User.user_name`,
    :attr:`~canaille.core.models.User.emails` and
    :attr:`~canaille.core.models.User.phone_numbers`.

    - When this is a :class:`list`, it expects the attribute names to match.
    - When this is a :class:`dict`, keys are expected to be the attribute names to match,
      and values are a :doc:`jinja:index` string with a ``login`` variable available.
      This can be used to tune the user input, and for example remove a domain name.

    .. code-block:: toml

        LOGIN_ATTRIBUTES = ["user_name", "emails"]
        LOGIN_ATTRIBUTES = {user_name = "{{ login | replace('@example.org', '') }}", emails = "{{ login }}"}
    """

    HIDE_INVALID_LOGINS: bool = True
    """If :py:data:`True`, when users try to sign in with an invalid login, a
    message is shown indicating that the password is wrong, but does not give a
    clue whether the login exists or not.

    If :py:data:`False`,
    when a user tries to sign in with an invalid login, a message is shown
    indicating that the login does not exist.
    """

    ENABLE_PASSWORD_RECOVERY: bool = True
    """If :py:data:`False`, then users cannot ask for a password recovery link
    by email."""

    ENABLE_INTRUDER_LOCKOUT: bool = False
    """If :py:data:`True`, then users will have to wait for an increasingly
    long time between each failed login attempt."""

    AUTHENTICATION_FACTORS: list[str] | list[list[str]] = ["password"]
    """The authentication factors.

    Users will need to authenticate with factors in the order of this list.
    For instance, this will show a password form and then ask for a one-time passcode:

    Valid factors are ``password``, ``otp``, ``email``, ``sms`` and ``fido2``.

    .. code-block:: toml

        AUTHENTICATION_FACTORS = ["password", "otp"]

    This can also be a list of paths. Users log in when they complete one path.
    For instance, users can log in with a password and a one-time passcode,
    or with a passkey only:

    .. code-block:: toml

        AUTHENTICATION_FACTORS = [["password", "otp"], ["fido2"]]

    When a path starts with ``fido2``, the login page has a button to log in
    with a passkey, without typing a login. Users who type their login follow
    the other path. There can be one path that starts with ``fido2``,
    and one path that starts with another factor.
    """

    @field_validator("AUTHENTICATION_FACTORS", mode="after")
    @classmethod
    def validate_authentication_paths(
        cls, value: list[str] | list[list[str]]
    ) -> list[str] | list[list[str]]:
        """Refuse the empty paths and the paths that users cannot choose."""
        paths = get_authentication_paths(value)
        if not all(paths):
            raise ValueError("Authentication paths cannot be empty")

        passkey_paths = [path for path in paths if path[0] == "fido2"]
        if len(passkey_paths) > 1 or len(paths) - len(passkey_paths) > 1:
            raise ValueError(
                "There can be only one authentication path that starts with 'fido2', "
                "and one that starts with another factor"
            )

        return value

    OTP_METHOD: OTPMethod = OTPMethod.TOTP
    """The OTP method to use if ``otp`` is set in :attr:`~canaille.core.configuration.CoreSettings.AUTHENTICATION_FACTORS`.
    If set to ``TOTP``, the application will use time-based one-time passcodes,
    If set to ``HOTP``, the application will use HMAC-based one-time passcodes."""

    TOTP_LIFETIME: datetime.timedelta = datetime.timedelta(seconds=30)
    """The validity period for TOTP codes.

    Should be provided in ISO8601 duration format (e.g., "PT30S" for 30 seconds, "PT1M" for 1 minute)."""

    FIDO_TIMEOUT: datetime.timedelta = datetime.timedelta(seconds=60)
    """Timeout for FIDO2/WebAuthn operations."""

    FIDO_USER_VERIFICATION: Literal["required", "preferred", "discouraged"] | None = (
        None
    )
    """User verification requirement for FIDO2/WebAuthn.

    - ``required``: User verification (PIN/biometric) is required.
    - ``preferred``: User verification is preferred but not required.
    - ``discouraged``: User verification should not be used.

    If unset, user verification is required when ``fido2`` is the first
    authentication factor, and preferred when it comes after another factor.
    Without user verification, a stolen security key is enough to pass this step."""

    FIDO_ATTESTATION: Literal["none", "indirect", "direct"] = "none"
    """Attestation conveyance preference for FIDO2/WebAuthn.

    Attestation allows the server to verify the authenticator's identity
    (manufacturer, model) during registration. This is useful in high-security
    environments where only specific certified authenticators should be allowed.

    - ``none``: No attestation requested. The server cannot identify the
      authenticator type. Most privacy-preserving option, recommended for
      most use cases.
    - ``indirect``: Anonymized attestation. The authenticator may provide
      manufacturer information without revealing the exact model.
    - ``direct``: Full attestation. The authenticator provides a signed
      certificate identifying its manufacturer and model. This can be validated
      against the FIDO Alliance Metadata Service (MDS) to ensure only trusted
      authenticators are accepted.

    Note that even with "direct", authenticators may refuse to provide
    attestation for privacy reasons. Additionally, validating attestation
    certificates requires additional server-side implementation."""

    FIDO_MAX_CREDENTIALS: int = 5
    """Maximum number of passkeys per user."""

    @model_validator(mode="after")
    def validate_otp_configuration(self) -> Self:
        factors = {
            factor
            for path in get_authentication_paths(self.AUTHENTICATION_FACTORS)
            for factor in path
        }
        if "email" in factors and not self.SMTP:
            raise ValueError(
                "Cannot activate email one-time passcode authentication without SMTP"
            )

        if "sms" in factors and not self.SMPP:
            raise ValueError(
                "Cannot activate sms one-time passcode authentication without SMPP"
            )

        if "otp" in factors and not importlib.util.find_spec(
            "otpauth"
        ):  # pragma: no cover
            raise ValueError(
                "You are trying to use OTP but the 'otp' extra is not installed."
            )

        return self

    INVITATION_EXPIRATION: int = 172800
    """The validity duration of registration invitations, in seconds.

    Defaults to 2 days.
    """

    MIN_PASSWORD_LENGTH: int = 8
    """User password minimum length.

    If 0 or :data:`None`, password won't have a minimum length.
    """

    MAX_PASSWORD_LENGTH: int = 1000
    """User password maximum length.

    .. note::

        There is a technical limit of 4096 characters with the SQL backend.
        If the value is 0, :data:`None`, or greater than 4096,
        then 4096 will be retained.
    """

    ADMIN_EMAIL: str | None = None
    """Administration email contact.

    In certain special cases (example : questioning about password
    corruption), it is necessary to provide an administration contact
    email.
    """

    ENABLE_PASSWORD_COMPROMISSION_CHECK: bool = False
    """If :py:data:`True`, Canaille will check if passwords appears in
    compromission databases such as `HIBP <https://haveibeenpwned.com>`_
    when users choose a new one."""

    @model_validator(mode="after")
    def validate_password_compromission_check(self) -> Self:
        if self.ENABLE_PASSWORD_COMPROMISSION_CHECK and self.ADMIN_EMAIL is None:
            raise ValueError(
                "You must set an administration email if you want to check if users' passwords are compromised."
            )
        return self

    PASSWORD_COMPROMISSION_CHECK_API_URL: str = "https://api.pwnedpasswords.com/range/"
    """Have i been pwned api url for compromission checks."""

    OUTGOING_ALLOWED_NETWORKS: CommaSeparatedList = []
    """The local networks where Canaille can send requests to client URLs.

    Canaille sends requests to URLs that clients provide,
    such as their JWK set, their request objects or their SCIM server.
    To prevent SSRF attacks, requests to addresses that are not public are refused,
    unless their network is in this list. For example:

    .. code-block:: toml

        OUTGOING_ALLOWED_NETWORKS = ["10.0.0.0/8", "192.168.1.0/24"]

    The requests are not checked when ``DEBUG`` or ``TESTING`` is enabled,
    or when the ``AUTHLIB_INSECURE_TRANSPORT`` environment variable is set.
    These requests do not use the ``HTTP_PROXY`` and ``HTTPS_PROXY`` environment variables.
    """

    @field_validator("OUTGOING_ALLOWED_NETWORKS")
    @classmethod
    def validate_networks(cls, networks: list[str]) -> list[str]:
        for network in networks:
            ipaddress.ip_network(network, strict=False)
        return networks

    CAPTCHA_ENABLED: bool = True
    """Enable CAPTCHA on authentication and registration forms."""

    CAPTCHA_LENGTH: int = 5
    """CAPTCHA length (number of characters)."""

    CAPTCHA_FAILURE_THRESHOLD: int = 3
    """Number of failed login attempts before showing CAPTCHA.

    - If 0, CAPTCHA is always shown.
    - If > 0, CAPTCHA appears after N failed attempts and persists until successful login.
    - On registration forms, CAPTCHA is always shown when enabled.
    """

    OTP_LIFETIME: datetime.timedelta = datetime.timedelta(minutes=10)
    """One-time password validity duration.

    Duration for which email and SMS one-time passwords remain valid.
    The value is expressed in `ISO8601 duration format <https://en.wikipedia.org/wiki/ISO_8601#Durations>`_.

    Examples:

    - ``PT10M`` for 10 minutes
    - ``PT5M`` for 5 minutes
    - ``PT30S`` for 30 seconds
    """

    PASSWORD_LIFETIME: str | None = None
    """Password validity duration.

    If set, user passwords expire after this delay.
    Users are forced to change their password when the lifetime of the password is over.
    The duration value is expressed in `ISO8601 format <https://en.wikipedia.org/wiki/ISO_8601#Durations>`_.
    For example, delay of 60 days is written "P60D".
    """

    LOGGING: str | dict | None = None
    """Configures the logging output using the python logging configuration format:

    - If :data:`None`, everything is logged in the standard error output.
      The log level is :data:`~logging.DEBUG` if the :attr:`~canaille.app.configuration.RootSettings.DEBUG`
      setting is :py:data:`True`, else this is :py:data:`~logging.INFO`.
    - If this is a :class:`dict`, it is passed to :func:`logging.config.dictConfig`.
      Unless ``disable_existing_loggers`` is set, the loggers that exist before
      Canaille starts are kept enabled.
    - If this is a :class:`str`, it is expected to be a file path that will be passed
      to :func:`logging.config.fileConfig`.

    For example:

    .. code-block:: toml

        [CANAILLE.LOGGING]
        version = 1
        formatters.default.format = "[%(asctime)s] - %(ip)s - %(levelname)s in %(module)s: %(message)s"
        root = {level = "INFO", handlers = ["canaille"]}

        [CANAILLE.LOGGING.handlers.canaille]
        class = "logging.handlers.WatchedFileHandler"
        filename = "/var/log/canaille.log"
        formatter = "default"
    """

    SMTP: SMTPSettings | None = Field(
        examples=[SMTPSettings()], default_factory=SMTPSettings.default_smtp_config
    )
    """The settings related to SMTP and mail configuration.

    If unset, mail-related features like password recovery won't be
    enabled.
    """

    SMPP: SMPPSettings | None = Field(None, examples=[SMPPSettings()])
    """The settings related to SMPP configuration.

    If unset, sms-related features like sms one-time passcodes won't be
    enabled.
    """

    @field_validator("SMPP")
    @classmethod
    def validate_smpp(cls, value: SMPPSettings | None) -> SMPPSettings | None:
        if value and not importlib.util.find_spec("smpplib"):  # pragma: no cover
            raise ValueError(
                "You have configured a SMPP server but the 'sms' extra is not installed."
            )

        return value

    ACL: dict[str, ACLSettings] | None = Field(
        default_factory=ACLSettings.default_config
    )

    """Mapping of permission groups. See :class:`ACLSettings` for more details.

    The ACL name can be freely chosen. For example:

    .. code-block:: toml

        [CANAILLE.ACL.DEFAULT]
        PERMISSIONS = ["edit_self", "use_oidc"]
        READ = ["user_name", "groups"]
        WRITE = ["given_name", "family_name"]

        [CANAILLE.ACL.ADMIN]
        WRITE = ["user_name", "groups"]

    The default ACL gives all permissions to users with the `admin` user name, and members
    of a group called `admin`.
    """
