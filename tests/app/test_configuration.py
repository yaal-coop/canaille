import os
import pathlib
from unittest import mock

import pytest
import smpplib
import tomlkit
from flask_webtest import TestApp
from pydantic import ValidationError

from canaille import create_app
from canaille.app.configuration import CheckResult
from canaille.app.configuration import check_network_config
from canaille.app.configuration import check_smpp_connection
from canaille.app.configuration import check_smtp_connection
from canaille.app.configuration import settings_factory
from canaille.app.toml import export_config
from canaille.app.toml import sanitize_rst_text


def test_configuration_secrets_directory(tmp_path, backend, configuration):
    """Test loading secrets from a secrets directory via SECRETS_DIR environment variable."""
    os.environ["SECRETS_DIR"] = str(tmp_path)

    secret_key_path = tmp_path / "SECRET_KEY"
    with open(secret_key_path, "w") as fd:
        fd.write("very-secret")

    del configuration["SECRET_KEY"]

    app = create_app(configuration)
    assert app.config["SECRET_KEY"] == "very-secret"
    del os.environ["SECRETS_DIR"]


@pytest.mark.skip
# Not fully implemented in pydantic-settings yet
# https://github.com/pydantic/pydantic-settings/issues/154
def test_configuration_nestedsecrets_directory(tmp_path, backend, configuration):
    """Test loading nested configuration secrets from a secrets directory."""
    os.environ["SECRETS_DIR"] = str(tmp_path)

    smtp_password_path = tmp_path / "CANAILLE__SMTP__PASSWORD"
    with open(smtp_password_path, "w") as fd:
        fd.write("very-very-secret")

    del configuration["CANAILLE"]["SMTP"]["PASSWORD"]

    app = create_app(configuration)
    assert app.config["CANAILLE"]["SMTP"]["PASSWORD"] == "very-very-secret"
    del os.environ["SECRETS_DIR"]


def test_no_configuration(configuration, tmp_path):
    """Test that no configuration still makes valid Canaille application."""
    cwd = os.getcwd()
    os.chdir(tmp_path)
    os.environ["DEBUG"] = "1"

    app = create_app()
    assert app.config["CANAILLE"]["NAME"] == "Canaille"

    del os.environ["DEBUG"]
    os.chdir(cwd)


def test_environment_configuration(configuration, tmp_path, smtpd):
    """Test loading the configuration from a toml file passed by the CANAILLE_CONFIG environment var."""
    config_path = os.path.join(tmp_path, "config.toml")
    with open(config_path, "w") as fd:
        tomlkit.dump(configuration, fd)

    os.environ["CANAILLE_CONFIG"] = config_path
    app = create_app()
    assert app.config["CANAILLE"]["SMTP"]["FROM_ADDR"] == "admin@mydomain.test"

    del os.environ["CANAILLE_CONFIG"]
    os.remove(config_path)


def test_local_configuration(configuration, tmp_path, smtpd):
    """Test loading the configuration from a local config.toml file."""
    cwd = os.getcwd()
    os.chdir(tmp_path)

    config_path = os.path.join(tmp_path, "canaille.toml")
    with open(config_path, "w") as fd:
        tomlkit.dump(configuration, fd)

    app = create_app()
    assert app.config["CANAILLE"]["SMTP"]["FROM_ADDR"] == "admin@mydomain.test"

    os.chdir(cwd)
    os.remove(config_path)


def write_configuration(path, configuration, name):
    configuration["CANAILLE"]["NAME"] = name
    with open(path, "w") as fd:
        tomlkit.dump(configuration, fd)


def test_explicit_configuration_file(configuration, tmp_path, monkeypatch, smtpd):
    """The configuration file passed to create_app replaces CANAILLE_CONFIG."""
    write_configuration(tmp_path / "env.toml", configuration, "From the environment")
    write_configuration(tmp_path / "explicit.toml", configuration, "Explicit")
    monkeypatch.setenv("CANAILLE_CONFIG", str(tmp_path / "env.toml"))

    app = create_app(config_file=tmp_path / "explicit.toml")
    assert app.config["CANAILLE"]["NAME"] == "Explicit"


def test_no_configuration_file(configuration, tmp_path, monkeypatch, smtpd):
    """No configuration file is loaded when config_file is False."""
    write_configuration(tmp_path / "env.toml", configuration, "From the environment")
    write_configuration(tmp_path / "canaille.toml", configuration, "Local")
    monkeypatch.setenv("CANAILLE_CONFIG", str(tmp_path / "env.toml"))
    monkeypatch.chdir(tmp_path)

    app = create_app(config_file=False)
    assert app.config["CANAILLE"]["NAME"] == "Canaille"


def test_configuration_from_environment_vars(tmp_path):
    """Canaille should read configuration from environment vars."""
    os.environ["SECRET_KEY"] = "very-very-secret"
    os.environ["CANAILLE__SMTP__FROM_ADDR"] = "user@mydomain.test"
    os.environ["CANAILLE_SQL__DATABASE_URI"] = f"sqlite:///{tmp_path}/anything.db"

    conf = settings_factory({"TIMEZONE": "UTC"})
    assert conf.SECRET_KEY == "very-very-secret"
    assert conf.CANAILLE.SMTP.FROM_ADDR == "user@mydomain.test"
    assert conf.CANAILLE_SQL.DATABASE_URI == f"sqlite:///{tmp_path}/anything.db"

    app = create_app({"TIMEZONE": "UTC", "TESTING": True})
    assert app.config["SECRET_KEY"] == "very-very-secret"
    assert app.config["CANAILLE"]["SMTP"]["FROM_ADDR"] == "user@mydomain.test"
    assert (
        app.config["CANAILLE_SQL"]["DATABASE_URI"]
        == f"sqlite:///{tmp_path}/anything.db"
    )

    del os.environ["SECRET_KEY"]
    del os.environ["CANAILLE__SMTP__FROM_ADDR"]
    del os.environ["CANAILLE_SQL__DATABASE_URI"]


def test_disable_env_var_loading(tmp_path, configuration):
    """Test configuring custom environment variable prefix for configuration loading."""
    del configuration["SERVER_NAME"]
    os.environ["SERVER_NAME"] = "example.test"
    os.environ["FOOBAR_SERVER_NAME"] = "foobar.example.test"

    app = create_app(configuration, env_prefix="")
    assert app.config["SERVER_NAME"] == "example.test"

    app = create_app(configuration, env_prefix="FOOBAR_")
    assert app.config["SERVER_NAME"] == "foobar.example.test"

    del os.environ["SERVER_NAME"]


def test_dotenv_file(tmp_path, configuration):
    """Canaille should read configuration from .env files."""
    os.environ["CANAILLE_ENV"] = ".env"
    oldcwd = os.getcwd()
    os.chdir(tmp_path)
    dotenv = tmp_path / ".env"

    with open(dotenv, "w") as fd:
        fd.write("FOOBAR=custom-value")

    app = create_app(configuration)
    assert app.config["FOOBAR"] == "custom-value"
    os.chdir(oldcwd)
    del os.environ["CANAILLE_ENV"]


def test_custom_dotenv_file(tmp_path, configuration):
    """Canaille should read configuration from custom .env files if they are passed with env_file."""
    dotenv = tmp_path / "custom.env"
    with open(dotenv, "w") as fd:
        fd.write("FOOBAR=other-custom-value")

    app = create_app(configuration, env_file=dotenv)
    assert app.config["FOOBAR"] == "other-custom-value"


def test_disable_dotenv_file(tmp_path, configuration):
    """Canaille should ignore .env files if env_file is None."""
    oldcwd = os.getcwd()
    os.chdir(tmp_path)
    dotenv = tmp_path / ".env"

    with open(dotenv, "w") as fd:
        fd.write("FOOBAR=custom-value")

    app = create_app(configuration, env_file=None)
    assert "FOOBAR" not in app.config
    os.chdir(oldcwd)


def test_smtp_connection_remote_smtp_unreachable(
    testclient, backend, configuration, smtpd
):
    """Test SMTP connection check fails when remote SMTP server is unreachable."""
    configuration["CANAILLE"]["SMTP"]["HOST"] = "smtp://smtp.invalid"
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMTP"]
    assert check_smtp_connection(config_dict) == CheckResult(
        success=False,
        message=f"Could not connect to the SMTP server 'smtp://smtp.invalid' on port '{configuration['CANAILLE']['SMTP']['PORT']}'",
    )


def test_smtp_connection_remote_smtp_wrong_credentials(
    testclient, backend, configuration, smtpd
):
    """Test SMTP connection check fails with invalid credentials."""
    configuration["CANAILLE"]["SMTP"]["PASSWORD"] = "invalid-password"
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMTP"]
    assert check_smtp_connection(config_dict) == CheckResult(
        success=False, message="SMTP authentication failed with user 'user'"
    )


def test_smtp_connection_remote_smtp_no_credentials(
    testclient, backend, configuration, smtpd
):
    """Test SMTP connection succeeds when no credentials are required."""
    del configuration["CANAILLE"]["SMTP"]["LOGIN"]
    del configuration["CANAILLE"]["SMTP"]["PASSWORD"]
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMTP"]
    assert check_smtp_connection(config_dict) == CheckResult(
        success=True, message="Successful SMTP connection"
    )


def test_smtp_bad_tls(testclient, backend, smtpd, configuration):
    """Test SMTP connection check fails when TLS is misconfigured."""
    configuration["CANAILLE"]["SMTP"]["TLS"] = False
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMTP"]
    assert check_smtp_connection(config_dict) == CheckResult(
        success=False, message="SMTP AUTH extension not supported by server."
    )


def test_smtp_discovery_success(testclient, backend, configuration, smtpd):
    """If a SMTP server is configured on the default port and is accessible without authentication, it should be used."""
    del configuration["CANAILLE"]["SMTP"]
    with mock.patch("canaille.core.configuration.DEFAULT_SMTP_PORT", smtpd.port):
        config_obj = settings_factory(configuration)
        config_dict = config_obj.model_dump()["CANAILLE"]["SMTP"]
        assert check_smtp_connection(config_dict) == CheckResult(
            success=True, message="Successful SMTP connection"
        )


def test_smtp_discovery_failure(testclient, backend, configuration, smtpd):
    """Test that something goes wrong during the SMTP server discovery."""
    del configuration["CANAILLE"]["SMTP"]
    with mock.patch("canaille.core.configuration.DEFAULT_SMTP_PORT", 99999):
        config_obj = settings_factory(configuration)
        assert config_obj.model_dump()["CANAILLE"]["SMTP"] is None


@pytest.fixture
def themed_testclient(app, configuration, backend):
    root = os.path.dirname(os.path.abspath(__file__))
    test_theme_path = os.path.join(root, "fixtures", "themes", "test")
    configuration["CANAILLE"]["THEME"] = test_theme_path

    app = create_app(configuration)

    return TestApp(app)


def test_theme(testclient, themed_testclient, backend):
    """Test that custom theme templates are loaded correctly."""
    res = testclient.get("/login")
    res.mustcontain(no="TEST_THEME")

    res = themed_testclient.get("/login")
    res.mustcontain("TEST_THEME")


def test_invalid_theme(configuration, backend):
    """Test that invalid theme paths are rejected during configuration validation."""
    with pytest.raises(
        ValidationError,
        match=r"Path does not point to a directory",
    ):
        configuration["CANAILLE"]["THEME"] = "invalid"
        settings_factory(configuration)

    with pytest.raises(
        ValidationError,
        match=r"Path does not point to a directory",
    ):
        configuration["CANAILLE"]["THEME"] = "/path/to/invalid"
        settings_factory(configuration)


def test_enable_password_compromission_check_with_and_without_admin_email(
    configuration, backend
):
    """Test that password compromission check requires admin email to be set."""
    configuration["CANAILLE"]["ENABLE_PASSWORD_COMPROMISSION_CHECK"] = False
    configuration["CANAILLE"]["ADMIN_EMAIL"] = None
    settings_factory(configuration)

    configuration["CANAILLE"]["ENABLE_PASSWORD_COMPROMISSION_CHECK"] = True
    configuration["CANAILLE"]["ADMIN_EMAIL"] = "admin_default_mail@mydomain.test"
    settings_factory(configuration)

    with pytest.raises(
        ValidationError,
        match=r"You must set an administration email if you want to check if users' passwords are compromised.",
    ):
        configuration["CANAILLE"]["ENABLE_PASSWORD_COMPROMISSION_CHECK"] = True
        configuration["CANAILLE"]["ADMIN_EMAIL"] = None
        settings_factory(configuration)


def test_invalid_otp_option(configuration, backend):
    """Test that invalid OTP method values are rejected during validation."""
    with pytest.raises(
        ValidationError,
        match=r"Input should be 'TOTP' or 'HOTP'",
    ):
        configuration["CANAILLE"]["OTP_METHOD"] = "invalid"
        settings_factory(configuration)


def test_email_otp_without_smtp(configuration, backend):
    """Test that email OTP authentication requires SMTP configuration."""
    with pytest.raises(
        ValidationError,
        match=r"Cannot activate email one-time passcode authentication without SMTP",
    ):
        configuration["CANAILLE"]["SMTP"] = None
        configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["email"]
        settings_factory(configuration)


@pytest.mark.parametrize(
    "factors",
    [
        ["password", "otp"],
        [["password", "otp"]],
        [["password", "otp"], ["fido2"]],
        [["fido2", "password"], ["password", "otp"]],
    ],
)
def test_valid_authentication_paths(configuration, backend, factors):
    """Authentication factors can be a single path or a list of paths."""
    configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = factors
    settings = settings_factory(configuration)
    assert settings.CANAILLE.AUTHENTICATION_FACTORS == factors


@pytest.mark.parametrize(
    ("factors", "message"),
    [
        ([["password"], []], "Authentication paths cannot be empty"),
        ([[]], "Authentication paths cannot be empty"),
        ([["password"], ["otp"]], "There can be only one authentication path"),
        (
            [["fido2"], ["fido2", "otp"]],
            "There can be only one authentication path",
        ),
        (["password", ["otp"]], "Input should be a valid"),
    ],
)
def test_invalid_authentication_paths(configuration, backend, factors, message):
    """Paths that users cannot choose are refused."""
    configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = factors
    with pytest.raises(ValidationError, match=message):
        settings_factory(configuration)


def test_authentication_paths_need_their_services(configuration, backend):
    """The services needed by the factors are checked in all the paths."""
    configuration["CANAILLE"]["SMTP"] = None
    configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = [["fido2"], ["email"]]
    with pytest.raises(ValidationError, match="without SMTP"):
        settings_factory(configuration)


def test_empty_authentication_factors(configuration, backend):
    """An empty list of factors would let anyone log in."""
    configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = []
    with pytest.raises(ValidationError, match="cannot be empty"):
        settings_factory(configuration)


def test_sms_otp_without_smpp(configuration, backend):
    """Test that SMS OTP authentication requires SMPP configuration."""
    with pytest.raises(
        ValidationError,
        match=r"Cannot activate sms one-time passcode authentication without SMPP",
    ):
        configuration["CANAILLE"]["SMPP"] = None
        configuration["CANAILLE"]["AUTHENTICATION_FACTORS"] = ["sms"]
        settings_factory(configuration)


def test_smpp_connection_remote_smpp_unreachable(
    testclient, backend, configuration, smpp_client
):
    """Test SMPP connection check fails when remote SMPP server is unreachable."""
    smpp_client.__enter__ = mock.Mock(side_effect=smpplib.exceptions.ConnectionError())
    configuration["CANAILLE"]["SMPP"] = {
        "HOST": "smpp.invalid",
        "PORT": 2775,
        "LOGIN": "user",
        "PASSWORD": "user",
    }
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMPP"]
    assert check_smpp_connection(config_dict) == CheckResult(
        success=False,
        message="Could not connect to the SMPP server 'smpp.invalid' on port '2775'",
    )


def test_check_network_config_without_smpp(app, configuration, backend):
    """Test network config check reports when SMPP is not configured."""
    configuration["CANAILLE"]["SMPP"] = None
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()

    assert CheckResult(
        success=None, message="No SMPP server configured"
    ) in check_network_config(config_dict)


def test_smpp_connection_remote_smpp_no_credentials(testclient, backend, configuration):
    """Test SMPP connection succeeds when no credentials are required."""
    del configuration["CANAILLE"]["SMPP"]["LOGIN"]
    del configuration["CANAILLE"]["SMPP"]["PASSWORD"]
    config_obj = settings_factory(configuration)
    config_dict = config_obj.model_dump()["CANAILLE"]["SMPP"]
    assert check_smpp_connection(config_dict) == CheckResult(
        success=True, message="Successful SMPP connection"
    )


def test_guess_broker():
    """Test automatic broker detection from BROKER_URL."""
    config_obj = settings_factory({"BROKER": "custom.Broker"})
    assert config_obj.BROKER == "custom.Broker"

    config_obj = settings_factory({})
    assert config_obj.BROKER == "dramatiq_eager_broker:EagerBroker"

    config_obj = settings_factory({"BROKER_URL": None})
    assert config_obj.BROKER == "dramatiq_eager_broker:EagerBroker"

    config_obj = settings_factory({"BROKER_URL": "amqp://localhost"})
    assert config_obj.BROKER == "dramatiq.brokers.rabbitmq:RabbitmqBroker"

    config_obj = settings_factory({"BROKER_URL": "amqps://localhost"})
    assert config_obj.BROKER == "dramatiq.brokers.rabbitmq:RabbitmqBroker"

    config_obj = settings_factory({"BROKER_URL": "redis://localhost:6379"})
    assert config_obj.BROKER == "dramatiq.brokers.redis:RedisBroker"

    config_obj = settings_factory({"BROKER_URL": "rediss://localhost:6379"})
    assert config_obj.BROKER == "dramatiq.brokers.redis:RedisBroker"

    config_obj = settings_factory({"BROKER_URL": "unix:///tmp/redis.sock"})
    assert config_obj.BROKER == "dramatiq.brokers.redis:RedisBroker"

    with pytest.raises(
        ValidationError,
        match=r"Unable to guess BROKER from BROKER_URL='http://localhost'\. Supported schemes: amqp://, amqps://, redis://, rediss://, unix://",
    ):
        settings_factory({"BROKER_URL": "http://localhost"})


def test_sanitize_rst():
    """Test RST markup sanitization for configuration export."""
    assert sanitize_rst_text("``somevar``") == "somevar"
    assert sanitize_rst_text(":class:`~canaille.core.models.User`") == "User"
    assert sanitize_rst_text(":data:`None`") == "None"
    assert sanitize_rst_text(":py:data:`None`") == "None"
    assert (
        sanitize_rst_text("`Yaal Coop <https://yaal.coop>`_")
        == "Yaal Coop (https://yaal.coop)"
    )

    assert (
        sanitize_rst_text(""".. code-block:: python

    var = "value"
""")
        == '    var = "value"\n'
    )
    assert (
        sanitize_rst_text(""".. danger::

    foobar
""")
        == "    foobar\n"
    )


def test_export_current_config(backend, configuration, tmp_path, smtpd):
    """Check the configuration TOML export with the current app configuration."""
    if "memory" not in backend.__class__.__module__:
        pytest.skip()

    configuration["SECRET_KEY"] = "very-secret"
    configuration["CANAILLE"]["SMTP"]["PORT"] = 25

    config_obj = settings_factory(configuration, init_with_examples=True)
    config_obj.CANAILLE_OIDC.ACTIVE_JWKS = None
    actual_content = export_config(config_obj)

    toml_expected = (
        pathlib.Path(__file__).parent / "fixtures" / "current-app-config.toml"
    )

    with open(toml_expected) as fd:
        expected_content = fd.read()

    assert actual_content == expected_content


def test_export_default_config(tmp_path, backend):
    """Check the configuration TOML export with the default configuration."""
    config_obj = settings_factory(init_with_examples=True)
    config_obj.CANAILLE_OIDC.ACTIVE_JWKS = None
    actual_content = export_config(config_obj)

    toml_expected = pathlib.Path(__file__).parent / "fixtures" / "default-config.toml"

    with open(toml_expected) as fd:
        expected_content = fd.read()

    # Normalize trailing newlines
    actual_content = actual_content.rstrip() + "\n"
    expected_content = expected_content.rstrip() + "\n"

    assert actual_content == expected_content
