from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LL_TEXTREADER_", env_file=".env", extra="ignore")

    db_path: Path = REPO_ROOT / "data" / "ll_textreader.db"
    data_dir: Path = REPO_ROOT / "data"
    host: str = "127.0.0.1"
    port: int = 8000
    # What the language menu offers. A model is loaded on first use of its
    # language and not before, so an entry here costs nothing until someone
    # reads in it — but each one that *is* used costs 200-500MB resident.
    languages: str = "fr,ru,it,ar"

    # The Claude Code CLI that translates Arabic (decisions/0031). Its token is
    # CLAUDE_CODE_OAUTH_TOKEN, read from the environment.
    claude_bin: str = "claude"

    # --- accounts (docs/decisions/0022) ---

    # Who may create an account, on *our* side. Note that this is the second
    # gate, not the first: the Google project is in Testing status, so only
    # addresses on its test-user list can reach the callback at all. That list
    # is the invite system, kept in Google's console rather than in a table here
    # (docs/decisions/0022).
    #
    # So "open" does not mean open to the world — it means "we impose no further
    # restriction beyond Google's list". The cap still matters as a backstop: if
    # the project is ever published, this is what stops the box filling up
    # before anyone notices. A lesson is 53.5 kB, so a hundred readers is
    # single-digit gigabytes even if they all read hard.
    #
    # "off" closes our door entirely without locking out anyone already in.
    signup: str = "open"
    max_users: int = 100

    google_client_id: str = ""
    google_client_secret: str = ""
    # Must match a redirect URI registered on the OAuth client, exactly.
    google_redirect_uri: str = ""

    # The maintainer's own login (docs/decisions/0026). Authelia never creates an
    # account: it signs in to the reader whose stored email matches the one
    # Authelia vouches for, and remembers the link. Google stays in the code and
    # is switched off by leaving its two values above empty.
    authelia_url: str = ""  # the issuer, e.g. https://auth.noahbisinger.de
    authelia_client_id: str = "ll-textreader"
    authelia_client_secret: str = ""
    # Must match a redirect URI on the Authelia client, exactly.
    authelia_redirect_uri: str = ""

    # How long a session survives without being used. Touched on every request,
    # so this is idle time and not a hard cap: reading daily never signs you out,
    # and a forgotten tab on a borrowed laptop expires on its own.
    session_days: int = 90

    # Cookies are Secure by default, which means they are ignored over plain
    # HTTP. That is right everywhere except localhost, where there is no TLS to
    # have — scripts/serve.sh turns it off for development only.
    cookie_secure: bool = True

    @property
    def language_list(self) -> list[str]:
        return [x.strip() for x in self.languages.split(",") if x.strip()]

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def authelia_configured(self) -> bool:
        # https only: the ID token's signature is not checked because it arrives
        # over TLS from this URL (authelia.py), so plain http would void that.
        return bool(
            self.authelia_url.startswith("https://")
            and self.authelia_client_secret
            and self.authelia_redirect_uri
        )


settings = Settings()
