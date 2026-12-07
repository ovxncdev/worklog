"""Auth module: registration, login, JWT access tokens and login rate limiting.

- ``models.py``        The ``User`` table.
- ``schemas.py``       Request and response bodies.
- ``router.py``        ``/auth/register``, ``/auth/login``, ``/auth/me``.
- ``service.py``       The rules: registering, logging in, authenticating a token.
- ``repository.py``    User queries.
- ``security.py``      Argon2id hashing and JWT encoding and verification.
- ``rate_limit.py``    Failed-login counters in Redis.
- ``dependencies.py``  ``CurrentUser`` and friends, for protecting routes.

See ``docs/security.md`` for the decisions and their limitations.
"""
