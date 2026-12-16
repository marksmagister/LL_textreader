# 0026 — Sign in with Authelia, and Google switched off

**Status: decided 16 December 2026, by the maintainer.**

The maintainer runs Authelia at `auth.noahbisinger.de` as the one login for
everything on his server, and the reader is moving to `language.noahbisinger.de`.
He asked for that login here too, landing in the account he already reads in
(the one Google created for `bisinger.noah@gmail.com`), and said Google can be
frozen: "for now I don't intend to share the application", though it may come back.

## What was built

- **A second door, the same shape as the first.** `authelia.py` beside `google.py`,
  both on top of `oidc.py` (PKCE, reading the ID token, the token request). Same
  reasoning as 0022 for not checking the signature: the token comes over TLS in the
  answer to our own authenticated request. `aud`, `iss`, and that userinfo's `sub`
  matches the token's are checked.
- **Authelia never creates an account.** It is the maintainer's own login, not a
  way for strangers to arrive, so the cap, the language picker and the starter
  texts are Google's business only.
- **Linked once, by email, then by subject.** The first Authelia sign-in finds the
  reader whose stored email matches the one Authelia vouches for, case-insensitive,
  and writes `user.authelia_sub`. After that the subject is the key and the email is
  never read again. Refused if no reader matches, if two do, if the match is already
  linked, or if `email_verified` is not true.
- **Google is off by leaving its two values empty.** That gate already existed
  (`google_configured`), so there is no new flag. The code and its routes stay, and
  putting the values back turns it on.

## Why linking by email is acceptable here, when 0022 refused it

0022 keyed on `google_sub` and refused to key on the address because an address
can be changed by its owner or reassigned, and so inherit someone's lexicon. That
risk is about addresses *the signing-in person controls*. Authelia's addresses are
written by the maintainer into `users_database.yml`; nobody signing in can choose
one. And the address is used once, to find the row, not as the key thereafter.

What it costs: if that file ever held an address matching another reader, the
first Authelia login as that user would take over their account. With one reader
and one Authelia user this is the maintainer typing his own address. **If Authelia
ever gets a second user, revisit this.**

## The domain

Nothing in the app names its host. The move is the two redirect URIs in `.env`
(Authelia's, and Google's if it comes back) plus Caddy. Sessions are host-bound
cookies, so moving signs everyone out once.

One thing the move changes: `language.noahbisinger.de` is *same-site* with every
other `*.noahbisinger.de` service, so `SameSite=Lax` no longer separates the reader
from them. Low risk while every one of those is the maintainer's own, but a
subdomain serving other people's uploads would be worth an origin check on writes.
