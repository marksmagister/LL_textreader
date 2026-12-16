"""What Google and Authelia sign-in have in common: PKCE, reading an ID token,
and talking to a token endpoint. Each provider's own rules live in its module.

No HTTP library and no JWT library — see google.py for why the signature is not
checked: the token arrives over TLS in the answer to a request we made with our
own client secret, so the channel is the proof.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

TIMEOUT = 15


class SignInError(Exception):
    """The identity provider refused, or answered with something unusable."""


@dataclass(frozen=True)
class Identity:
    sub: str
    email: str | None
    name: str
    picture: str | None


def make_verifier() -> str:
    """PKCE code verifier: a high-entropy string we keep and the provider never sees."""
    return secrets.token_urlsafe(48)


def challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def claims_of(id_token: str) -> dict:
    """The payload of a JWT, without verifying its signature. See the module docstring."""
    parts = id_token.split(".")
    if len(parts) != 3:
        raise SignInError("malformed id_token")
    payload = parts[1]
    # base64url without padding, which is how JWTs are written.
    payload += "=" * (-len(payload) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SignInError(f"unreadable id_token: {exc}") from None
    if not isinstance(claims, dict):
        raise SignInError("id_token payload is not an object")
    return claims


def _send(req: urllib.request.Request) -> dict:
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            body = json.loads(resp.read(1 << 20))
    except urllib.error.HTTPError as exc:
        # The provider puts the actual reason in the body, and it is the difference
        # between "your clock is wrong" and "that redirect URI is not registered".
        detail = exc.read(4096).decode("utf-8", "replace")
        raise SignInError(f"{req.full_url} said {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SignInError(f"could not reach {req.full_url}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise SignInError(f"{req.full_url} answered with non-JSON: {exc}") from None
    if not isinstance(body, dict):
        raise SignInError(f"{req.full_url} answered with something that is not an object")
    return body


def post_form(url: str, fields: dict[str, str]) -> dict:
    """POST a form to a configured https endpoint and return the JSON answer."""
    data = urllib.parse.urlencode(fields).encode("ascii")
    return _send(
        urllib.request.Request(  # noqa: S310 — a configured https URL, not user input
            url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
    )


def get_json(url: str, bearer: str) -> dict:
    """GET a configured endpoint with an access token, e.g. userinfo."""
    return _send(
        urllib.request.Request(  # noqa: S310 — a configured https URL, not user input
            url, headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"}
        )
    )
