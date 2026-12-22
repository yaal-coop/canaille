Unreleased
----------

Security
^^^^^^^^
- Clients registered with dynamic client registration could use the ``client_credentials``
  grant and request any scope, including the SCIM scopes.
  When registration was open, anyone could read and edit the users and groups with the SCIM API.
  Dynamic client registration now refuses the ``client_credentials`` and ``jwt-bearer`` grants.
  If registration was open, delete the unknown clients that have these grants.
  This also deletes their tokens.
- On a shared browser, users who set up an authenticator application during the login
  could get the same secret as the previous user who tried to log in.
- Locked users could set up an authenticator application or a passkey during the login,
  and use it after their account was unlocked.
- When ``fido2`` is the first authentication factor, passkeys must check the user with a PIN or biometrics.
  Users whose security key has no PIN cannot log in anymore.
  To allow them again, set :attr:`~canaille.core.configuration.CoreSettings.FIDO_USER_VERIFICATION` to ``preferred``.
- Locked users cannot pass the passkey step anymore.
- Canaille does not start when :attr:`~canaille.core.configuration.CoreSettings.AUTHENTICATION_FACTORS` is empty.
  Before, an empty list allowed anyone to log in without any factor.
- Users who started to add a passkey or an authenticator application from their profile,
  then stopped and logged out, could log in again on the same browser with this factor only.
- Adding an authenticator application does not count as a new login anymore.
- Clients without a scope can only get the scopes that users can consent to.
  Clients that need other scopes, such as the SCIM scopes, must list them in their scope.
- With the SQL backend, authorization requests with an already used ``nonce`` were accepted.
  They are now refused, as with the LDAP backend.

Added
^^^^^
- Users can log in with a passkey, without typing their login. :issue:`312`
  :attr:`~canaille.core.configuration.CoreSettings.AUTHENTICATION_FACTORS` can be a list of paths,
  such as ``[["password", "otp"], ["fido2"]]``.
  Passkeys registered before may need to be deleted and registered again.

Fixed
^^^^^
- The login page does not show the name and photo of users who never logged in on the device,
  when another user had been selected before.
- Users are not redirected to their passkeys at the login that follows a passkey registration.
- The icon of the error messages is displayed next to the text on the passkey registration page.

Changed
^^^^^^^
- Logged out users who follow an authorization request with an error,
  such as an unsupported response type, must log in first.
  Then the error is sent to the client, per RFC 9700 §4.11.2.
- The authorization endpoint responds with HTTP 400 instead of 404
  to a missing or unknown ``client_id``.
  The error page does not show the unregistered redirect URI anymore.
- The password grant responds with ``invalid_grant`` instead of ``invalid_request``
  to a wrong username or password, per RFC 6749 §5.2.
- The device code grant responds with ``invalid_grant`` to an unknown or used device code,
  per RFC 6749 §5.2.
  Device authorization requests get an ``invalid_scope`` error when the client cannot get any scope.
- The introspection response of a refresh token has no ``token_type``.
- Dynamic client registration refuses response types without the grant type they need,
  such as the ``code`` response type without the ``authorization_code`` grant type.

[0.5.0b2] - 2026-11-16
-----------------------

Fixed
^^^^^
- Clients can authenticate with ``private_key_jwt`` and ``client_secret_jwt`` assertions
  whose ``aud`` claim is the issuer, as RFC 10070 requires.
  The token endpoint is still accepted.

[0.5.0b1] - 2026-11-16
-----------------------

.. warning::

    Manual migration required for the LDAP backend: back-channel logout attributes
    have been added to clients, and a session identifier to authorization codes and tokens.
    Please follow the :ref:`ldap_schema_update` section.

Added
^^^^^
- OpenID Connect Back-Channel Logout. Clients with a back-channel logout URI receive
  a logout token when a user logs out, and when a user account is locked or deleted.
  ID tokens have a ``sid`` claim.
- The ``SECRET_KEY_FALLBACKS`` setting keeps the previous secret keys
  after a ``SECRET_KEY`` change, so sessions and stored secrets stay valid.
- The ``canaille secrets reencrypt`` command encrypts the stored secrets
  with the current ``SECRET_KEY``.
- The ``ACCESS_TOKEN_TYPE`` setting chooses between JWT access tokens and random
  string access tokens. Resource servers check random string tokens with the
  introspection endpoint, and see revoked tokens immediately.
- The ``ACCESS_TOKEN_LIFETIME`` and ``REFRESH_TOKEN_LIFETIME`` settings.
  They replace the authlib ``OAUTH2_TOKEN_EXPIRES_IN`` setting.
- The ``form_post`` response mode, for all the authorization flows.

Changed
^^^^^^^
- The authorization code flow follows the ``response_mode`` parameter.
  An unsupported value gets an ``invalid_request`` error.
- Access tokens follow RFC 9068. They have the ``at+jwt`` type,
  and ``client_id``, ``scope`` and ``jti`` claims.
  They are signed with RS256 when an RSA key is available.
  Client credentials access tokens are JWTs too, with the client as subject.
  Access tokens have no ``auth_time`` claim anymore. It was the issue time instead of the login time.
- The ``aud`` claim of access tokens contains the userinfo endpoint for the ``openid`` scope,
  the SCIM server for SCIM scopes, and the other clients of the client audience.
  The client itself is not in the ``aud`` claim anymore.
  When none of them apply, the ``aud`` claim is the issuer.
  The introspection endpoint returns the same audience.
- Access tokens expire after one hour instead of ten days.
  Refresh tokens still expire after ten days.
- JWT bearer assertions must be signed with a key of the client in the ``iss`` claim (RFC 7523).
  Assertions signed with the Canaille keys are refused.
  The assertions must have a ``sub`` and a ``jti``, and expire within one hour.
  Each assertion can only be used once.
  The ``aud`` claim can be the token endpoint or the issuer.
- When users log out, the tokens issued during their session are revoked.
  Applications cannot refresh them anymore.
- SCIM group requests with unknown members are refused instead of partially applied.
- The SCIM client reads the configuration of each application every 5 minutes,
  instead of at each provisioning event.
- Authorization codes expire after 60 seconds instead of 5 minutes.
- When a client has no other audience, the ``aud`` claim of its ID tokens
  is a string instead of a one-item list.
- ``client_secret_jwt`` clients that sign their assertions with their private key
  are refused. Set them to the ``private_key_jwt`` method.
- Canaille requires authlib 1.10 and Flask 3.1.
- Authorization responses redirect with ``303 See Other`` instead of ``302 Found``.
- Dynamic client registration and client configuration endpoints answer
  HTTP 401 ``invalid_token`` to missing or invalid tokens,
  instead of HTTP 400 ``access_denied``.
- An invalid ``max_age`` parameter is sent back to the client
  as an ``invalid_request`` error, instead of an error page.
- ``prompt`` is ignored in OAuth requests without the ``openid`` scope.
  Use ``max_age=0`` to ask for a new login.
- OAuth requests refused over plain HTTP are not logged as warnings anymore.
- Trusted clients that send ``prompt=consent`` get the consent page.
- In OpenID Connect requests, unsupported ``prompt`` values get an HTTP 400 error page,
  instead of an error sent back to the client.
- Logged out users get an error page for unsupported ``response_type`` values,
  instead of an error sent back to the client (RFC 9700 §4.11.2).

Fixed
^^^^^
- The passkey authentication and registration pages are protected against CSRF.
  Themes that override ``core/auth/fido.html`` or ``core/auth/partials/fido_setup_content.html``
  must add the ``<input type="hidden" id="csrf-token" value="{{ csrf_token() }}">`` field.
- When passkeys are the first authentication factor, an unknown login caused a server error.
  It now gets the passkey page, as an existing account would.
- The SMS login codes were sent to the email address of users instead of their phone number.
- A failed login no longer logs out the account that is already logged in.
- The ``form_post`` response mode of the implicit and hybrid flows
  left users on a blank page, as the content security policy blocked its script.
- The ``default_max_age`` setting of clients is applied.
- ID tokens of the implicit and hybrid flows have the ``amr`` claim.
- Clients with the ``authorization_code`` and ``implicit`` grant types
  can use the implicit flow.
- Requests with several ``prompt`` values, such as ``prompt=login consent``,
  were refused.
- Logged out users who got ``prompt=login`` were told that they were already logged in.
- Switching to another open session during an authorization request counted as a new login.
  Users could skip the password asked with ``prompt=login`` or ``max_age``,
  and the ``auth_time`` claim of ID tokens was the switch time.
- A ``prompt=none`` request from a user whose login is older than ``max_age``
  gets a ``login_required`` error, instead of the login page.
- In the implicit and hybrid flows, the ``auth_time`` claim of ID tokens
  is the login time, instead of the time the token was issued.
- Users could skip the login or the consent page asked with ``prompt=login``,
  ``prompt=consent`` or ``prompt=select_account``, when the same authorization
  request had been sent less than 5 minutes before, by them or by another user.
- Browsers can autofill the names, the street, the locality
  and the region in the profile form.
- Pages can be zoomed on mobile devices.
- The favicon is displayed when no logo is configured.
- Screen readers announce the name of the read-only fields
  that hold tokens, secrets, invitation links and email addresses.
- Screen readers announce the name of the search fields for groups,
  members, owners and audiences.
- List fields, such as phone numbers, lost their read-only state
  and their add and remove buttons with WTForms 3.3.2.
- The "Skip main menu" link leads to the page content.
- The OpenID Connect discovery document no longer lists the ``acr`` claim,
  that Canaille does not issue.
- After logout, users are redirected to the ``post_logout_redirect_uri``
  of a client that sends an ``id_token_hint`` without ``client_id``.
- The OAuth and OpenID Connect discovery documents list the ``jwt-bearer`` grant type
  and the ``client_secret_jwt`` authentication method.
- ``client_secret_jwt`` clients sign their assertions with their client secret,
  as OpenID Connect Core requires.
- Clients can use the ``client_credentials`` grant with the ``client_secret_post``,
  ``client_secret_jwt`` and ``private_key_jwt`` authentication methods.
- Client secrets are compared in constant time.
- Clients with several keys in their JWK set can authenticate with ``private_key_jwt``
  and sign request objects. This allows key rotation.
- Request objects signed with ``HS256``, ``HS384`` or ``HS512`` are verified
  with the client secret, as OpenID Connect Core requires.
  The client must set ``request_object_signing_alg`` to this algorithm.
- Invalid JWK sets are refused at client registration instead of causing an error.

Security
^^^^^^^^
- Symmetric keys in the JWK set of a client were accepted to verify its
  ``private_key_jwt`` assertions and request objects. Anyone who could read
  the JWK set could forge them. These keys are now ignored and logged.
  Clients that signed request objects with such a key must sign them
  with their client secret instead.
- Private and symmetric keys are refused in the JWK set when a client
  is registered or edited.
- Client secrets and one-time passcode secrets are encrypted in the database
  with a key derived from ``SECRET_KEY``. Existing secrets stay readable.
  Run ``canaille secrets reencrypt`` after the upgrade to encrypt them.
- Canaille refuses to send requests to local networks at the URLs that clients provide:
  JWK sets, request objects and SCIM servers. Anyone who could register a client
  could make Canaille send requests to its internal network (SSRF).
  If your applications run on a local network,
  list their networks in the new ``OUTGOING_ALLOWED_NETWORKS`` setting.
  The requests are not checked when ``DEBUG`` or ``TESTING`` is enabled,
  or when ``AUTHLIB_INSECURE_TRANSPORT`` is set.
  These requests do not use the ``HTTP_PROXY`` and ``HTTPS_PROXY`` environment variables anymore.

[0.4.4] - 2026-11-15
--------------------

Security
^^^^^^^^
- An attacker could set up an authenticator application or a passkey on any account
  before the password step, and then log in to this account.
  During the login, users can now only set up their first authenticator application
  or passkey, after another authentication step succeeded.
  When ``otp`` or ``fido2`` is the first item of ``AUTHENTICATION_FACTORS``,
  users who have not set up this factor cannot log in.
  New users can set it up from their profile, after they create their account
  from an invitation.
- One-time passcodes sent by email or SMS, passcodes from authenticator applications,
  and password reset codes could be guessed by trying many of them.
  After 5 wrong passcodes, the login or the password reset stops,
  and passcodes are refused for 15 minutes.
  The wrong passcodes are counted in the cache. When Canaille runs in several processes,
  set ``CACHE_TYPE`` to a shared cache, such as Redis.

[0.4.3] - 2026-10-29
--------------------

Changed
^^^^^^^
- Groups must have at least one member, on every backend.
  Deleting the account of the last member of a group deletes the group,
  and the clients that only this group owns.
  Existing groups without members need a member before they can be edited.
- SCIM group names can be changed, and group members can be sent without ``$ref``.

Fixed
^^^^^
- OAuth endpoints answered with an internal server error to plain HTTP requests.
  They now answer with an ``insecure_transport`` error, and a warning is logged.
- Token introspection ignored the configured ``sub`` claim and returned the user name.

[0.4.2] - 2026-10-29
--------------------

Changed
^^^^^^^
- SCIM provisioning failures, including refused credentials, are logged as errors.
  A warning is logged when a deleted user or group is not found on a client.
- Clients whose SCIM server does not support filters are not provisioned.

Fixed
^^^^^
- The help of ``canaille delete`` described arguments and options incorrectly.
- With an asynchronous task broker, the SCIM provisioning of deleted users could fail.
- Trusted clients did not receive the groups without members over SCIM.

[0.4.1] - 2026-10-28
--------------------

Changed
^^^^^^^
- The endpoints that other servers call, such as token introspection and SCIM,
  accept any host name, for instance the internal name of a container.

Fixed
^^^^^
- The CLI displays an error for unknown references, instead of saving empty values.
- ``canaille clean`` removes the consents and authorization codes of deleted users.
- A consent can be accepted without displaying the consent page first, as pytest-iam
  does.
- Clients without an audience issued ID tokens with an empty ``aud`` claim.
  :issue:`246`

[0.4.0] - 2026-10-28
--------------------

.. warning::

    - Manual migration required for the LDAP backend: an ``owner`` attribute has been
      added to clients, and an ``oauthDeviceCode`` object class for device codes.
      Please follow the :ref:`ldap_schema_update` section.
    - Existing SCIM clients must be given a ``scim:users:*``, ``scim:groups:*``,
      ``scim:read`` or ``scim:write`` scope.
    - SCIM clients may need to be adapted:

      - users and groups are identified by their ``id`` in the URLs, in ``members.value``
        and in ``$ref``, instead of their ``userName`` and ``displayName``;
      - a PATCH request answers ``204 No Content`` when no ``attributes`` are requested;
      - in a bulk request, an operation that refers to an unknown ``bulkId`` answers 409.

    - OIDC clients that pass a ``request_uri`` must register it in their
      ``request_uris``.
    - Profile photos need the ``front`` packaging extras.

Added
^^^^^
- :rfc:`OAuth 2.0 Device Authorization Grant <8628>` support, for devices with
  limited input capabilities (smart TVs, consoles, CLI tools…).
- OIDC clients can be owned by users or groups. Users with the
  ``MANAGE_OWN_CLIENTS`` permission can create clients and manage the ones they own.
  This permission is not granted by default. :issue:`308`
- Users who can manage all groups can pick the members of a group when they create
  it, and add several users at once to an existing group. :issue:`192`
- Groups can have several owners. Owners can choose the other owners among the members,
  invite users as owners, remove the members who are not owners, and step down. Only
  users who can manage all groups can remove the other owners. A group can only be
  deleted by its only owner. :issue:`309`
- Profile photos can be uploaded in the PNG and WEBP formats, in addition to JPEG.
  Their metadata, such as the GPS coordinates of smartphone photos, are removed.
  They are downscaled to 1024x1024 and cannot weigh more than 5MB. On the LDAP
  backend, they are converted to JPEG.
- Support for SCIM bulk operations, filtering and sorting.
- The token introspection and revocation endpoints accept the
  ``client_secret_post`` and ``private_key_jwt`` client authentication methods.

Changed
^^^^^^^
- Group invitation links ask for a confirmation before the user joins the group.
- Groups are picked with a search field in the user invitation and account settings
  forms, also without JavaScript. The pages stay light with many groups.
- Form fields are checked when the user leaves them, instead of while they type,
  except for the password strength. Characters typed during a check no longer get
  lost.
- Disabling
  :attr:`~canaille.core.configuration.CoreSettings.ENABLE_PASSWORD_RECOVERY` also
  disables password initialization, which led to an unreachable page.
  Administrators can still set passwords from the user profile.
- The session cookie is only sent with same-site requests by default
  (``SESSION_COOKIE_SAMESITE`` is ``Lax``), also without the ``front`` extras.
- When ``LOGGING`` is a dictionary, the loggers that exist before Canaille starts are
  no longer disabled. Set ``disable_existing_loggers`` to ``true`` to disable them
  again.
- The HTTPS certificates of the outgoing requests, such as the password compromise
  check and the download of ``request_uri`` and ``jwks_uri`` documents, are checked
  against the system trust store instead of the certifi bundle.
- A client management request with a token issued to another client answers
  ``400 access_denied`` instead of ``403 unauthorized_client``.
- The SCIM server follows RFC 7643 and RFC 7644 more closely:

  - a PATCH that writes the ``display`` of a group member is refused with a
    ``mutability`` error;
  - the ``ResourceType`` endpoints are relative to the SCIM base URL, such as
    ``/Users``;
  - the ``User`` resource type declares the enterprise extension as optional;
  - the ``/ServiceProviderConfig``, ``/ResourceTypes`` and ``/Schemas`` endpoints
    need no token;
  - a PUT that changes nothing keeps the ``meta.version`` and ``meta.lastModified``
    of the resource.

- The SCIM client updates the provisioned users and groups with PATCH requests,
  when the client supports PATCH. Only the changed attributes are sent. The
  attributes Canaille does not manage are left untouched.

Removed
^^^^^^^
- End support for Python 3.10.

Fixed
^^^^^
- Some OIDC requests returned a server error instead of an OAuth error:

  - client keys that could not be read at their ``jwks_uri``;
  - a token request without ``grant_type``;
  - without ``SERVER_NAME``, a token request from a public client or with a wrong
    client secret;
  - an authorization request with an unreachable or unparsable ``request_uri``, or
    with a ``max_age`` that is not an integer;
  - an unknown answer to the consent page.

- With ``prompt=login``, ``prompt=select_account`` or ``max_age``, accepting the
  consent asked to log in again. A ``max_age`` of zero asked to log in again and
  again. A negative ``max_age`` is refused.
- The ``prompt`` and ``max_age`` parameters of request objects were ignored.
- Users with several email addresses only received a valid password reset or
  initialization code on one of them.
- For users without a password, the inline validation of the login and password
  fields displayed the whole password initialization page inside the field.
- Profile fields could show the access rights, or the error messages language, of
  the user of another request. After an inline validation, a field of a list, such
  as an email address, could show another access indicator.
- An invalid email address also showed the errors that only make sense for valid
  addresses, such as "No user found with this email address".
- Read-only lists showed the add and remove buttons.
- Without JavaScript, the copy buttons submitted the form they are in.
- Spaces around a table search query prevented any match.
- The browser console showed Content Security Policy errors on every page.
- The user menu of the navigation bar flickered when it opened. In dark mode, it
  had a light background, like the tooltips.
- With the LDAP backend, changing the user name of a user, or the name of a group,
  failed, for instance through SCIM.
- With OpenLDAP 2.7, an LDAP server address that cannot be resolved raised a raw
  ``BackendError`` instead of a connection error.
- Canaille did not start with the ``postgresql`` and ``mysql`` extras, as they
  installed SQLAlchemy 2.1, which sqlalchemy-utils does not support yet.
- The SQL database could not be created on MariaDB. On MariaDB, dates keep their
  microseconds, and tokens and authorization codes are case-sensitive.
- With SQL databases, searching the members of a group also listed users who were
  not members.
- With SQL databases, the members added to a group at the same time could be listed
  in any order.
- Two edits of a resource in the same second got the same SCIM ETag, so an outdated
  ``If-Match`` could be accepted.
- A SCIM PUT on a user whose account expires later locked the account at once.
- SCIM PATCH requests that cannot be applied answer a SCIM error instead of an
  HTTP 500 error.
- The SCIM client escapes the identifiers it puts in ``externalId`` filters.

Security
^^^^^^^^
- The SCIM API accepted any access token emitted by Canaille. Client tokens now need
  a SCIM scope. User tokens only give access to their own user, with the
  ``scim:me`` scope.
- With SCIM, users can only modify the attributes of their ``WRITE`` ACL on their own
  account.
- The SCIM client sent the password hashes to the provisioned clients.
- A client could get scopes the user never consented to. With a request object, the
  consent page showed the scopes of the URL. With a ``request_uri``, the request
  object could change between the consent page and the user answer.
- OIDC request objects are only downloaded from the ``request_uris`` the client
  registered.
- Request objects and client key sets, downloaded at the ``request_uri`` and
  ``jwks_uri`` addresses clients indicate, had no size limit. They are now limited
  to 64kB.
- The consent page accepted answers without CSRF token. Another website could make a
  user consent to an application.
- Some authorization errors could redirect to any URI: ``consent_required`` with
  ``prompt=none`` and a request object, and the error for an unsupported ``prompt``
  value. They only redirect to the URIs registered for the client.
- Trusted clients, which skip the user consent page, need both their
  ``client_uri`` and their ``redirect_uris`` to match
  :attr:`~canaille.oidc.configuration.OIDCSettings.TRUSTED_DOMAINS`.
- Users without the ``USE_OIDC`` permission could still get tokens with the password,
  refresh token and authorization code grants, and use their existing tokens.
- Deleting a user kept their tokens, consents and authorization codes, except on
  PostgreSQL and MariaDB. Their access tokens stayed active until they expired.
- The logout asks for a confirmation when the ID token hint was issued for another
  user. A link could log a user out without their consent.
- User impersonation was a ``GET`` request, not covered by the CSRF protection. It
  is now confirmed with a form, and the ``/impersonate/<user>`` endpoint is removed.
- Without :attr:`~canaille.app.configuration.RootSettings.TRUSTED_HOSTS`, password
  initialization mails carried a link exposed to Host header spoofing. They now
  carry a code, like password reset mails.
- After the inline validation of a password field, the typed passwords could be
  found in the page HTML of other users.
- In debug mode, the pages did not escape the HTML in the values users entered.
- Photo uploads were only checked on their file extension. A SVG file renamed with a
  ``.jpg`` extension was served inline. Photos that cannot be served as images are
  now downloaded instead of being rendered.
- Canaille requires Authlib 1.9.1, which fixes several security issues.

[0.3.6] - 2026-08-04
--------------------

Added
^^^^^
- Client secret expiration dates are displayed and editable in the client administration page. Clients cannot authenticate with an expired secret anymore.
- Client secrets can be renewed from the client administration page.
- ``canaille jwt registration`` has a ``--client-id`` option to choose the identifier of the client to register, so it is known before the client registers itself.
- ``canaille jwt registration`` and ``canaille jwt management`` have a ``--json`` option that displays the client identifier and the endpoint to use along with the token.

Fixed
^^^^^
- :rfc:`RFC7592 <7592>` registration access tokens were not bound to the client they were issued for.
- ``canaille jwt management`` issued tokens for unregistered clients, and ``canaille jwt registration`` for already registered ones, although the endpoints reject both.
- Client registration and management tokens signed with the ``none`` algorithm were accepted, so anyone could forge one.
- Client registration and management tokens signed with an inactive key are now accepted, so a key rotation does not invalidate the tokens issued before it.
- ``DYNAMIC_CLIENT_REGISTRATION_OPEN`` also disabled the authentication of the :rfc:`RFC7592 <7592>` client management endpoint, which could then be used without any token. It now only covers the registration of new clients.
- Dynamically registered clients had their ``client_secret_expires_at`` set to 1970-01-01 instead of being left empty.

[0.3.5] - 2026-07-30
--------------------

Fixed
^^^^^
- Server signing keys are imported once instead of at every use, which made pages and endpoints reading them slow with large RSA keys.

[0.3.4] - 2026-07-22
--------------------

Added
^^^^^
- ``canaille jwk export`` command to export the public part of the server signing keys, as JSON metadata or as PEM, for external JWT validators that verify tokens locally.

Fixed
^^^^^
- move tomlkit dependency from the front to the oidc extra

[0.3.3] - 2026-07-01
--------------------

Fixed
^^^^^
- Duplicate scope values in a request are now deduplicated instead of making token/authorization code storage fail (e.g. on the LDAP backend).

[0.3.2] - 2026-07-01
--------------------

Fixed
^^^^^
- Unexpected errors on the OIDC endpoints are now logged instead of being silently swallowed, so they are reported to error monitoring such as Sentry.

[0.3.1] - 2026-06-22
--------------------

Fixed
^^^^^
- CLI commands now report unknown model names with a clean error instead of crashing.
- ``dump``/``restore`` round-trip now preserves binary attributes such as user photos.

[0.3.0] - 2026-06-19
--------------------

Added
^^^^^
- OIDC RP-Initiated Logout support. :issue:`157`
- HTMX page loading indicator displayed during in-flight requests.

[0.2.7] - 2026-04-14
--------------------

Fixed
^^^^^
- LDAP default timeout. A default timeout of 0 would fail if server don't instantly respond.

[0.2.6] - 2026-04-14
--------------------

Fixed
^^^^^
- OIDC ``picture`` and SCIM ``photos`` claims now return absolute URLs.

[0.2.5] - 2026-04-13
--------------------

Added
^^^^^
- SQL database configuration parameters.
- Pooled LDAP connection support.
- ``Backend.count()`` method for efficient entry counting.

Fixed
^^^^^
- SCIM ``totalResults`` now returns the total number of matching entries instead of the page size.
- Logo embedded in emails is now read from disk for application-local URLs
  instead of being fetched through an HTTP loopback. Fixes a hang when
  sending mail with the default ``EagerBroker`` on a single-threaded server
  :issue:`340`

[0.2.4] - 2026-04-08
--------------------

Added
^^^^^
- SCIM ``attributes`` and ``excludedAttributes`` query parameter support.
- SCIM ``POST /.search`` endpoint.
- SCIM ETags support. :pr:`335`
- Allow access to SCIM endpoints with admin access tokens. :pr:`336`
- SCIM ``/Me`` endpoint. :pr:`336`

[0.2.3] - 2026-03-24
--------------------

Fixed
^^^^^
- SCIM server no longer crashes with a 500 error when querying or patching users that have a profile photo.
- SCIM server no longer returns an ``invalidSyntax`` error when a user has an empty ``profile_url``.

[0.2.2] - 2026-03-20
--------------------

Fixed
^^^^^
- ``ui_locales_supported`` in OIDC well-known now uses BCP 47 language tags (hyphens) instead of POSIX locale codes (underscores).

[0.2.1] - 2026-02-25
--------------------

Fixed
^^^^^
- Fix alg selection on JWT emission.

[0.2.0] - 2026-02-25
--------------------

Added
^^^^^
- CORS support for OIDC and SCIM endpoints. :issue:`332`
- OIDC ``amr`` claim support. :issue:`302`
- Server-side sessions.
- Captcha protection. :issue:`211` :pr:`310`
- Support for Python 3.14. :pr:`313`
- Integration test suite. :issue:`320`
- Requests are redirected to ``SERVER_NAME`` when the HTTP Host header does not match.
- WebAuthn authentication factor implementation. :issue:`296`

Fixed
^^^^^
- CSP violation caused by Fomantic-UI inline styles.
- LDAP: OTP feature is now disabled when the OTP module is not loaded in OpenLDAP.
- LDAP: ``PostReadControl`` only requests attributes that exist in the LDAP schema.
- Password reset no longer bypasses MFA.
- Usernames don't appear in the photos URLs.
- Include missing Babel data in the pyinstaller binary. :issue:`318`
- ID token signing now selects a key compatible with the client's ``id_token_signed_response_alg``.
- OIDC discovery signing algorithm claims are now dynamically computed from server keys. :issue:`323`
- Explicitly make RSA keys mandatory.
- When the scope parameter is omitted from authorization requests, the client's configured scope is now used as the default value.
- Password field autofocus. :issue:`325`
- Broken photo upload. :issue:`327`
- Disable HTMX boosting for redirections after redirections. :issue:`334`
- Fix HTMX resetting inputs :issue:`335`

[0.1.0] - 2025-11-13
--------------------

Added
^^^^^
- Multiple account sessions. :issue:`100`

[0.0.89] - 2025-11-12
---------------------

Added
^^^^^
- Button to show and hide passwords. :issue:`160`

Fixed
^^^^^
- Fixed proxy header handling to correctly generate HTTPS URLs when behind reverse proxies.

[0.0.88] - 2025-11-06
---------------------

Added
^^^^^
- Restored the support for string ``JWKS`` in configuration.

Fixed
^^^^^
- Support OIDC ``ui_locales`` parameter. :issue:`108`

[0.0.87] - 2025-11-02
---------------------

.. warning::

    - ``DYNAMIC_CLIENT_REGISTRATION_TOKENS`` removed in favor of JWT tokens.
    - ``MANAGE_GROUPS`` permission is renamed ``MANAGE_ALL_GROUPS``.
    - ``CONFIG`` environment variable renamed to ``CANAILLE_CONFIG``.
    - ``ENV_FILE`` environment variable renamed to ``CANAILLE_ENV``.

Added
^^^^^
- Per-user group management. :issue:`95` :pr:`299`
- ``OTP_LIFETIME`` configuration parameter.
- ``TOTP_LIFETIME`` configuration parameter.
- Task worker for long-running operations. :issue:`251` :pr:`300`

Fixed
^^^^^
- Password autofill.
- Conditionally load CLI to avoid crash when optional dependencies are missing.

Changed
^^^^^^^
- Remove ``DYNAMIC_CLIENT_REGISTRATION_TOKENS`` in favor of JWT tokens. :issue:`272`
- Rename ``CONFIG`` to ``CANAILLE_CONFIG`` and ``ENV_FILE`` to ``CANAILLE_ENV`` for consistency.

Removed
^^^^^^^
- Remove the web interface to see authorization codes.

[0.0.86] - 2025-09-30
---------------------

Fixed
^^^^^
- Hypercorn launch with proxy settings turned on.

[0.0.85] - 2025-09-25
---------------------

Added
^^^^^
- Hypercorn can be configured by env vars, config file or CLI args. :issue:`280` :pr:`297`
- Hypercorn ``PROXY_MODE`` and ``PROXY_TRUSTED_HOPS`` settings to handle deployment behind proxies.

[0.0.84] - 2025-09-19
---------------------

Fixed
^^^^^
- The ``max_age`` parameter of session cookies is an int.

[0.0.83] - 2025-09-19
---------------------

.. warning::

    Manual migration required for LDAP backend: remove any existing ``oauthTrusted``
    attributes from client entries.
    Please follow the :ref:`ldap_schema_update` section.

Added
^^^^^
- OIDC originated connections display information about the client application on all
  the authentication pages. :issue:`271`
- Account selection screen on login page. Previously logged-in users are displayed
  as clickable cards with photos and names for quick re-authentication. :issue:`277`
- "Remember me" checkbox on login page. When checked (default), creates a 365-day
  session and adds user to login history. When unchecked, session expires on
  browser close and user is not saved to login history.

Changed
^^^^^^^
- Replace client ``trusted`` attribute with dynamic ``TRUSTED_DOMAINS`` configuration.
  Clients are now automatically trusted based on their ``client_uri`` domain matching
  patterns in the ``TRUSTED_DOMAINS`` setting. :issue:`290`

Fixed
^^^^^
- The SCIM endpoint correctly manages patching user passwords.
- Locale guessing prefer prefix matches. :issue:`128`
- Make the ``get`` command flags accept negative boolean. :issue:`266`
- The SQL backend can perform exact match searches on JSON list attributes. :issue:`278`
- Fix HTMX swapping for inline validation on email fields. :issue:`279`
- Fix Docker commands in the documentation. :issue:`283`
- Remove deprecated ``X-XSS-Protection`` header example in web server configurations. :issue:`293`

[0.0.82] - 2025-08-26
---------------------

Fixed
^^^^^
- Don't display the welcome flash when redirected to a client application after login.
- Sign OIDC ``id_token`` according to ``id_token_signed_response_alg`` client metadata.

[0.0.81] - 2025-08-23
---------------------

Fixed
^^^^^
- JWK algorithm detection with OKP keys.
- OIDC Client ``acess_token`` and ``refresh_token`` are unique in the SQL backend.
- The OIDC metadata indicate that some more algs, including `EdDSA` are supported.

Added
^^^^^
- OIDC ``iat`` claims are now float, with milli/micro-second precision. :issue:`292`
- LDAP dates are stored with milliseconds precision and timezones.

[0.0.80] - 2025-08-22
---------------------

Fixed
^^^^^
- Error during JWK generation.

[0.0.79] - 2025-08-22
---------------------

Changed
^^^^^^^
- Default JWK are OKP instead of RSA.

Fixed
^^^^^
- SCIM server advertise that ``externalId`` fields are not supported.
- Fix a bug happening at OIDC logout when ``post_logout_redirect_uri`` is empty.

Added
^^^^^
- Deterministic default JWK generation base on the ``SECRET_KEY``.
- Model management CLI have ``--quiet`` and ``--ignore_errors`` parameters. :issue:`291`
- SCIM PATCH server-side operations support. :pr:`285`

[0.0.78] - 2025-07-25
---------------------

Fixed
^^^^^
- Fix ``fake_groups`` call with no user.

[0.0.77] - 2025-06-20
---------------------

.. warning::

    This version comes with a configuration breaking change.

    The authentication factors configuration part have been reworked:

    - ``CANAILLE.EMAIL_OTP`` and ``CANAILLE.SMS_OTP`` have been removed.
    - ``CANAILLE.AUTHENTICATION_FACTORS`` has been introduced as a replacement.

Changed
^^^^^^^
- The configuration parameter :attr:`~canaille.core.configuration.CoreSettings.AUTHENTICATION_FACTORS` is added.
  The configuration parameters ``EMAIL_OTP`` and ``SMS_OTP`` are removed. :pr:`279`

[0.0.76] - 2025-06-06
---------------------

Fixed
^^^^^
- bs4 is not required for test mode.

[0.0.75] - 2025-06-06
---------------------

.. warning::

    This version comes with a configuration breaking change.

    The OIDC configuration part have been reworked:

    - ``CANAILLE_OIDC.JWT.MAPPING`` becomes ``CANAILLE_OIDC.USERINFO_MAPPING``
    - ``CANAILLE.JWT`` is removed. You can migrate your keys with this script:

    .. code-block:: python

        import tomlkit
        from joserfc import jwk

        with open("canaille.toml") as fd:
            config = tomlkit.load(fd)

        key = jwk.RSAKey.import_key(config["CANAILLE_OIDC"]["JWT"]["PRIVATE_KEY"])
        config["CANAILLE_OIDC"]["ACTIVE_JWKS"] = [key.as_dict()]

        with open("canaille.toml", "w") as fd:
            config = tomlkit.dump(config, fd)

.. warning::

    This version comes with a schema breaking change.
    The LDAP schema has evolved. If you use the LDAP schema, please follow the :ref:`ldap_schema_update` section.

Changed
^^^^^^^
- Reworked the JWK configuration. :issue:`119`
- OIDC UserInfo endpoint is managed with Authlib. :issue:`244`
- The default behavior of ``canaille config dump`` is to write the configuration in the standard output.

Added
^^^^^
- Support for :rfc:`RFC9101 JWT-Secured Authorization Request (JAR) <9101>` :issue:`254`
- Adds a docker image on hubdocker :issue:`262`
- Update the doc to use and update the docker image :issue:`260`

Fixed
^^^^^
- The email field was losing focus when updated with HTMX. :issue:`279`

[0.0.74] - 2025-04-24
---------------------

Added
^^^^^
- Mock gettext when ``flask-babel`` dependency is not installed.

[0.0.73] - 2025-04-23
---------------------

.. warning::

    This version comes with a schema breaking change.
    The LDAP schema has evolved. If you use the LDAP schema, please follow the :ref:`ldap_schema_update` section.

Added
^^^^^
- Support for OIDC authorization endpoint ``login`` and ``consent`` prompt parameters. :issue:`187`

Fixed
^^^^^
- Return errors as redirection parameters in the authorization endpoint.
- Clients without scope defined don't restrict scopes for token emission. :issue:`264`
- Userinfo ``address`` claim was not a JSON object. :issue:`269`

[0.0.72] - 2025-04-07
---------------------

.. warning::

    This version comes with a schema breaking change.
    The LDAP schema has evolved. If you use the LDAP schema, please follow the :ref:`ldap_schema_update` section.

Added
^^^^^
- ``updated_at`` claim in ``id_token`` and ``userinfo`` endpoint.
- Support for POST method in OIDC authorization endpoint. :issue:`263`

Fixed
^^^^^
- Client JWT authentication for OIDC refresh_token and password grants. :issue:`233`
- Ensure `id_token` has a `kid` header. :issue:`245`
- ``id_token`` session authentication time.
- Configuration exception when a feature is configured but its dependencies are missing.

[0.0.71] - 2025-03-31
---------------------

Fixed
^^^^^
- Remove config dump in about page.

[0.0.70] - 2025-03-28
---------------------

Added
^^^^^
- Add a :attr:`~canaille.core.configuration.CoreSettings.FORCE_HTTPS` configuration
  parameter to allow to disable https forced redirections.

[0.0.69] - 2025-03-28
---------------------

Added
^^^^^
- Configuration automatically discovers local SMTP server when available. :issue:`216`
- :class:`~canaille.oidc.configuration.OIDCSettings.ENABLE_OIDC` configuration parameter.
- Content Security Policy. :pr:`266`

Fixed
^^^^^
- Locked account cannot reset their password. :issue:`250`
- Canaille has default admin ACLs. :issue:`253`
- Phone number edition raising 400 with HTMX. :issue:`259`

[0.0.68] - 2025-03-18
---------------------

Fixed
^^^^^
- LDAP partial restore. :issue:`257`

[0.0.67] - 2025-03-18
---------------------

.. warning::

    This version comes with a schema breaking change.
    The LDAP schema has evolved. If you use the LDAP schema, please follow the :ref:`ldap_schema_update` section.

Added
^^^^^
- Full OIDC Dynamic Client Registration implementation. :issue:`231`

[0.0.66] - 2025-03-18
---------------------

.. warning::

    This version comes with a CLI breaking change.
    The :ref:`delete command <cli_delete>` don't take arguments anymore. ``canaille delete user XXX`` becomes ``canaille delete user --id XXX``.

Added
^^^^^
- The :ref:`delete command <cli_delete>` can use filter parameters.

[0.0.65] - 2025-03-18
---------------------

.. important::

   This version comes with security fix.
   It is strongly advised to update to this version as soon as possible.

Added
^^^^^
- Instructions in CONTRIBUTING.rst to update the docker image :issue:`59`
- Instructions in README.md to discover Canaille interface with a docker image :issue:`59`
- The :ref:`cli dump <cli_dump>` command can dump only some given models.
- Implement the :class:`~canaille.app.configuration.RootSettings.TRUSTED_HOSTS` configuration parameter, to secure password reset e-mails.
- :ref:`restore <cli_restore>` command implementation. :issue:`212` :issue:`215`

Fixed
^^^^^
- Prevent clients from registering with fragment components in their redirect uri :issue:`235`
- Ensure there is a `redirect_uri` in authorization requests from clients. :issue:`232`
- Display client TOS uri and policy uri in authorization page if set during client registration
- User group membership is ordered with the SQL backend. :issue:`169`

[0.0.64] - 2025-02-12
---------------------

.. warning::

    This version comes with a configuration breaking change.
    The configuration parameter ``CANAILLE_LDAP.USER_FILTER`` is removed in favor of
    :class:`~canaille.core.configuration.CoreSettings.LOGIN_ATTRIBUTES`.

Added
^^^^^
- Implement :rfc:`RFC7523 <7523>`. :issue:`112`
- Implement the :class:`~canaille.core.configuration.CoreSettings.LOGIN_ATTRIBUTES`
  configuration parameter, to tweak the login attributes. :issue:`196`

Fixed
^^^^^
- Client dynamic registration with the ``jwks`` parameter. :pr:`228`
- Use a custom LDAP image in the demo environment. :issue:`136`

[0.0.63] - 2025-02-06
---------------------

Added
^^^^^
- Implement :rfc:`RFC9207 <9207>`. :pr:`227`

[0.0.62] - 2025-02-05
---------------------

Fixed
^^^^^
- Canaille executable did not support i18n. :issue:`227`
- Dynamic `kid` parameter for JWKs. :issue:`222`

[0.0.61] - 2025-02-04
---------------------

Added
^^^^^
- Improve ``canaille config check`` output.

Fixed
^^^^^
- Fix SQL ``install`` command. :issue:`221`

[0.0.60] - 2025-02-03
---------------------

Added
^^^^^
- Add screenshots in the documentation. :issue:`210`
- Implement a ``canaille run`` command that runs a production server with Hypercorn. :pr:`219`
- Implement a ``canaille config dump`` command that create a commented config file. :pr:`223`
- Load configuration from local ``canaille.toml`` files. :pr:`225`

Changed
^^^^^^^
- Avoid displaying password strength progress bar in login form.
- Mysql extra depends on ``pymysql`` instead of ``mysql-connector``.
- :attr:`~canaille.app.configuration.RootSettings.SECRET_KEY` is not mandatory anymore, but displays warnings when unset. :pr:`221`
- Move the ``canaille check`` command under ``canaille config``.

Fixed
^^^^^
- Dynamic client registration with missing ``scope`` parameter. :issue:`221` :pr:`222`

[0.0.59] - 2025-01-10
---------------------

Fixed
^^^^^
- Fix password fields auto-refilling when input is reset. :issue:`218` :pr:`215`
- Fix HTMX integration with the email confirmation form. :pr:`216`

Changed
^^^^^^^
- Bump to HTMX 2.0.4

[0.0.58] - 2025-01-10
---------------------

Added
^^^^^
- ``--version`` option to the CLI. :pr:`209`
- Password hashing scheme customization with the :attr:`~canaille.backends.sql.configuration.SQLSettings.PASSWORD_SCHEMES` parameter. :issue:`175`
- `canaille dump` command option to perform full database dumps.
- Automatic SQL database migrations. :issue:`217` :pr:`214`

Changed
^^^^^^^
- CLI commands dump hashed passwords. :issue:`214`

Fixed
^^^^^^^
- A bug on updating user's settings. :issue:`206`

[0.0.57] - 2024-12-31
---------------------

Added
^^^^^
- Intruder lockout, controlled by the
  :attr:`~canaille.core.configuration.CoreSettings.ENABLE_INTRUDER_LOCKOUT`
  configuration setting. :issue:`173`
- Multi-factor authentication, controlled by the
  :attr:`~canaille.core.configuration.CoreSettings.OTP_METHOD`,
  ``EMAIL_OTP``,
  ``SMS_OTP`` configuration settings.
  :issue:`47`
- Password compromission check, controlled by the
  :attr:`~canaille.core.configuration.CoreSettings.ENABLE_PASSWORD_COMPROMISSION_CHECK` and
  :attr:`~canaille.core.configuration.CoreSettings.PASSWORD_COMPROMISSION_CHECK_API_URL` settings.
  :issue:`179`
- :attr:`~canaille.core.configuration.CoreSettings.ADMIN_EMAIL` configuration setting.
- OIDC ``client_credentials`` flow implementation. :issue:`207`
- Button in the client admin page to create client tokens.
- Basic SCIM implementation. :issue:`116` :pr:`197`
- Password expiry policy, controlled by the
  :attr:`~canaille.core.configuration.CoreSettings.PASSWORD_LIFETIME` configuration setting. :issue:`176`

Changed
^^^^^^^
- PostgreSQL and MySQL extras does not rely on libraries that need to be compiled.
- ``.env`` files are not loaded by default. The ``ENV_FILE`` env var must be passed so ``.env`` files are loaded.

[0.0.56] - 2024-11-07
---------------------

Fixed
^^^^^
- With LDAP backend, updating another user groups could result in a permission lost for the editor. :issue:`202`

Added
^^^^^
- :attr:`~canaille.core.configuration.CoreSettings.MAX_PASSWORD_LENGTH` and
  :attr:`~canaille.core.configuration.CoreSettings.MIN_PASSWORD_LENGTH` configuration options :issue:`174`
- Password strength visual indicator. :issue:`174`
- Security events logs. :issue:`177`
- Support for Python 3.13. :pr:`186`

Changed
^^^^^^^
- Update to `HTMX` 2.0.3. :pr:`184`
- Migrate the Python project management tool from poetry to uv. :pr:`187`
- The ``sql`` package extra is now split between ``sqlite``, ``postgresql`` and ``mysql``.

Removed
^^^^^^^
- End support for Python 3.9. :pr:`179`

[0.0.55] - 2024-08-30
---------------------

Changed
^^^^^^^
- Use poetry-core build backend. :pr:`178`

[0.0.54] - 2024-07-25
---------------------

Added
^^^^^
- Group member removal can be achieved from the group edition page. :issue:`192`
- Model management commands. :issue:`117` :issue:`54`

Changed
^^^^^^^
- Model `identifier_attributes` are fixed.
- Bump to `HTMX` 1.9.12. :pr:`172`

Fixed
^^^^^

- Dark theme colors for better readability.
- Crash for passwordless users at login when no SMTP server was configured.

[0.0.53] - 2024-04-22
---------------------

Added
^^^^^
- `env_prefix` `create_app`` variable can select the environment var prefix.

[0.0.52] - 2024-04-22
---------------------

Added
^^^^^
- `env_file` create_app variable can customize/disable the .env file.

Changed
^^^^^^^
- Locked users cannot be impersonated anymore.
- Minimum Python requirement is 3.9.

[0.0.51] - 2024-04-09
---------------------

Changed
^^^^^^^
- Display the menu bar on error pages.

[0.0.50] - 2024-04-09
---------------------

Added
^^^^^
- Sign in/out events are logged in. :issue:`177`

Fixed
^^^^^
- `HTMX` and `JAVASCRIPT` configuration settings.
- Compatibility with old sessions IDs.

[0.0.49] - 2024-04-08
---------------------

Fixed
^^^^^
- LDAP user group removal.
- Display an error message when trying to remove the last user from a group.

[0.0.48] - 2024-04-08
---------------------

Fixed
^^^^^
- LDAP ``objectClass`` guessing exception.

[0.0.47] - 2024-04-08
---------------------

Fixed
^^^^^
- Lazy permission loading exception.

[0.0.46] - 2024-04-08
---------------------

Fixed
^^^^^
- Saving an object with the LDAP backend keeps the ``objectClass`` un-managed by Canaille. :pr:`171`

[0.0.45] - 2024-04-04
---------------------

Changed
^^^^^^^
- Internal indexation mechanism of ``MemoryModel``.

[0.0.44] - 2024-03-29
---------------------

Fixed
^^^^^
- Fix the default LDAP ``USER_FILTER`` value.
- Fix the OIDC feature detection.

[0.0.43] - 2024-03-29
---------------------

.. warning::

    Configuration files must be updated.

Added
^^^^^

- Add ``created`` and ``last_modified`` datetime for all models.
- Sitemap to the documentation. :pr:`169`
- Configuration management with `pydantic-settings`. :issue:`138` :pr:`170`

Changed
^^^^^^^

- Use default Python logging configuration format. :issue:`188` :pr:`165`
- Bump to `HTMX` 1.99.11. :pr:`166`
- Use the standard tomllib Python module instead of `toml` starting from Python 3.11. :pr:`167`
- Use shibuya as the documentation theme :pr:`168`

[0.0.42] - 2023-12-29
---------------------

Fixed
^^^^^

- Avoid to fail on imports if ``cryptography`` is missing.

[0.0.41] - 2023-12-25
---------------------

Added
^^^^^

- OIDC support for the ``create`` value of the ``prompt`` parameter. :issue:`185` :pr:`164`

Fixed
^^^^^

- Correctly set up :attr:`~canaille.oidc.basemodels.Client.audience` during OIDC dynamic registration.
- ``post_logout_redirect_uris`` was ignored during OIDC dynamic registration.
- Group field error prevented the registration form validation.

[0.0.40] - 2023-12-22
---------------------

Added
^^^^^

- The ``THEME`` setting can be a relative path.

[0.0.39] - 2023-12-15
---------------------

Fixed
^^^^^

- Crash when no ACL were defined.
- OIDC Userinfo endpoint is also available in POST.
- Fix redirection after password reset. :issue:`159`

[0.0.38] - 2023-12-15
---------------------

Changed
^^^^^^^

- Convert all the `PNG` pictures in `Webp`. :pr:`162`
- Update to Flask 3. :issue:`161` :pr:`163`

[0.0.37] - 2023-12-01
---------------------

Fixed
^^^^^

- Handle 4xx and 5xx error codes with HTMX. :issue:`171` :pr:`161`

[0.0.36] - 2023-12-01
---------------------

Fixed
^^^^^

- Avoid crashing when LDAP groups references unexisting users.
- Password reset and initialization mails were only sent to the
  preferred user email address.
- Password reset and initialization mails were not sent at all the user
  addresses if one email address could not be reached.
- Password comparison was too permissive on login.
- Encrypt passwords in the SQL backend.

[0.0.35] - 2023-11-24
---------------------

Added
^^^^^

- Refresh token grant supports other client authentication methods. :pr:`157`
- Implement a SQLAlchemy backend. :issue:`30` :pr:`158`

Changed
^^^^^^^

- Model attributes cardinality is closer to SCIM model. :pr:`155`
- Bump to `HTMX` 1.9.9. :pr:`159`

Fixed
^^^^^

- Disable `HTMX` boosting during the OIDC dance. :pr:`160`

[0.0.34] - 2023-10-02
---------------------

Fixed
^^^^^

- Canaille installations without account lockabilty could not
  delete users. :pr:`153`

Added
^^^^^

- If users register or authenticate during a OAuth Authorization
  phase, they get redirected back to that page afterwards.
  :issue:`168` :pr:`151`
- The `flask-babel` and `pytz` libraries are now part of the `front` packaging extras.
- Bump to `fomantic-ui` 2.9.3. :pr:`152`
- Bump to `HTMX` 1.9.6. :pr:`154`
- Support for Python 3.12. :pr:`155`

[0.0.33] - 2023-08-26
---------------------

Fixed
^^^^^

- OIDC jwks endpoint do not return empty `kid` claim.

Added
^^^^^

- Documentation details on the Canaille models.

[0.0.32] - 2023-08-17
---------------------

Added
^^^^^

- Additional inmemory backend. :issue:`30` :pr:`149`
- Installation extras. :issue:`167` :pr:`150`

[0.0.31] - 2023-08-15
---------------------

Added
^^^^^

- Configuration option to disable the forced usage of OIDC `nonce` parameter. :pr:`143`
- Validate phone numbers with a regex. :pr:`146`
- Email verification. :issue:`41` :pr:`147`
- Account registration. :issue:`55` :pr:`133` :pr:`148`

Fixed
^^^^^

- The `check` command uses the default configuration values.

Changed
^^^^^^^

- Modals do not need use Javascript at the moment. :issue:`158` :pr:`144`

[0.0.30] - 2023-07-06
---------------------

.. warning::

    Configuration files must be updated.
    Check the new format with ``git diff 0.0.29 0.0.30 canaille/conf/config.sample.toml``

Added
^^^^^

- Configuration option to disable Javascript. :pr:`141`

Changed
^^^^^^^

- The configuration parameter ``USER_FILTER`` is parsed with Jinja.
- Configuration use ``PRIVATE_KEY_FILE`` instead of ``PRIVATE_KEY`` and ``PUBLIC_KEY_FILE`` instead of ``PUBLIC_KEY``.

[0.0.29] - 2023-06-30
---------------------

Fixed
^^^^^

- Disabled `HTMX` boosting on OIDC forms to avoid errors.

[0.0.28] - 2023-06-30
---------------------

Fixed
^^^^^

- A template variable was misnamed.

[0.0.27] - 2023-06-29
---------------------

.. warning::

    Configuration files must be updated.
    Check the new format with ``git diff 0.0.26 0.0.27 canaille/conf/config.sample.toml``

Added
^^^^^

- Configuration entries can be loaded from files if the entry key has a *_FILE* suffix
  and the entry value is the path to the file. :issue:`134` :pr:`134`
- Field list support. :issue:`115` :pr:`136`
- Pages are boosted with `HTMX`. :issue:`144` :issue:`145` :pr:`137`

Changed
^^^^^^^

- Bump to jquery 3.7.0. :pr:`138`

Fixed
^^^^^

- Profile edition when the user RDN was not ``uid``. :issue:`148` :pr:`139`

Removed
^^^^^^^

- Stop support for Python 3.7. :pr:`131`

[0.0.26] - 2023-06-03
---------------------

Added
^^^^^

- Implemented account expiration based on OpenLDAP ppolicy overlay. Needs OpenLDAP 2.5+.
  :issue:`13` :pr:`118`
- Timezone configuration entry. :issue:`137` :pr:`130`

Fixed
^^^^^

- Avoid setting ``None`` in JWT claims when they have no value.
- Display password recovery button on OIDC login page. :pr:`129`

[0.0.25] - 2023-05-05
---------------------

.. warning::

   Configuration files must be updated.
    Check the new format with ``git diff 0.0.25 0.0.24 canaille/conf/config.sample.toml``

Changed
^^^^^^^

- Renamed user model attributes to match SCIM naming convention. :pr:`123`
- Moved OIDC related configuration entries in ``OIDC``.
- Moved ``LDAP`` configuration entry to ``BACKENDS.LDAP``.
- Bumped to `HTMX` 1.9.0. :pr:`124`
- ACL filters are no more LDAP filters but user attribute mappings. :pr:`125`
- Bumped to `HTMX` 1.9.2. :pr:`127`

Fixed
^^^^^

- ``OIDC.JWT.MAPPING`` configuration entry is really optional now.
- Fixed empty model attributes registration. :pr:`125`
- Password initialization mails were not correctly sent. :pr:`128`

[0.0.24] - 2023-04-07
---------------------

Fixed
^^^^^

- Fixed avatar update. :pr:`122`

[0.0.23] - 2023-04-05
---------------------

Added
^^^^^

- Organization field. :pr:`116`
- ETag and Last-Modified headers on user photos. :pr:`116`
- Dynamic form validation. :pr:`120`

Changed
^^^^^^^

- UX rework. Submenu addition. :pr:`114`
- Properly handle LDAP date timezones. :pr:`117`

Fixed
^^^^^

- CSRF protection on every forms. :pr:`119`

[0.0.22] - 2023-03-13
---------------------

Fixed
^^^^^
- The `Faker` library is not imported anymore when the `clean` command is called.

[0.0.21] - 2023-03-12
---------------------

Added
^^^^^

- Display TOS and policy URI on the consent list page. :pr:`102`
- Admin token deletion. :pr:`100` :pr:`101`
- Revoked consents can be restored. :pr:`103`
- Trusted clients are displayed in the user consent list,
  and their consents can be revoked. :issue:`69` :pr:`103`
- A ``populate`` command can be used to fill the database with
  random users generated with faker. :pr:`105`
- SMTP SSL support. :pr:`108`
- Server side pagination. :issue:`114` :pr:`111`
- Department number support. :issue:`129`
- Address edition support (but not in the OIDC claims yet). :pr:`112`
- Title edition support. :pr:`113`

Fixed
^^^^^

- Client deletion also deletes related :class:`~canaille.oidc.basemodels.Consent`, :class:`~canaille.oidc.basemodels.Token` and
  :class:`~canaille.oidc.basemodels.AuthorizationCode` objects. :issue:`126` :pr:`98`

Changed
^^^^^^^

- Removed the `DataTables` Javascript library.

[0.0.20] - 2023-01-28
---------------------

Added
^^^^^

- Spanish translation. :pr:`85` :pr:`88`
- Dedicated connectivity test email. :pr:`89`
- Update to jquery 3.6.3. :pr:`90`
- Update to fomantic-ui 2.9.1. :pr:`90`
- Update to DataTables 1.13.1. :pr:`90`

Fixed
^^^^^

- Fix typos and grammar errors. :pr:`84`
- Fix wording and punctuation. :pr:`86`
- Fix HTML lang tag. :issue:`122` :pr:`87`
- Automatically trims the HTML translated strings. :pr:`91`
- Fixed dynamic registration scope management. :issue:`123` :pr:`93`

[0.0.19] - 2023-01-14
---------------------

Fixed
^^^^^

- Ensures the token `expires_in` claim and the `access_token` `exp` claim
  have the same value. :pr:`83`

[0.0.18] - 2022-12-28
---------------------

Fixed
^^^^^

- OIDC end_session was not returning the ``state`` parameter in the
  ``post_logout_redirect_uri``. :pr:`82`

[0.0.17] - 2022-12-26
---------------------

Fixed
^^^^^

- Fixed group deletion button. :pr:`80`
- Fixed post requests in oidc clients views. :pr:`81`

[0.0.16] - 2022-12-15
---------------------

Fixed
^^^^^

- Fixed LDAP operational attributes handling.

[0.0.15] - 2022-12-15
---------------------

Added
^^^^^

- User can chose their display name. :pr:`77`
- Bumped to Authlib 1.2. :pr:`78`
- Implemented :rfc:`RFC7592 <7592>` OAuth 2.0 Dynamic Client Registration Management
  Protocol. :pr:`79`
- Add the ``nonce`` parameter to the ``claims_supported`` server metadata list.

[0.0.14] - 2022-11-29
---------------------

Fixed
^^^^^
- Fixed translation catalogs packaging.

[0.0.13] - 2022-11-21
---------------------

Fixed
^^^^^

- Fixed a bug on the contacts field in the admin client form following
  the LDAP schema update of 0.0.12.
- Fixed a bug happening during RP initiated logout on clients without
  `post_logout_redirect_uri` defined.
- Gitlab CI fix. :pr:`64`
- Fixed `client_secret` display on the client administration page. :pr:`65`
- Fixed non-square logo CSS. :pr:`67`
- Fixed schema path on installation. :pr:`68`
- Fixed RFC7591 ``software_statement`` claim support. :pr:`70`
- Fixed client preconsent disabling. :pr:`72`

Added
^^^^^

- Python 3.11 support. :pr:`61`
- ``apparmor`` slapd configuration instructions in the documentation page for contributions. :pr:`66`
- ``preferredLanguage`` attribute support. :pr:`75`

Changed
^^^^^^^

- Replaced the use of the deprecated `FLASK_ENV` environment variable by
  `FLASK_DEBUG`.
- Dynamically generate the server metadata. Users won't have to copy and
  manually edit ``oauth-authorizationserver.json`` and
  ``openid-configuration.json``. :pr:`71`
- The `FROM_ADDR` configuration option is not mandatory anymore. :pr:`73`
- The `JWT.ISS` configuration option is not mandatory anymore. :pr:`74`

[0.0.12] - 2022-10-24
---------------------

Added
^^^^^

- Basic WebFinger endpoint. :pr:`59`
- Bumped to FomanticUI 2.9.0.
- Implemented Dynamic Client Registration. :pr:`60`

[0.0.11] - 2022-08-11
---------------------

Added
^^^^^

- Default theme has a dark variant. :pr:`57`

Fixed
^^^^^

- Fixed missing ``canaille`` binary. :pr:`58`

[0.0.10] - 2022-07-07
---------------------

Fixed
^^^^^

- Online demo. :pr:`55`
- The consent page was displaying scopes not supported by clients. :pr:`56`
- Fixed end session when user are already disconnected.

[0.0.9] - 2022-06-05
--------------------

Added
^^^^^

- ``DISABLE_PASSWORD_RESET`` configuration option to disable password recovery. :pr:`46`
- ``edit_self`` ACL permission to control user self edition. :pr:`47`
- `RP-initiated logout` implementation. :pr:`54`

Changed
^^^^^^^

- Bumped to Authlib 1. :pr:`48`
- Various documentation improvements. :pr:`50`
- Use poetry instead of setuptools as project management tool. :pr:`51`
- Additional tests for the OIDC ``nonce`` parameter. :pr:`52`

Fixed
^^^^^
- ``HIDE_INVALID_LOGIN`` behavior and default value.
- Compiled translation catalogs are not versioned anymore. :pr:`49` :pr:`53`

[0.0.8] - 2022-03-15
--------------------

Fixed
^^^^^

- Fixed dependencies.

[0.0.7] - 2022-03-15
--------------------

Fixed
^^^^^

- Fixed spaces and escaped special char in LDAP ``cn/dn`` attributes. :pr:`43`

[0.0.6] - 2022-03-08
--------------------

Changed
^^^^^^^

- Access token are JWT. :pr:`38`

Fixed
^^^^^

- Default groups on invitations. :pr:`41`
- LDAP schemas are shipped within the Canaille package. :pr:`42`

[0.0.5] - 2022-03-03
--------------------

Changed
^^^^^^^

- LDAP model objects have new identifiers. :pr:`37`

Fixed
^^^^^

- Admin menu dropdown display. :pr:`39`
- ``GROUP_ID_ATTRIBUTE`` configuration typo. :pr:`40`

[0.0.4] - 2022-02-16
--------------------

Added
^^^^^

- Client pre-authorization. :pr:`11`
- LDAP permissions check with the check command. :pr:`12`
- Update consents when a scope required is larger than the scope of an already
  given consent. :pr:`13`
- Theme customization. :pr:`15`
- Logging configuration. :pr:`16`
- Installation command. :pr:`17`
- Invitation links. :pr:`18`
- Advanced permissions. :pr:`20`
- An option to not use OIDC. :pr:`23`
- Disable some features when no SMTP server is configured. :pr:`24`
- Login placeholder dynamically generated according to the configuration. :pr:`25`
- Added an option to tune object IDs. :pr:`26`
- Avatar support. :pr:`27`
- Dynamical and configurable JWT claims. :pr:`28`
- UI improvements. :pr:`29`
- Invitation links expiration. :pr:`30`
- Invitees can choose their IDs. :pr:`31`
- LDAP backend refactoring. :pr:`35`

Fixed
^^^^^

- Fixed ghost members in a group. :pr:`14`
- Fixed email sender names. :pr:`19`
- Fixed filter being not escaped. :pr:`21`
- Demo script good practices. :pr:`32`
- Binary path for Debian. :pr:`33`
- Last name was not mandatory in the forms while this was mandatory
  in the LDAP server. :pr:`34`
- Spelling typos. :pr:`36`

[0.0.3] - 2021-10-13
--------------------

Added
^^^^^

- Two-steps sign-in. :issue:`49`
- Tokens can have several audiences. :issue:`62` :pr:`9`
- Configuration check command. :issue:`66` :pr:`8`
- Groups management. :issue:`12` :pr:`6`

Fixed
^^^^^

- Introspection access bugfix. :issue:`63` :pr:`10`
- Introspection sub claim. :issue:`64` :pr:`7`

[0.0.2] - 2021-01-06
--------------------

Added
^^^^^

- Login page is responsive. :issue:`1`
- Adapt mobile keyboards to login page fields. :issue:`2`
- Password recovery interface. :issue:`3`
- User profile interface. :issue:`4`
- Renamed the project *Canaille*. :issue:`5`
- Command to remove old tokens. :issue:`17`
- Improved password recovery email. :issue:`14` :issue:`26`
- Use Flask `SERVER_NAME` configuration variable instead of `URL`. :issue:`24`
- Improved consents page. :issue:`27`
- Admin user page. :issue:`8`
- Project logo. :pr:`29`
- User account self-deletion can be enabled in the configuration with `SELF_DELETION`. :issue:`35`
- Admins can impersonate users. :issue:`39`
- Forgotten page UX improvement. :pr:`43`
- Admins can remove clients. :pr:`45`
- Option `HIDE_INVALID_LOGIN` that can be unactivated to let the user know if
  the login he attempt to sign in with exists or not. :pr:`48`
- Password initialization mail. :pr:`51`

Fixed
^^^^^

- Form translations. :issue:`19` :issue:`23`
- Avoid to use Google Fonts. :issue:`21`

Removed
^^^^^^^

- 'My tokens' page. :issue:`22`

[0.0.1] - 2020-10-21
--------------------

Added
^^^^^

- Initial release.
