import os
import sys
from typing import Literal

from flask import Flask


def create_app(
    config: dict | None = None,
    backend=None,
    init_backend=None,
    env_file: str | None = None,
    env_prefix: str = "",
    config_file: str | os.PathLike | Literal[False] | None = None,
):
    """Application entry point.

    :param config: A configuration dict. This will take priority over any other configuration method.
    :param backend: An optional backend to force. If unset backend will be initialized according to the configuration.
    :param env_file: The path to an environment var file in which configuration can be loaded.
    :param env_prefix: The prefix to configuration environment vars.
    :param config_file: The TOML configuration file to load. If unset, it is
        :envvar:`CANAILLE_CONFIG`, or ``canaille.toml`` in the current directory.
        If :data:`False`, no TOML file is loaded.
    """
    from .app.configuration import setup_config
    from .app.features import setup_features
    from .app.flask import setup_flask
    from .app.flask import setup_flask_blueprints
    from .app.flask import setup_flask_converters
    from .app.http import setup_http
    from .app.i18n import setup_i18n
    from .app.logging import setup_logging
    from .app.security import setup_security
    from .app.sentry import setup_sentry
    from .app.templating import setup_jinja
    from .app.templating import setup_themer
    from .backends import setup_backend
    from .core.auth import warn_about_weak_passkey_login
    from .core.models import setup_group_signals
    from .core.photo import setup_photo_normalization

    app = Flask(__name__)
    with app.app_context():
        setup_features(app)
        if not setup_config(
            app=app,
            config=config,
            env_file=env_file,
            env_prefix=env_prefix,
            config_file=config_file,
        ):  # pragma: no cover
            sys.exit(1)

    sentry_sdk = setup_sentry(app)
    try:
        setup_logging(app)
        setup_http(app)

        backend = setup_backend(app, backend, init_backend)
        setup_photo_normalization()
        setup_group_signals()
        setup_security(app)
        warn_about_weak_passkey_login(app)
        setup_flask_converters(app)
        setup_flask_blueprints(app)
        setup_jinja(app)
        setup_i18n(app)
        setup_themer(app)
        setup_flask(app)

        if app.features.has_oidc:  # pragma: no branch
            from .oidc.backchannel import setup_backchannel_signals
            from .oidc.cors import setup_cors
            from .oidc.models import setup_oidc_signals
            from .oidc.provider import setup_oauth

            setup_oauth(app)
            setup_cors(app)
            setup_oidc_signals()
            setup_backchannel_signals()

        if app.features.has_scim_client:
            from .scim.client import setup_scim_client

            setup_scim_client()

    except Exception as exc:  # pragma: no cover
        if sentry_sdk:
            sentry_sdk.capture_exception(exc)
        raise

    return app
