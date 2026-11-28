# Handoff: Observatory remediation lane (2026-11-28)

## Objective

Close the ten Observatory findings routed here by the Fabric CEO (request `abab6d00`,
Observatory thread `12a22aaa`): one leaked production secret, one missing spend ceiling,
eight dependency advisories in `backend/uv.lock`. Run from a studio-agent session on the
Mac Studio (`session-idle-pull-checkmydata-remediation-20261128`).

## What was done

Branch `fix/observatory-remediation-20261128`, one PR.

| # | Finding | State | Evidence |
|---|---|---|---|
| 1 | `checkmydata-ai/prod/DATABASE_URL` leaked, unclosed | **Not rotated here, by instruction.** Runbook below for the owner or partner | this file |
| 2 | No daily dollar ceiling for unpaid accounts | Fixed: USD 1 a day for no plan, a lookup failure and a trial, billing on only | `backend/tests/unit/test_unpaid_accounts_spend_one_dollar_a_day.py` |
| 3 | anyio | 4.13.0 to 4.16.0 | `backend/uv.lock` |
| 4 | certifi | 2026.2.25 to 2026.11.20 | `backend/uv.lock` |
| 5 | cryptography | 46.0.6 to 50.0.2 | `backend/uv.lock` |
| 6 | gitpython | 3.1.46 to 3.2.1 | `backend/uv.lock` |
| 7 | pyjwt | 2.12.1 to 2.15.1 | `backend/uv.lock` |
| 8 | starlette | 1.0.0 to 1.10.0 | `backend/uv.lock` |
| 9 | chromadb 1.5.5, no fixed release (GHSA-f4j7-r4q5-qw2c, GHSA-36p7-vc44-83pf) | Workaround: the vulnerable surface is the Chroma HTTP server, which the product never runs; guarded by a test, named at boot | `backend/tests/unit/ops/test_chromadb_server_is_never_reachable.py`, `backend/app/ops/capability_report.py` |
| 10 | python-jose 3.5.0, no fixed release (GHSA-3qf3-8w2g-rqmx) | Replaced by PyJWT | `backend/app/services/auth_service.py`, `backend/tests/unit/test_auth_service.py` |

The floors are in `backend/pyproject.toml`, because CI and the Docker images install with
`pip install -e ".[dev]"` / `pip install ".[redis]"` and never read `uv.lock`. The lock had
not been regenerated since 2026-05-15, so `uv lock` also brought it in line with the
dependencies added since (stripe, sentry-sdk and others): that is most of its diff.

Adjacent defect found and fixed: `sentry-sdk[fastapi]>=2.0.0` had no ceiling and a fresh
install now resolves 3.0.1, which removed `sentry_sdk.scrubber` (`app/core/sentry.py:28`).
Every test that boots the app failed with `ModuleNotFoundError`. Held at `<3`.

## Decisions

- **USD 1 applies only with `BILLING_ENABLED=true`.** That is the hosted service, where
  the operator's key pays for every call. A self-hosted install (billing off) pays its own
  provider and nobody sold it a ceiling; changing it would break what works there.
- **A trial gets the same USD 1**, never more than its plan's own daily ceiling.
- **A failed entitlement lookup is treated as an unpaid account** (USD 1), not as an
  unlimited one. Before, that branch dropped the dollar ceiling entirely.
- **chromadb stays.** pgvector embeds with chromadb's bundled ONNX MiniLM
  (`app/knowledge/pgvector_store.py:131`), so the package cannot leave the image. No
  chromadb release fixes either advisory as of 2026-11-28 (GitHub advisory database:
  vulnerable through 1.5.9, `first_patched_version: null`).

## Finding 1: `DATABASE_URL` runbook (owner or partner)

What this session could check: the Mac Studio vault holds **no** `checkmydata-ai` slot
(`use_secret.py names checkmydata-ai`: nothing), and the Studio's Heroku CLI is signed out.
What the repository records (`docs/handoffs/2026-10-11-hosted-product-off.md`): on
2026-10-11 the Supabase project `CheckMyData` was **deleted** and the Heroku
`heroku-postgresql` add-on **destroyed**, after `pg_dump` backups. Those are the only two
databases `DATABASE_URL` has pointed at (Supabase since 2026-08-29, Heroku before). So the
leaked value most likely opens nothing today. Verify that, then close the leak with that
evidence; rotate only if a database turns out to still exist.

1. **Verify the target is gone** (MacBook, where the slot lives): read only the host of
   the slot, never the value, and confirm its database no longer exists: Supabase
   Management API lists no `CheckMyData` project, `heroku addons -a checkmydata-api` lists
   no Postgres.
2. **If gone:** `vault.py settle checkmydata-ai prod DATABASE_URL --how "target database
   deleted 2026-10-11 (Supabase project removed, heroku-postgresql destroyed); verified
   <date>"`, then `heroku config:unset DATABASE_URL HEROKU_PG_ROLLBACK_URL -a
   checkmydata-api` so a relaunch cannot pick up a dead credential.
3. **If a database still exists:** reset the database user's password at the provider;
   `vault.py rotate checkmydata-ai prod DATABASE_URL` with the new URL on stdin; set it on
   every consumer (`heroku config:set DATABASE_URL=... -a checkmydata-api`; the release
   phase runs migrations against it); confirm one connection works; revoke the old
   password; `vault.py settle` with that evidence.

This is the partner's production: no step of it was done from this session.

## Checks run

See the PR description for the exact commands and counts.

## Open

- Finding 1 waits on the owner or partner (runbook above).
- Deploy: the hosted product is off (0 dynos since 2026-10-11), so nothing backend ships
  now. The site deploy (`deploy.yml`, manual) does not include the backend.

## Next task

The owner or partner runs the `DATABASE_URL` runbook above and reports the result on
Observatory thread `12a22aaa`.
