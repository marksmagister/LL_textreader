"""Signing in with Authelia: links to an existing reader by email, never creates one.

The two network calls are stubbed; everything else — the flow cookie, the claim
checks, the linking and the session — is the real code.
"""

import base64
import json
from urllib.parse import parse_qs, urlparse

import pytest

from ll_textreader import authelia, db
from ll_textreader.config import settings

from .conftest import sign_in

ISSUER = "https://auth.example.org"


def _jwt(claims: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"e30.{body}.sig"


@pytest.fixture
def idp(env, monkeypatch):
    """Authelia configured, answering with whatever the test puts in `answer`."""
    monkeypatch.setattr(settings, "authelia_url", ISSUER)
    monkeypatch.setattr(settings, "authelia_client_id", "ll-textreader")
    monkeypatch.setattr(settings, "authelia_client_secret", "s3cret")
    monkeypatch.setattr(settings, "authelia_redirect_uri", "https://r.example/cb")
    answer = {
        "id_token": {"iss": ISSUER, "aud": ["ll-textreader"], "sub": "uuid-noah"},
        "userinfo": {"sub": "uuid-noah", "email": "Alice@Example.com", "email_verified": True},
    }
    sent = {}

    def post_form(url, fields):
        sent["token"] = (url, fields)
        return {"id_token": _jwt(answer["id_token"]), "access_token": "at"}

    def get_json(url, bearer):
        sent["userinfo"] = (url, bearer)
        return answer["userinfo"]

    monkeypatch.setattr(authelia, "post_form", post_form)
    monkeypatch.setattr(authelia, "get_json", get_json)
    return answer, sent


def _round_trip(client, state=None):
    start = client.get("/api/auth/authelia/start", follow_redirects=False)
    assert start.status_code == 302
    query = parse_qs(urlparse(start.headers["location"]).query)
    back = client.get(
        "/api/auth/authelia/callback",
        params={"code": "c", "state": state or query["state"][0]},
        follow_redirects=False,
    )
    return start, back


def _users():
    with db.connect() as conn:
        return conn.execute("SELECT id, email, authelia_sub FROM user ORDER BY id").fetchall()


def test_signs_in_to_the_reader_with_that_email(env, idp):
    alice = sign_in(env, "alice", "sub-alice")  # email alice@example.com
    env.cookies.clear()
    start, back = _round_trip(env)
    assert start.headers["location"].startswith(f"{ISSUER}/api/oidc/authorization?")
    assert back.headers["location"] == "/"
    assert env.get("/api/auth/me").json()["user"]["id"] == alice
    assert [tuple(r) for r in _users()] == [(alice, "alice@example.com", "uuid-noah")]


def test_once_linked_the_subject_is_the_key(env, idp):
    answer, _ = idp
    alice = sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    _round_trip(env)
    env.cookies.clear()
    answer["userinfo"]["email"] = "changed@example.com"
    _, back = _round_trip(env)
    assert back.headers["location"] == "/"
    assert env.get("/api/auth/me").json()["user"]["id"] == alice


def test_never_creates_an_account(env, idp):
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=noaccount"
    assert _users() == []


def test_an_unverified_email_links_nobody(env, idp):
    answer, _ = idp
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    answer["userinfo"]["email_verified"] = False
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=noaccount"
    assert _users()[0]["authelia_sub"] is None


def test_an_ambiguous_email_links_nobody(env, idp):
    sign_in(env, "alice", "sub-alice")
    with db.connect() as conn:
        conn.execute("INSERT INTO user (name, email) VALUES ('twin', 'ALICE@example.com')")
    env.cookies.clear()
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=noaccount"


@pytest.mark.parametrize(
    "field,value",
    [("aud", ["someone-else"]), ("iss", "https://evil.example"), ("sub", "")],
)
def test_a_token_not_meant_for_us_is_refused(env, idp, field, value):
    answer, _ = idp
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    answer["id_token"][field] = value
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=authelia"
    assert env.get("/api/auth/me").json()["user"] is None


def test_userinfo_for_another_subject_is_refused(env, idp):
    answer, _ = idp
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    answer["userinfo"]["sub"] = "uuid-someone-else"
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=authelia"


def test_a_forged_state_is_refused(env, idp):
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    _, back = _round_trip(env, state="forged")
    assert back.headers["location"] == "/?error=expired"


def test_sends_the_pkce_verifier_and_access_token(env, idp):
    _, sent = idp
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    _round_trip(env)
    url, fields = sent["token"]
    assert url == f"{ISSUER}/api/oidc/token"
    assert fields["code_verifier"] and fields["client_secret"] == "s3cret"
    assert sent["userinfo"] == (f"{ISSUER}/api/oidc/userinfo", "at")


def test_me_says_which_doors_are_open(env, idp, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    body = env.get("/api/auth/me").json()
    assert body["authelia"] is True and body["google"] is False


def test_unconfigured_authelia_is_a_503(env):
    assert env.get("/api/auth/authelia/start", follow_redirects=False).status_code == 503


def test_a_linked_reader_cannot_be_claimed_by_another_subject(env, idp):
    answer, _ = idp
    sign_in(env, "alice", "sub-alice")
    env.cookies.clear()
    _round_trip(env)
    env.cookies.clear()
    answer["id_token"]["sub"] = answer["userinfo"]["sub"] = "uuid-intruder"
    _, back = _round_trip(env)
    assert back.headers["location"] == "/?error=noaccount"
    assert _users()[0]["authelia_sub"] == "uuid-noah"


def test_plain_http_is_not_configured(env, idp, monkeypatch):
    monkeypatch.setattr(settings, "authelia_url", "http://auth.example.org")
    assert env.get("/api/auth/authelia/start", follow_redirects=False).status_code == 503
