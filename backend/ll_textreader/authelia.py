"""The Authelia half of signing in: the maintainer's own login at auth.noahbisinger.de.

Same authorization-code-with-PKCE flow as google.py, with two differences that
matter (docs/decisions/0026):

- **It never creates an account.** Authelia is the maintainer's own identity
  provider, not a way for strangers to arrive. An Authelia identity either is
  already linked to a reader, or is linked once to the reader whose stored email
  matches the address Authelia vouches for — and otherwise it is refused.
- **The email comes from userinfo**, because since 4.39 Authelia leaves it out of
  the ID token by default. One extra request, at sign-in only.
"""

from __future__ import annotations

import urllib.parse

from .config import settings
from .oidc import Identity, SignInError, challenge_for, claims_of, get_json, post_form

SCOPES = "openid email profile"


def _issuer() -> str:
    return settings.authelia_url.rstrip("/")


def authorize_url(state: str, verifier: str) -> str:
    """Where to send the browser."""
    query = urllib.parse.urlencode(
        {
            "client_id": settings.authelia_client_id,
            "redirect_uri": settings.authelia_redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            "code_challenge": challenge_for(verifier),
            "code_challenge_method": "S256",
        }
    )
    return f"{_issuer()}/api/oidc/authorization?{query}"


def exchange(code: str, verifier: str) -> Identity:
    """Trade the one-time code for an identity."""
    if not settings.authelia_configured:
        raise SignInError("authelia sign-in is not configured on this server")
    payload = post_form(
        f"{_issuer()}/api/oidc/token",
        {
            "code": code,
            "client_id": settings.authelia_client_id,
            "client_secret": settings.authelia_client_secret,
            "redirect_uri": settings.authelia_redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    token, access = payload.get("id_token"), payload.get("access_token")
    if not token or not access:
        raise SignInError("no id_token or access_token in authelia's answer")
    claims = claims_of(token)

    # As with Google: the token came over TLS from the request we made, so the
    # checks are that it was minted for us, by the issuer we configured.
    aud = claims.get("aud")
    if settings.authelia_client_id not in (aud if isinstance(aud, list) else [aud]):
        raise SignInError("that token was issued for a different application")
    if claims.get("iss") != _issuer():
        raise SignInError("that token was issued by a different server")
    sub = claims.get("sub")
    if not sub:
        raise SignInError("no subject in authelia's answer")

    info = get_json(f"{_issuer()}/api/oidc/userinfo", access)
    # userinfo must describe the same person the ID token does (OIDC Core 5.3.2).
    if info.get("sub") != sub:
        raise SignInError("userinfo describes a different subject")
    email = info.get("email") if info.get("email_verified") is True else None
    return Identity(
        sub=str(sub),
        email=str(email).strip() if email else None,
        name=str(info.get("name") or info.get("preferred_username") or "").strip(),
        picture=None,
    )
