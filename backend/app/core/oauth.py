"""Google sign-in (Authlib, OpenID Connect discovery). Only name and email are asked for.

If GAMES_GOOGLE_CLIENT_ID / _SECRET aren't set, oauth_client() returns None and the sign-in
routes answer 503.
"""

from __future__ import annotations

from authlib.integrations.starlette_client import OAuth

from app.config import settings

_GOOGLE_CONF_URL = "https://accounts.google.com/.well-known/openid-configuration"

_oauth: OAuth | None = None


def is_google_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def oauth_client() -> OAuth | None:
    global _oauth
    if not is_google_configured():
        return None
    if _oauth is None:
        oauth = OAuth()
        oauth.register(
            name="google",
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            server_metadata_url=_GOOGLE_CONF_URL,
            client_kwargs={"scope": "openid email profile"},
        )
        _oauth = oauth
    return _oauth
