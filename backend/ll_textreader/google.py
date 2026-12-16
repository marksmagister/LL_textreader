"""The Google half of signing in. Authorization code flow, exchanged server-side.

Small on purpose, and the two things it does *not* do are the interesting ones.

**No JWT library, and no signature check.** Signature verification exists for ID
tokens that reach you through a browser, where anybody could have written them.
Ours arrives in the body of a TLS response from Google's token endpoint, to a
request we made, authenticated with our own client secret — the channel is the
proof, and Google documents this exemption for exactly this flow. What we do
check is `aud`, so a token minted for a different application cannot be replayed
at us. That removes a dependency, a JWKS cache, and every key-rotation bug.

**No HTTP library.** The urllib calls live in `oidc.py`, shared with Authelia.

If this ever has to work without reaching Google at sign-in time, local
verification against the JWKS is the swap, and it is the only thing that changes.
"""

from __future__ import annotations

import urllib.parse

from .config import settings
from .oidc import Identity, SignInError, challenge_for, claims_of, post_form

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

# openid/email/profile are Google's *non-sensitive* scopes, which is what lets
# this app publish to production without going through verification. Adding
# anything else to this list changes that, and is not a small decision.
SCOPES = "openid email profile"


def authorize_url(state: str, verifier: str) -> str:
    """Where to send the browser."""
    query = urllib.parse.urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            "code_challenge": challenge_for(verifier),
            "code_challenge_method": "S256",
            # Ask for an account each time rather than silently reusing whichever
            # one the browser is already signed into. On a shared machine the
            # silent version signs you in as somebody else's Google account.
            "prompt": "select_account",
        }
    )
    return f"{AUTH_URL}?{query}"


def exchange(code: str, verifier: str) -> Identity:
    """Trade the one-time code for an identity."""
    if not settings.google_configured:
        raise SignInError("google sign-in is not configured on this server")
    payload = post_form(
        TOKEN_URL,
        {
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        },
    )
    token = payload.get("id_token")
    if not token:
        raise SignInError("no id_token in google's answer")
    claims = claims_of(token)

    # The one check that matters: a token minted for another application must not
    # be usable here. Everything else about the token is guaranteed by the fact
    # that it came back over TLS from the request we just made.
    if claims.get("aud") != settings.google_client_id:
        raise SignInError("that token was issued for a different application")
    sub = claims.get("sub")
    if not sub:
        raise SignInError("no subject in google's answer")

    # An unverified address is one Google has not proved belongs to the person.
    # We never key on the address, so this is not load-bearing for security — but
    # storing one that might belong to someone else would be a lie in the UI.
    email = claims.get("email") if claims.get("email_verified") else None
    return Identity(
        sub=str(sub),
        email=email,
        name=str(claims.get("name") or "").strip(),
        picture=claims.get("picture"),
    )
