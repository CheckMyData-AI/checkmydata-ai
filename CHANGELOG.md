# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Security: Observatory remediation lane (2026-11-28)

- **An unpaid account spends at most USD 1 of LLM a day on the hosted service.**
  `_no_plan()` carried a daily dollar ceiling of 0 (unlimited), and
  `UsageService.check_token_budget` dropped the dollar ceiling when it could not read the
  subscription. With billing on, both meant unlimited spend on the operator's key. New
  settings `NO_PLAN_DAILY_COST_LIMIT_USD` and `TRIAL_DAILY_COST_LIMIT_USD` (both `1.0`;
  `0` = none; negative refuses to boot) cap an account with no plan, a lookup failure and
  a `trialing` subscription. Billing off (self-hosted) is unchanged. Tests:
  `tests/unit/test_unpaid_accounts_spend_one_dollar_a_day.py`.
- **python-jose replaced by PyJWT.** python-jose <=3.5.0 carries GHSA-3qf3-8w2g-rqmx
  (HMAC algorithm confusion) with no fixed release. `AuthService` keeps the same token
  format; new tests refuse `alg: none` and a token that names another algorithm.
- **Dependency floors** (`backend/pyproject.toml`, `backend/uv.lock` regenerated):
  anyio 4.16.0, certifi 2026.11.20, cryptography 50.0.2, gitpython 3.2.1, PyJWT 2.15.1,
  starlette 1.10.0. `sentry-sdk` is held below 3: 3.0 removed `sentry_sdk.scrubber`, which
  `app/core/sentry.py` imports, so a fresh install failed every test that boots the app.
- **chromadb has no fixed release** for GHSA-f4j7-r4q5-qw2c and GHSA-36p7-vc44-83pf, both
  code injection through the Chroma HTTP server. The product never runs that server;
  `tests/unit/ops/test_chromadb_server_is_never_reachable.py` fails if anything under
  `app/` imports it or asks for `trust_remote_code`, and the boot capability report names
  both advisories when `CHROMA_SERVER_URL` is set.

### Changed: Resend retired, email goes through Cloudflare Email Sending (2026-11-13)

- The waitlist Worker (`frontend/worker/index.ts`) and the backend's transactional mail
  (`backend/app/services/email_service.py`) send through Cloudflare Email Sending
  (`POST /accounts/{id}/email/sending/send`), from `noreply@mail.checkmydata.ai`:
  Cloudflare refuses a same-domain send, so the sender is the onboarded subdomain.
  Waitlist mail still reaches `contact@checkmydata.ai`, which Email Routing delivers into
  Fabric Inbox. Settings: `CLOUDFLARE_EMAIL_API_TOKEN`, `CLOUDFLARE_EMAIL_ACCOUNT_ID`,
  `EMAIL_FROM`; `RESEND_API_KEY` and `RESEND_FROM_EMAIL` are gone, and so is the `resend`
  dependency.
- Cloudflare takes no idempotency key, so the backend retries only a send that cannot have
  gone (a 429, a request that never reached Cloudflare). A 5xx, a timeout or an answer
  without a message id may already have delivered the mail: it is reported as not sent and
  not retried, because a retry would be a second email.
- **Security:** `npm audit fix` (no `--force`) in `frontend/`: `@sentry/nextjs` and its
  bundler plugin past the critical advisory GHSA-mchm-gjx6-7h55, plus in-range updates;
  `npm audit --omit=dev --audit-level=high` passes again.

### Changed — checkmydata.ai is a static site on Cloudflare; hosting costs nothing (2026-10-12)

- The last running cost was the site's own Heroku dyno. `npm run build:site`
  (`SITE_EXPORT=1`) now builds a static export served by the Cloudflare Worker
  `checkmydata-site` (`frontend/wrangler.jsonc`); the Worker runs only for `/api/*` and
  serves the waitlist, with a Cloudflare rate-limit binding (5 per minute per address).
  Security headers and the retired-route redirects moved to `public/_headers` and
  `public/_redirects`. Both Heroku apps now run 0 dynos. `deploy.yml` deploys to
  Cloudflare by hand and verifies the live domain answers the way only the Worker can.
- **Fixed: the waitlist redirects no longer apply to a self-hosted build.** In the
  2026-10-11 change they lived in `next.config.ts` for every build, so a self-hoster's
  `/login` redirected to a waitlist. A plain `npm run build` is the standalone product
  again, with its headers and no redirects. `/dashboard/<id>` keeps its URL there through
  a rewrite to the one page the export prerenders.

### Changed — the hosted product is switched off; checkmydata.ai is a waitlist (2026-10-11)

- Operator decision, to stop the running cost. `checkmydata-api` runs no dynos and is in
  maintenance mode; its Heroku Postgres and Redis add-ons and the Supabase project were
  deleted after `pg_dump` backups (kept privately, outside Git). The deploy workflow no
  longer fires on a green CI run: it builds and releases the site only, by hand.
- The site's "Get Started" / "Log in" / "Try it now" CTAs now lead to a waitlist form
  (`#waitlist`). A sign-up is one email to `contact@checkmydata.ai` sent by the site's own
  Next.js server through Resend (`POST /api/waitlist`) — no database. A sign-up that was not
  mailed is reported to the visitor as a failure, never acknowledged.
- `/app`, `/login`, `/pricing`, `/dashboard/…` and the password/verification pages
  redirect to `/#waitlist`. Their code stays for a relaunch; self-hosting is unchanged.

### Fixed — a full rebuild interrupted part-way resumes, against its own tree (PRJ-06 T12a, #441)

- A restart during a full rebuild used to pay for all of it again: the run created a fresh
  checkpoint whenever `force_full` was set. A full run now continues a full checkpoint (an
  incremental run still never continues a full one), and a resume is checked out at the
  commit its checkpoint describes; if that commit is gone, the run starts from the top.

### Changed — a multi-connection project's nightly gives each connection its own job (T07d, #438)

- PRJ-07 S-08 remainder. The nightly sync ran every connection inside one job under one
  7 200 s ceiling; one connection measures ~2 300 s on production, so four could not fit a
  night. With more than one connection, each now runs as its own job with its own ceiling
  (`DAILY_SYNC_CONNECTION_JOB_TIMEOUT_SECONDS`, 7200), one after another, and writes its
  own row in the sync history. A one-connection project — every project in production
  today — is unchanged.

### Fixed — the sync history panel read a row the API had stopped returning (B-28, #437)

- Since the history moved to `indexing_runs` the panel showed no status icon, "NaNd ago",
  no error and no connection count, while both test suites stayed green: the panel's test
  mocked the retired row. The API now also returns the run's own verdict (`outcome` — a
  completed sync can be partial) and its steps, and one fixture pins the row for both
  sides.

### Fixed — a test's background work can no longer undo the next test's data (B-21, #439)

- On SQLite every test session shares one connection, and background work a request
  started outlived its test; a rollback from it could erase the next test's uncommitted
  insert — the intermittent `StaleDataError` in `test_learnings_api`. The harness now
  **waits** for that work before each test is torn down, and never cancels it: a first
  version cancelled, and a statement cancelled mid-flight replaced the shared in-memory
  database with an empty one (263 failures on CI). A lost schema now fails at the cause.

## [1.18.0] - 2026-09-26 - Money, tenancy and the nightly: what production and the audits found

**Release summary.** 147 changelog sections since 1.17.0 (2026-08-31): PRJ-01…PRJ-04, PRJ-07,
PRJ-08, PRJ-10 and PRJ-13 (PRJ-05, -06, -09, -11, -12, -15 and -16 are still queued). Almost none is a new surface: most are places where the product stated
something it had not checked, found by measuring production or by re-reading the code
against its own scenarios. The load-bearing ones:

- **LLM spend is bounded in dollars.** Nothing bound it before: the per-account OpenRouter
  key was minted and never presented to the provider, and the plan's token ceilings were
  reset to *unlimited* on every boot. Dollars are the gate now (ADR-0004), tokens the
  backstop, and money stopped being a float.
- **Tenancy holes closed.** A project viewer could write to the customer's database through
  SSH-exec (`psql` meta-commands), an unverified account could accept someone else's
  invitation, a chat session with no owner belonged to everybody, one webhook secret
  authorised every tenant, and the DNS-rebinding guard ran at save but never at connect.
- **The nightly index had been dying for a month.** `index_repo` completed 16 times in 94
  runs — the vectors lived on the dyno's ephemeral disk, a heartbeat ticked the wrong row,
  and one expression made graph construction O(E×(V+E)). pgvector, one heartbeat, and a
  document cache that took `generate_docs` from 9 375 s to 2 687 s.
- **The orchestrator's decisions are measured.** Routing accuracy 98.89% on production's
  model, gated in CI; result gates scored against their contract; an online report of
  what production did.
- **The integration suite runs on PostgreSQL**, and its first run found a production defect
  — the assistant's message failed to save after a swallowed error on the request session.
- **26 of the oldest UX scenarios re-verified**, 17 defects fixed, among them a background
  task that could spin for ever and a "Request sent" for a request that went nowhere.

Upgrade notes: migrations run in the release phase; embedding and graph-schema changes
reindex themselves at boot. `PLAN_GRANTS` must be set on a deployment with billing on and
no Stripe keys, or scheduled work stops (see `CLAUDE.md` → *Billing & entitlements*).

### Fixed — the production build no longer depends on Google Fonts (#434)

- `next/font/google` downloads its CSS during `next build`, and on 2026-09-26 a malformed
  response failed the production image build — the deploy of #431 was skipped and
  production stayed on the previous release until the next one. Inter and Space Grotesk
  are self-hosted from `@fontsource-variable/*` now; the build needs nothing outside the
  lockfile.
- #432 had committed `frontend/node_modules` as a symlink to a path on the author's
  machine, through a `.gitignore` pattern that ignored only directories. Untracked, the
  pattern fixed, and a test refuses a tracked symlink that leaves the repository.

### Fixed — what the second batch of scenario re-audits found (B-27, #432)

- **Background tasks (SCN-105):** FE-06's sweep skipped every SSE-tracked task — the
  dropped-connection case it was written for — and marked what it did catch `failed`, with
  a Retry that could re-run a successful index. A run that left the active list and has not
  been heard from for 30 s now reads **"Ended — outcome not received"**, with no Retry.
  Queued rows can be cancelled.
- **Every 403 said the same thing (SCN-015, SCN-069).** The client replaced the backend's
  reason ("Requires at least 'editor' role", "This invite is for a different email
  address") with one generic sentence. The reason is shown now; a CSRF refusal says to
  reload.
- **"Continue analysis" (SCN-055):** a second consecutive click sent the button's label as
  the question, and a multi-stage cutoff carried no continuation context while the prompt
  said "use the results below". Pipeline cutoffs now hand over their stage results.
- **Readiness (SCN-045):** a repository index in flight was offered as "Run" and answered
  409; readiness reports `repo_indexing` now. A failing pipeline-status call no longer turns
  a finished step into "timed out".
- **`/verify-email` (SCN-012)** restores the session, reports a refused send, and names
  accepted invitations only when there were some. Two smaller ones in SCN-069 and SCN-028.

### Fixed — a capped members list no longer reads as the whole team (B-26, #431)

- The members route reports a capped list only in `X-Total-Count` / `X-Result-Capped`, and
  the SPA — another origin — could not read either: CORS exposed neither. Both are exposed,
  and the list says "Members (N of TOTAL)" when the server capped it.

### Changed — the integration suite runs on PostgreSQL in CI (B-02, #429)

- `backend-integration-postgres` runs the 698 integration tests against
  `pgvector/pgvector:pg17` on every push and PR. Its first run passed.

### Fixed — reconciler tests no longer depend on what ran before them (#430)

- `_freshness_reconcile` builds the process vector store on first use, and its tests did
  not stub it, so a store that failed to build — swallowed by the reconciler's own
  `except` — made them fail in the full suite and pass alone.

### Fixed — what a re-audit of the oldest UX scenarios found (B-18, #427)

- **Onboarding (SCN-002):** re-submitting after "Edit connection" created a second
  connection each time, spending the plan's connection quota on rows nobody kept. It now
  updates the connection that failed.
- **Project access request (SCN-004):** answered `ok` whether or not the email went out.
  The email is the only record of the request, so a failed send is now a **503**.
- **New project (SCN-016):** kept the previous project's connections, sessions and role on
  screen under the new name; it now enters through the same path as picking a project.
- **Edit project (SCN-018):** every "connect a repository" trigger opened the owner-only
  form for any role, which then failed with 403 on Save. Non-owners are told to ask the
  owner instead.
- **Invites (SCN-021):** create and resend ignored `email_sent` and reported success on a
  send that failed. **Accept (SCN-014):** a failed list refresh after a successful accept no
  longer reads as a failed accept. **Delete account (SCN-010):** the Settings copy of the
  form says the deletion cannot be undone again.
- 14 scenarios re-verified (7 PASS, 7 PARTIAL, 0 FAIL); scenarios verified more than 30
  days ago 94 → 92. Open: a capped member list still reads as the whole team (B-26).

### Fixed — the integration suite runs on PostgreSQL, and found a production defect (B-02, #425)

- Per-test isolation empties the created tables instead of holding one uncommitted
  transaction, which deadlocked every second connection on PostgreSQL. 698/698 on
  PostgreSQL 17 + pgvector and on SQLite.
- **Production defect:** `resolve_account_key` swallowed a database error on the
  request's own session. PostgreSQL aborts the transaction after a failed statement, so the
  assistant's chat message then failed to save. The read now runs inside a SAVEPOINT.
- `llm_credit` was missing from `app/models/__init__.py`, invisible to `Base.metadata` and
  to alembic autogenerate; a test keeps the list complete.

### Fixed — relaying another process's event no longer mutes this one's (B-19, #426)

- `WorkflowTracker._external_rebroadcast` was a process-wide flag held across awaits, so a
  local event from another task in that window was skipped by trace persistence — a lost
  `pipeline_start` lost the whole trace. It is a `ContextVar` now, true only in the task
  doing the relaying.

### Added — the orchestrator's decisions are measured (PRJ-13 T08a–T08d)

- **Routing eval (T08a, #420).** `backend/app/eval/routing`: 30 curated cases (happy,
  adversarial, failure; EN/RU) with acceptable-route sets, scored through the production
  parser and capability guards. A deterministic replay of recorded router replies is a CI
  gate (a drop of more than 5 points fails); an opt-in live tier runs the model `k` times
  with a Wilson interval. Production runtime, `z-ai/glm-5.2`, 30×3: **98.89%**
  [93.97, 99.8]. A router fallback is never scored correct — the default is `explore`,
  which several cases accept, and counting it scored a broken router as a right one.
- **Result-gate eval (T08b, #422).** `backend/app/eval/gates`: 20 labelled results, labels
  from the gate's contract; the CI gate is asymmetric — **block precision must be 100%**,
  because a false block throws away a correct answer.
- **Online trace report (T08c/T08d, #423).** `python -m app.eval.online.trace_report`:
  outcome and failure taxonomy, latency vs the 216 s budget, LLM/DB time split over work
  spans only, route distribution, and replans/retries derived from persisted spans (Ш0b —
  no second store). Production, 30 days: 25 traces, 5 failed, p50 75 s, p95 321 s,
  6 over budget, DB 57% of work time, 0 replans.

### Fixed — the router has room to think (B-25, #421)

- The chat model the router runs on reasons first, and reasoning counts against the
  completion cap: 159–297 reasoning tokens of 237–378 per routing, and 1 reply in 90
  came back **empty** at 512 — silently the default route. Cap 512 → 1024.

### Fixed — scheduling and recovery in every deployment (T07, #415 #416)

- **One repository index per process on every path (S-04).** The slot lived in the ARQ
  wrapper only; the nightly sync and the retry route call the task directly. It is taken
  inside `run_repo_index_task` now (`app/core/repo_index_slots.py`).
- **A wave that keeps time (S-13).** Both cron loops computed the next boundary on the wall
  clock — and subtracting two same-zone datetimes in Python is wall-clock too. One
  `app.core.hourly_wave.run_hourly_wave` measures real time from the local top of the
  hour and dispatches a spring-forward skipped hour with the next.
- **Recovery without Redis (S-07).** In the no-Redis mode, `enqueue(name)` resolves the
  worker's job (`IN_PROCESS_JOBS`) instead of returning `None`; entrypoints declare their
  role so runs carry an owner off Heroku; the web lifespan runs the orphan sweep. With
  Redis configured and the pool down, nothing runs inline — a boundary an existing test
  pinned and this change first broke.

### Changed — test hygiene (B-21, #418)

- Vitest per-test timeout 15 s (load-induced 5 s timeouts); ratchet prose reworded so ruff
  stops parsing it as malformed `noqa` directives.


### Fixed — every project shape is served, and recovery works without Redis (T07c: S-08, S-09)

- **A repository with no database was never nightly indexed**, because eligibility required
  a connection; it is now, with `steps.reason = repo_only`. The index→sync chain starts a
  sync on every database connection instead of the first, and the live-table
  cross-reference reads every connection, each bounded by `LIVE_TABLES_TIMEOUT_SECONDS`
  (60 s) — a hanging tunnel used to outlast the reaper before the pipeline's heartbeat
  opened (S-09). Production has neither shape today; any other install does.

### Fixed — the "this data is wrong" investigation cannot spin for ever (T04b: F-W1…F-W3)

- **The modal waited 60 s, or stopped at the first failed read, then showed "investigating"
  for good** — while an investigation runs up to 12 LLM turns with queries between them, so
  minutes are normal. It now polls until the investigation ends or ten minutes pass, says
  after 90 s that it can take a few minutes, offers "Check again" when it gives up, and
  tolerates two failed reads before saying it cannot reach the server ("Try again") (F-W1).
- **Its fields had no accessible name**: labels are bound to their input and select, and the
  complaint buttons carry `aria-pressed` (F-W2).
- **The readiness gate never noticed a step that was already running finish.** Polling began
  only from a click; a step running at mount is now watched until it stops being busy (F-W3).
- The new strings were written without a brand pack — the repository has none (`docs/brand/`
  absent); `/brand-init` is queued as B-23.

### Fixed — GA4, before the first real connection meets it (T06b: F-G1…F-G5)

- **A slow Google was read as a dead key** (F-G1). google-auth's `TransportError` and
  `TimeoutError` subclass `GoogleAuthError`, and every `GoogleAuthError` counted as a
  refusal — so a network blip journalled a report `failed`, and Verify stamped a working
  key as refused. The words of a revoked key still win (A-02); after them a transport or
  timeout error, or a `RefreshError` google-auth marks `retryable`, is transient.
- **A `partial` period was published as a real measurement** (F-G2). The analytics agent
  now names it `INCOMPLETE` in the coverage header and in the caveats, and withholds the
  "all periods collected" sentence.
- **Verify recorded "cannot be checked yet" as a refusal** of an `appstore`/`googleplay` key,
  and an undecryptable row was a 500 (F-G3, F-G4). Both are a 409 that records nothing.
- **The journal prune could take the oldest owed period of a property west of UTC** and
  make it pending again, daily (F-G5). The protected window carries a two-day margin.

### Fixed — a resolved error that comes back is open again (F-E1)

- `ErrorLogService.upsert` counted a recurrence on the existing row and left its status
  alone, so an error marked `resolved` that happened again stayed `resolved` with
  `occurrences` climbing — the regression the catalog exists to show, hidden by the act of
  triaging it. A recurrence now reopens a `resolved` row; `acknowledged` ("known, still
  happening") is left as it is. Found while about to resolve the 23 production rows that
  PRJ-01…PRJ-04 had fixed, none of which had ever been triaged.

### Fixed — the rival-table comparison runs on every engine, and "it ran" means it measured (B-17)

- **On three of five engines it never produced a fact** (F-R1). `period_total` bound the
  period as ISO strings in `:name` style: asyncpg refuses a `str` for a date parameter,
  ClickHouse's `bind_query` leaves `:name` unbound, and SSH-exec refuses parameters. The
  bounds are now date literals rendered from a validated `datetime.date`
  (`_date_literal`: ANSI `DATE '…'`, ClickHouse `toDate('…')`, SQLite ISO text); a string
  that is not a date is refused before any SQL exists.
- **A comparison that looked at nothing erased last night's caveats** (F-R2).
  `measure_rivalries` returns `Rivalries` with `pairs_measured`, and the pipeline strips
  the previous `MEASURED (rivalry):` lines only when at least one pair was measured.

### Changed — the background model stops paying for reasoning it does not need (O-1)

- **`DEFAULT_LLM_MODEL_REASONING`** (`default` | `off`). `deepseek/deepseek-v4-flash-0731`
  was repriced on 2026-09-21 — the same ~1.72 M background tokens a night went from
  $0.10–0.18 to $0.61 — and 25–40% of its completion tokens were reasoning. Measured in the
  production runtime on a three-table batch: with reasoning off the call cost 30–40% less,
  all three tool calls came back, and 3 of 3 runs kept the facts that matter (cents,
  multi-currency). `off` applies only to calls that resolve to `DEFAULT_LLM_MODEL`; a pinned
  chat or indexing model is never touched. Production runs `off` (recorded in
  `DELIBERATE`); the undated `deepseek/deepseek-v4-flash` was not chosen — it is the older
  April model, not an alias.


### Fixed — the connection layer's residue on the path production uses (T05b: F-C1…F-C9, C-15)

- **Saving a connection sent every field, and three of them did damage.** `ssh_key_id`
  always travelled, so C-04's "verify only the key being attached" ran on every rename and
  answered a co-owner 404 (F-C1); `ssh_command_template` always travelled, so a stored
  template the C-02 validator now refuses made the connection unsaveable (F-C2); and
  `connection_string`, `mcp_server_args` and `mcp_env` — which the form never receives back —
  went out as `null`, which the API reads as *clear*: **any save wiped a DSN or an MCP
  environment** (F-C9). The form now sends only what changed since the edit began
  (`editPatch`); editing a host field without a DSN is what clears the DSN.
- **A wrong MySQL password was treated as a network fault.** Error 1045 arrives as the same
  `pymysql` class as a refused socket, so it was retried, and through a tunnel the shared
  tunnel was force-closed under every other pool and the failure blamed on the bastion
  (F-C3). `is_transient_connect_error` now separates refusals (1044/1045/1049/1130/1251/1698)
  from faults, in the retry decorator (`retry_if`) and in `open_through`.
- **The first question after a quiet half hour failed.** The idle sweep closed the tunnel
  under the SQL agent's cached pool; the cache now notices and reconnects before the
  question instead of after the failure (F-C4).
- **A wrong key passphrase was retried as a flapping bastion**, and SSH-exec mode read keys
  unguarded (F-C7). `load_client_key` serves both paths and names the cause at once.
- **`$DBPASS` as an argument is refused like `{db_password}`** (F-C2): `-p"$DBPASS"` reaches
  argv and the bastion's `ps`; `MYSQL_PWD="$DBPASS" mysql …` is the safe shape, and the form's
  help text now says a custom command gets the query on stdin, not as an argument.
- **An SSH host needs an SSH user**, on create and on the merged PATCH row (C-15).
  Production holds no row any of these checks would refuse (measured).

### Fixed — a batch table analysis lands on the table it describes (B-16)

- **One unparseable tool call moved every later description onto the wrong table.**
  `DbIndexValidator.analyze_table_batch` mapped `table_analysis` calls to tables by position
  and skipped an empty-arguments call without advancing, so in a batch where call #2 was
  empty, call #3's description, hints and relevance were stored on table #2, and so on; the
  last table fell back. Nothing failed — the index described the wrong tables, on every
  nightly `db_index` of the production connection. The tool now asks for `table_name` first
  and required (identity before prose, as `SYNC_ANALYSIS_TOOL` already did), results are
  keyed by name (`schema.table` always, a bare name when unique; unknown or ambiguous names
  dropped, duplicates keep the first), and position is used only when no call names
  anything — each call then consumes its own slot, empty or not. Found by the 2026-09-23
  audit (F-K1).

### Documentation — the 2026-09-23 audit: what shipped, what production shows, what the docs got wrong

- **52 statements that had stopped being true were corrected against the code**, among them the
  current release (`[1.17.0]`, not `[1.16.0]`), the test count (9 768 + 811), nine API routes
  that were never documented, a manual GA4 collect's task id, `max_orchestrator_iterations`
  (20, not 100), where migrations run (the release phase, not a `Procfile`), and four settings
  `.env.example` still offered after `config.py` deleted them.
- **One home for status.** `docs/evidence/loop-queue.md` is named as the single source in
  `docs/DOCMAP.md` and `CLAUDE.md`; T00-mem, T04 and T05 read `merged` — deployed, proof owed —
  instead of `in review`.
- **The backlog this produced** is in `docs/audits/2026-09-23-recent-work-audit.md` §6: one P1
  that mis-attributes table descriptions on every nightly index (B-16), the PRJ-08/PRJ-10/Track
  D1 residue (T05b, T06b, T04b), and a ×6 reprice of the background model (O-1). No application
  code changed.
- **A GA4 test failed CI one hour every day.** It asserted exactly one calendar day between
  UTC+14 and UTC−11 on the real clock, which is two days from 10:00 to 10:59 UTC; a merge in
  that hour failed CI and skipped the deploy. It now accepts one or two days and still refuses
  zero — the one-clock defect it exists to catch.

### Fixed — GA4 tells the truth about what it collected (A-01, A-02, A-03, A-05, A-06, A-09)

Six rows of the 2026-09-13 audit's analytics findings.

- **A-02 — a revoked key was retried for ever and said nothing.** The token refresh runs
  inside gRPC's metadata plugin, so a deleted or expired service-account key comes back
  as `InternalServerError`: HTTP 500, which the status mapping reads as a vendor hiccup.
  Three attempts per period, **~450 doomed refreshes per run, nightly** — and because it
  never became an auth error the report was never stopped and the `_connect` sentinel
  never written, so nothing on the rail ever said the key was gone. It is classified by
  its cause now (the exception, its `__cause__` chain, or gRPC's own wording), and
  `test_connection` performs one real `refresh()` first: a report request cannot tell a
  dead key from a slow vendor, and a refresh can.
- **A-01 — a period one property failed in was journalled `ok`.** `ok` is a *done*
  status, so that property's data was permanently missing outside the two-period tail —
  and the tail then overwrote the note that said so, while the agent read the caveat as
  "the vendor truncated this period", which is a different cause. The journal has
  `partial` now, deliberately **not** a done status: the rows that arrived are kept and
  the period stays pending, so the next run fetches the rest.
- **A-03 — the nightly sync indexed GA4 connections as databases.** `_active_connections`
  filtered on `is_active` alone, so the DB-index pipeline ran against an analytics row:
  the vendor secret was decrypted for nothing, `get_connector("ga4")` raised "Unsupported
  adapter", and the row was left `indexing_status=failed` every night while its
  collection was working.
- **A-05 — two collections of one connection could run at once.** `POST /collect` (ten a
  minute, its own task id since ANA-10) and the hourly wave each spent the property's
  full daily quota on the same periods, with interleaved sweep `DELETE`s between them.
  The route's docstring claimed the shared task id prevented this; it had stopped being
  shared. A per-connection lock now holds for the length of a run.
- **A-06 — "active users" was added up across days.** GA4 counts distinct users *within*
  each period, so thirty daily values summed is "visits by a user on separate days", not
  "users this month" — and the difference is every returning visitor. The tool's own
  description promised "metrics are summed", so the model had no reason to doubt it.
  Metrics now declare whether they may be added; a distinct-people metric asked for
  across periods is **left out** and the answer says why and how to ask for it (by date,
  or over one period).
- **A-09 — a period refetched as empty kept its old rows.** The sweep that removes rows a
  vendor has revised away lives inside `_upsert`, which an empty fetch never reaches, so
  stale values went on counting into totals published as real measurements.

- **A-07 — the journal prune fought the backfill windows.** It deleted by `fetched_at` —
  when the row was written — while a connection may ask for up to 3 650 days of history,
  so a period inside a live window lost its journal row after 400 days, re-entered
  `pending`, and was collected again: ~3 000 vendor calls at once, past the job's 1 800 s
  ceiling, every ~400 days, for ever. The age that decides is the **period's** now (a tail
  refetch rewrites `fetched_at`; the period does not get younger), and the prune is handed
  the widest window any connection is actually configured for, which it never cuts into.

- **A-11 — a project-wide quota was recorded per property.**
  `tokens_per_project_per_hour` is spent across every property in the Google Cloud
  project and GA4 reports it on each property's response; remembering it under the
  property that observed it left the others spending calls that could only be refused.
- **A-12 — a new source was invisible to the agent for up to a minute.** "Does this
  project have an analytics source" was cached for 60 s and nothing cleared it: adding a
  connection and asking a question inside that minute got an agent with no analytics
  tool, deleting one got a tool with nothing behind it. The cache is process-wide now
  and the three routes that change what a project has clear it. Stated rather than
  implied: `web` and `worker` keep their own, so the TTL is still what bounds the other.

- **A-04 — a day ended on the wrong clock.** GA4 evaluates a `date` in the **property's**
  timezone; the collector's window ended "yesterday" on the scheduler's
  (`Europe/Berlin`). A property in Los Angeles was therefore read at 18:00 its own time,
  with six hours of the day still to happen, and journalled `ok` — a *done* status, so
  those partial numbers were never collected again and the agent published them as a
  measurement of a finished day. Self-healing depended entirely on the refetch tail, and
  `analytics_refetch_tail_periods=0` made it permanent. `property_timezone` is a
  connection knob now, checked where it is written; without one nothing is guessed — the
  newest period of the run is journalled `partial`, keeping the rows and keeping the
  period owed, with a caveat naming the missing knob rather than blaming the vendor. The
  **refetch tail** is unsettled for its own reason — those periods are re-fetched every
  run *because* the vendor revises them — and now says so in the note the agent repeats,
  while keeping a done status: the tail refetches them whatever the status says, and
  marking them owed would leave every healthy connection reading `partial` for ever. That
  note is **marked**, not merely written: `error` on a done row already meant "the vendor
  handed over part of this period", which the agent publishes as a LOWER BOUND, and a
  number that is merely not final is a different claim. `PROVISIONAL_NOTE_PREFIX` lives
  once in `app/analytics/journal.py` — the writer and the reader must agree byte for byte
  — and the answer now carries *"STILL SETTLING … the number may change"* beside, not
  instead of, the coverage sentence: every one of those periods is collected and counted.
- **A-08 (GA4 half) — the form promised knobs it did not have.** `GA4Config`'s docstring
  said the UI "nudges users to name the events they care about" while the form had no
  such field, so every connection collected every event on the property; `currency_code`
  was equally unreachable; and the property field edited the first id while carrying the
  rest invisibly, so a connection collecting three properties looked like one collecting
  a single property. All four are on the form now — every property id, events, currency,
  and the timezone above — and the API checks them where they are written: the window is
  **clamped** (a number has a nearest legal value) while a timezone that names no place
  and a currency that is not a three-letter code are **refused**, because neither has
  anything to be corrected to and both otherwise fail nightly in the collector, three
  layers from the field they were typed into.

### Added — a key can be asked whether it still works, and a collection is a run

- **`POST /api/vendor-credentials/{id}/verify`.** A credential is pasted once and used by
  a nightly job, so a revocation surfaces as a report that stopped arriving — days later,
  in a log nobody reads. The probe is one real token refresh, the only thing that tells a
  dead key from a vendor hiccup, and it asks about the **key** rather than a property, so
  it answers before the credential is attached to anything. Three outcomes, deliberately
  distinct: accepted (200, stored with its date), refused (200 `verified: false`, stored
  **with** the refusal — the request worked and the answer is bad news), unreachable (503,
  and **nothing** recorded, because an unreachable vendor is no evidence about a key).
  `last_verified_at` / `last_verify_error` carry the verdict, the second being null
  exactly when the attempt at the first succeeded — so "checked and refused" can never
  read as "never checked". The GA4 connection form shows it beside the credential picker,
  where a key nobody has asked about says so rather than looking approved.
- **An analytics collection mints an `IndexingRun`.** A nightly call to a third-party API
  on the project's behalf appeared nowhere a person could look: no heartbeat (so nothing
  could tell a live collection from a dead one), no row in `/sync-history`, nothing in the
  active-tasks widget. It is a run of kind `analytics_collect` now — three steps, a
  heartbeat the reaper reads, its trigger recorded (`schedule` for the wave, `manual` for
  the button) — and `/sync-history` answers for both kinds. Bookkeeping, never the work: a
  run row that cannot be written is logged and the collection proceeds. A `partial`
  outcome **completes** the run; only errors with nothing written fail it.

Seventy-odd tests, each fix verified by planting its defect back. **Not verifiable on
production:** this deployment has no GA4 connection — the acceptance for these rows is
the fixture-level end-to-end test, which now also asserts the per-day reading.

### Fixed — the connection layer stops failing for reasons the user cannot see (C-03…C-11, C-14)

Eight rows of the 2026-09-13 audit's connection findings, each one a failure that named
the wrong thing.

- **C-03 — a tunnel closed under a live pool.** `touch()` ran only in
  `get_or_create`, which a caller reaches once; a pool then queries through it for hours.
  So a `db_index` (budget 1800 s) looked idle to the 30-minute sweep, the SSH connection
  was closed mid-run, and every remaining table came back `sample_failed`. Idleness is
  measured where the work happens now — the connectors mark each query and each
  introspection — and a structural test fails if one of them stops.
- **C-04 — the SSH key was resolved as the requester.** Every project member except the
  person who uploaded it got a tunnel with **no `client_keys`**, reported as a problem
  with the bastion. And `PATCH` verified the *merged* key id, so renaming a connection
  whose key somebody else uploaded answered 404 about a key the caller never mentioned.
  The rule, decided once: reaching a connection is authorised by project membership and
  the key is material it already references; **attaching** one still requires it be yours.
- **C-05 — `POST /{id}/test` could hold a request for about fourteen minutes.** Tunnel 2 ×
  manager 3 × service 3, at a 45 s handshake. And the service retried
  `(TimeoutError, ConnectionError, OSError)` — PyMySQL raises `OperationalError`, which is
  none of them, so the engine most often reached through a bastion was the one never
  retried. One policy at one layer (through a tunnel the retry belongs to the tunnel), the
  drivers' own transport errors in `transient_errors.py`, and a
  `CONNECTION_TEST_TIMEOUT_SECONDS` (90 s) the answer does not depend on getting that
  arithmetic right.
- **C-06 — the form and the server read a DSN differently.** `urlparse` leaves the
  userinfo percent-encoded and the form decodes it, so a password containing `@`, `/` or
  `:` worked in the browser's preview and failed at the server. A user-less DSN became a
  login as `root` (MySQL) or `default` (ClickHouse) — a successful login as somebody else
  where a refusal was the honest answer. One reading, in `connectors/dsn.py`.
- **C-07 — one ClickHouse timeout poisoned everything after it.** `introspect_schema` and
  `test_connection` read `self._client` directly; a timeout resets it to `None`, so the
  schema came back **empty** (stored as `completed, tables: 0` — a claim about the
  customer's database) and the health probe reported the connection down for ever,
  because the loop meant to notice recovery could not make a session either.
- **C-08 — every column statistic was thrown away in SSH-exec mode.** `TableInfo.schema`
  defaults to PostgreSQL's `public`; MySQL and ClickHouse have no such schema, so each
  `distinct_values` and `approx_stats` asked about `` `public`.`t` ``, failed, and was
  swallowed to `[]`. The database is the schema for those engines now.
- **C-09 — an SSH-exec timeout carried no `error_type`**, so the classifier answered
  `UNKNOWN` and the agent spent an LLM repair on a query that was not wrong, only too big.
- **C-10 — a refused forward was reported as a failure of `127.0.0.1`.** `is_alive` proves
  the SSH transport; the forward is a separate channel the bastion can refuse on its own,
  so the retry re-entered the same "alive" tunnel. It is rebuilt once now, and a second
  failure says `via SSH tunnel <bastion> -> <db_host>:<port>`. Only the drivers' transport
  errors trigger that — a rejected password is not a broken forward.
- **C-11 — one collection aborted a whole MongoDB schema.** A view the caller may list and
  not read cost every other collection. The failure costs that collection now, and
  `SchemaInfo.unreadable` names it: a silently shorter schema reads as a database that
  does not have those collections.
- **C-14 — an unreadable key was retried as a flapping bastion.**
  `asyncssh.KeyImportError` is a `ValueError`, not an `asyncssh.Error`, so a wrong
  passphrase went round the reconnect loop three times and the real cause appeared
  nowhere. `SSHKeyUnusableError` now, immediately, saying it is the key and not the host.

**C-13 — a PATCH accepted what a POST refuses.** `ConnectionUpdate.db_type` was a free
`str`, so an engine the create route rejects could be written by updating an existing
row; and the caps disagreed (name 200 vs 255, `ssh_user` 100 vs 255, `ssh_key_id` 64 vs
255, the command template 2000 vs 2048) — a connection that can be created and then fails
to save again unchanged. The models are compared field by field now, and the comparison
found six more the audit had not named: the connection string, the password and four MCP
fields.

**C-15 — the form and the server disagreed in three more places.** An empty port saved
**5432 whatever the engine was**, so clearing it on a MySQL connection invented a failure;
it saves that engine's own default now. A connection string plus an SSH host was accepted
silently and the tunnel then never dialled — the form says so where it can still be
undone. And SSH-exec `execute_query` accepted `params` and dropped them, so the
placeholders reached the CLI and failed there as a syntax error the agent tried to repair;
it refuses with a sentence naming why, because binding would mean building the string that
parameters exist to avoid.

**C-16 — four pieces of code nothing called.** The connector cache asked
`getattr(existing, "_closed", False)` and no connector has ever set that attribute; a
byte-identical `_quote_identifier` sat beside the inherited one; `_sample_query` and
`_build_distinct_query` were kept "as public, tested utilities" after the pipeline stopped
calling them, with their own docstring deferring the cleanup — and the reason they were
replaced (a SQL string handed to MongoDB's `execute_query`, silently empty) is a reason
not to leave them reachable; `parse_psql_csv` and `parse_psql_tuples` had no callers.

Twenty-eight new tests, each fix verified by planting its defect back.

### Security — the shell a connection runs is the owner's, and the form stops writing one (C-02, C-12)

Two halves of the same surface, from the 2026-09-13 audit's connection rows.

**C-12 — a viewer could read the command line.** `ssh_command_template` and
`ssh_pre_commands` are free-form shell run on the bastion, and both reached every project
**viewer** through `GET /connections` and `GET /connections/{id}`. A role that cannot
change a connection could read the command that reaches the database behind it. Non-owners
now see a marker where a template exists and `null` where none does — *that* there is a
custom command is a fact the exec-mode UI needs; *what it says* is not.

**C-02 — the form shipped the two shapes the backend had already removed.** Its own
`EXEC_TEMPLATE_PRESETS` put `{db_password}` on the remote argv, where `ps` on the bastion
reads it for as long as the query runs (F-SSH-02 took it off), and piped the SQL to the
client's stdin, where `psql` reads `\!` as "run this shell command" (SQL-01 closed that
for the built-ins). Enabling exec mode auto-filled one, so every exec connection became a
**custom** template — the one kind the server cannot decorate for read-only mode.

The presets are deleted. `GET /connections/exec-templates` serves the server's own
commands read-only (they are constants in the source, not secrets), the form shows the one
for the chosen engine and fills nothing, and a custom command is refused at save if it
carries `{db_password}` — with the error naming the process list. A template **already
stored** with it keeps working and keeps warning on every run: refusing the next one
breaks nobody's live connection, which is the asymmetry the decision rests on.

Seven integration tests and two client tests; each fix verified by planting its defect.

### Fixed — reading an investigation back needs the project (Track D1 follow-up)

Found by running one against production the hour Track D1 shipped. `POST /investigate`
answered 200 and every poll after it was a **422**: the read route takes `project_id` as
a required query parameter — it re-scopes the id to a project the caller belongs to, and
answers 404 rather than confirming another tenant's investigation exists — and the client
sent the id alone. The dialog would have opened, started a real investigation, and then
sat on its progress view until it gave up.

This is what mounting dead code is for. The component, its three endpoints and their
tests all passed in isolation for months, because nothing had ever called the read route
from the client that was written against it.

`getInvestigation(id, projectId)` now carries it, and two tests hold the contract: one at
the client (the URL must name the project) and one on the dialog (the poll must pass the
project it is running in). Planting the id-only URL back fails the first.

### Added — "this data is wrong" opens the investigation (Track D1)

`WrongDataModal`, `InvestigationProgress`, `ResultDiffView` and three endpoints
(`/data-validation/investigate`, its read, its `confirm-fix`) have been finished and
unreachable: nothing in the repository imported them. That is Track D1 in
`docs/evidence/plan-2026-09-14.md`, and it was queued behind one product question —
*is investigation the answer to "wrong data", or is the canned chat message?* The
operator answered **investigation** on 2026-09-18.

A thumbs-down on a SQL answer now opens the dialog instead of sending
*"I flagged the previous query result as incorrect…"* as the reader's own next message.
The canned sentence asked the agent to guess what was wrong; the dialog asks the person
who knows — which of six things is wrong, in which column, and what they expected — and
the investigation answers with the cause it found and the corrected result **beside** the
original one, to accept or reject.

Unchanged, and deliberately so: the rating, the rollback of the learnings that answer
exposed, and the parallel `validate-data` verdict all still happen **on the click**, so
closing the dialog without investigating still records everything the old path recorded.
A thumbs-down on a text answer opens nothing — there is no query to investigate.

The component's first tests ship with it (it could not be reached to break before), and
the old test that asserted the canned message now asserts its absence: planting the
sentence back fails two tests. SCN-052 describes the flow it actually has.

### Fixed — the web process stops carrying a corpus nobody reads (T00-mem)

Measured per object on the production corpus (32 571 documents, a Standard-1X dyno):

| In the BM25 snapshot | Size |
|---|---|
| **tokenized corpus** | **58.9 MB** |
| BM25 structures (`BM25Okapi`) | 55.6 MB |
| document metadata | 14.3 MB |
| document texts | 9.2 MB |
| document ids | 7.6 MB |

The tokens are what the **file** holds — `BM25Okapi` is rebuilt from them on load, which
is what makes the snapshot inspectable with `zcat` rather than a pickle — and after the
rebuild nothing reads them. They are now a local variable at build and load time: written
to disk, handed to `BM25Okapi`, and freed. The on-disk format does not change, and a
reload scores identically (asserted, not assumed).

**And freeing it was not enough.** RSS did not fall by 59 MB, because glibc keeps the
arena after Python frees the object — and the dyno quota counts RSS, not liveness.
Measured after the change on the production corpus: **376 MB** after the boot rebuild,
**353 MB** after one `malloc_trim(0)`. The boot rebuild now asks for its arenas back
(`app/ops/memory.release_freed_memory`), at that seam only: trimming walks the arenas,
and doing it per request would trade memory for latency on the path with neither to
spare. On macOS and musl the library or the symbol is absent and the answer is `False`, which
is not a failure — those allocators decide for themselves. The two ways a platform can
say that are caught **by name** (`OSError`, `AttributeError`); a broad handler there
would have hidden a real defect behind the same quiet `False`, which is what
`test_silent_failure_ratchets` refuses.

`google.analytics.data_v1beta` (**22 MB**) moves into the method that builds a report
request. It was imported at boot through `PIPELINE_REGISTRY` on a deployment with no
analytics connection at all.

**Not done, and why:** `chromadb` (22 MB) stays at module scope in `vector_store.py` —
tests patch it as a module attribute and production resolves to pgvector anyway, so the
change is larger than its share. The connector registry imports every engine's driver at
boot (ClickHouse, Mongo, asyncssh) for the same structural reason. Both are follow-ups on
`T00-mem`; the numbers above are why they come after the 58.9 MB.

### Changed — the web dyno is Standard-2X, because one chat answer does not fit in 512 MB

Found by V1's end-to-end check, which is the first time this loop asked production a real
question rather than reading its tables. The first question over REST was cut by the
platform at 30 s (`H12` — that path is for quick answers; the UI streams), and the SSE
retry died at 55 s with `H15 Idle connection` having emitted **no bytes at all**: the
handler had accepted the request and could not get far enough to start the stream.

The cause was neither transport. Measured on a Standard-1X one-off dyno, staged:

| Stage | RSS |
|---|---|
| imports (`app.main`) | **294 MB** |
| + BM25 rebuild at boot (32 531 docs) | **387 MB** |
| + one chat answer | **525 MB** |

The quota is 512 MB, so the first answer on a fresh web dyno crosses it; the live process
was measured at **712–737 MB (R14)**, swapping, with its log lines 0.42 s apart. Nothing
was wrong with the request — the process could not run it.

`web` is now **Standard-2X** (operator's decision, 2026-09-17) and
`log-runtime-metrics` is enabled so the next time this happens the numbers are in the log
rather than in an incident. The same answer then completed end to end: 144 s over SSE,
112 events, one trace row, `route=query`, 132 s against the 216 s hard limit.

**Not closed by the scale-up:** the memory itself. Queued as `T00-mem` — the BM25 corpus
is held in the web process, the ONNX embedder is loaded per process, and the imports are
294 MB before anything runs.


### Fixed — V1 verification: two things found broken, both fixed

The first verification pass of the loop (T01–T03b) checked the product rather than the
diffs, and found two defects neither PR had touched:

- **Every multi-stage question over MCP failed before its first stage.** A request with
  no chat session inserted `pipeline_runs.session_id = ""`; the foreign key to
  `chat_sessions` refused it and `_run_complex_pipeline` raised
  `AgentFatalError("Pipeline initialisation failed")` — production log `c8d6726d`,
  2026-09-17 11:52. `pipeline_runs` is a resume buffer for a chat session, so a
  session-less run now has an id and no record (stage-result updates match no row), and
  its checkpoints are removed, because a pause no request can continue is a dead end.
- **SCN-123 — a card was raised.** The Manage Access card carried the shadow token on
  itself and is mounted flat inside the settings panel. The shadow moved to the dialog
  that also hosts it, and `pack-bans` now lists every file allowed the token with the
  floating surface it draws.

Re-audited against code and tests: SCN-107, 122, 124 and 125 PASS; SCN-123 PARTIAL →
fixed. The five were last verified 2026-08-16 and would have aged past 30 days.

### Fixed — a span's type says what the time was spent on (PRJ-04 remainder)

One production trace (2026-09-16: 337 s, "12 DB queries", "11 LLM calls") read wrong in
three ways, each fixed here:

- **Every query counted twice.** `sql:tool:execute_query` — the tool-call envelope — was
  typed `db_query`, and so was the `execute_query` span inside it. The envelope took
  **60 s** around a **22 s** query, because it also held an LLM repair and the learning
  extraction. Envelopes (`sql:tool:execute_query`, `sql:tool:get_schema_info`) are now
  `tool_call`; the query and `sql:get_schema` are the only `db_query` spans.
- **The query repair was not an LLM call.** `query_repair` — 20 s in that trace — was
  typed `validation`, so `total_llm_calls` missed it. It is `llm_call`.
- **The learning extraction and provider retries were invisible.** Extraction runs after
  nearly every answer and had no span; `orchestrator:llm_retry` was dropped as noise and
  `sql:llm_retry` fell to a prefix rule. Extraction now has its own
  `sql:learning_analysis` span (`llm_call`, or `tool_call` under the heuristic analyzer),
  and each failed attempt is an `llm_call` span carrying `error_type` and
  `backoff_seconds`.

No new span type and no UI change: the Logs screen renders by type, and the vocabulary is
unchanged. SCN-106 now states what each type means. 5 planted defects, 5 failures.

### Fixed — the request deadline reaches the pipeline, and nothing swallows it (PRJ-03 remainder)

T02 made the flat tool loop's deadline an interrupt. Three gaps named in the audit stayed:

- **O-05 — pipeline batches ran past the limit.** `StageExecutor` checked the deadline
  only *between* batches, so one SQL stage whose agent retries, or three parallel
  stages, could outlast the limit by their whole duration. Each batch now runs under
  the same `bounded()` interrupt the tool loop uses, from the same request clock (moved
  to `app/agents/request_clock.py` so the executor can import it); on expiry every
  running stage is cancelled and the executor returns the honest partial result the
  between-batch check already returned, not replan-eligible.
- **O-08 — cancellation was swallowed.** Chart selection caught
  `(Exception, asyncio.CancelledError)` and `localize` caught
  `(TimeoutError, asyncio.CancelledError)`, so a run cancelled by its deadline — or by
  REST's `wait_for` — kept going and returned. Both now catch only what they mean;
  `wait_for`'s own timeout still falls back to a table or to English.
- **O-07 — live requests lost their state.** The per-workflow cache sweep evicted
  anything first seen 300 s ago, below the 360 s REST/SSE ceiling and the 900 s
  WebSocket relay, so a slow request's SQL results vanished when another request
  arrived and `process_data` answered "no query results available". The horizon is now
  `request_lifetime.longest_request_seconds()` — the longest ceiling plus 60 s — shared
  with the trace buffer's eviction (PRJ-04) instead of two typed numbers.

A structural test fails if any handler in `app/agents` names `CancelledError` without
re-raising. Every fix was verified by planting its defect back (4 plants, 4 failures).

**Decided, not changed:** an SSE or WebSocket client that disconnects does **not**
cancel its run. The product continues a question after the user navigates away and the
chat polls for it (`CLAUDE.md`, *Frontend architecture*); cancelling would lose answers
people come back for. The run is bounded by its own deadline instead. The audit's
"three dead retry wrappers" were looked for and not found — `llm_call_with_retry`,
`LLMRouter._call_with_retry`, `RetryStrategy` and `core.retry` all have live callers.


### Fixed — one trace row per request, and the row says what happened (PRJ-04)

Measured on production 2026-09-17, before the change:

- **242 `request_traces` rows for 177 workflows.** Two writers produce a trace — the
  buffer flush at `pipeline_end` (duration, spans) and the chat route's
  `finalize_trace` (session, tokens, cost). The second looked the first up with
  `SELECT … LIMIT 1` and inserted when the flush, a fire-and-forget task, had not
  committed yet.
- **10 of 12 failed traces in 30 days read `route='unknown'`**, and `failure_kind`
  was NULL on 59 of 60 failed unknown-route rows. Routing reached the trace only
  through a returned response, and a crash or a timeout has none.
- **26 `Stale: pipeline_end never received` rows**, one of them on a run the chat
  path reported completed. A buffer was evicted at 300 s — below the 360 s REST/SSE
  ceiling and the 900 s WebSocket relay a live request runs under.
- **REST timeouts were not recorded at all.** They finalized under the synthetic id
  `unknown-{session}` — 44 characters for a `String(36)` column — so Postgres refused
  the row. Production held zero of them.

Now:

- `workflow_id` is **unique**. Migration `d6e7f8a9b0c1` merges the existing duplicates
  rather than dropping them — the row with the measured spans is kept and takes
  session, tokens, cost and routing from its twin; a run either row says completed is
  completed, and loses its `Stale:` note. `finalize_trace` waits (bounded, 10 s) for
  its own workflow's flush, and a writer that still loses the race turns its
  `IntegrityError` into an update.
- The orchestrator puts the router's verdict **on the run's own event stream**, under
  the same condition that fills `pop_routing` (ORCH-07: first verdict wins), and the
  flush reads it from the buffer — the one record every exit path reaches.
- `failure_kind` is classified from the terminal detail by
  `failure_kind.kind_for_terminal_detail`: timeouts, `WallClockExceeded` and
  overloaded providers are `transient`, auth, billing and spent budgets
  `configuration`, anything else `fatal`. The REST and SSE crash paths use the same
  function instead of always writing `fatal`.
- `ConversationalAgent.run` writes `_workflow_id` into the caller's `extra` before
  anything can fail, so REST timeouts, SSE errors and — newly — **WebSocket crashes**
  finalize the run's real row. A run that never began a workflow gets a fresh UUID,
  never a synthetic string.
- An evicted buffer is `provisional`, not `failed`, and eviction waits for the longest
  transport ceiling plus 60 s. `checkpoint` is its own status instead of `failed`.
- Every terminal logs one `request_summary wf=… status=… route=… failure_kind=…
  duration_ms=…` line.

20 new tests run the real service against SQLite; each fix was verified by planting
its defect back (8 plants, 8 failures).

**Verified on production (v434):** 242 rows → **177 rows for 177 workflows**, and
`ix_request_traces_workflow_id` is `UNIQUE`. Failed `route='unknown'` traces in the last
30 days went 10 → 3 as merged twins contributed their routing. One completed row still
said `Stale:` — a single row the merge never saw — and migration `4030521071d4` clears
it; a failed row keeps the note as evidence.

**Not in this change:** splitting the `db_query` span from the LLM repair and
learning-analyzer spans, and router attempt/backoff events. Both change the span
taxonomy the Logs screen renders and are queued as their own task.

### Fixed — one request deadline, and it interrupts rather than advises (PRJ-03)

Measured on production over 30 days: **6 of 23 traces** ran past 1.2x the 180 s
`agent_wall_clock_timeout_seconds`, and failed requests ran a **median of 283 s**. Two
structural causes:

- the tool loop checked its wall clock only **between** iterations, so one iteration — a
  single orchestrator LLM call, or one dispatch that runs the whole SQL agent — could
  outlast the limit by its entire duration with nothing able to stop it;
- the clock started at the loop's first line, and the pipeline path computed a fresh
  deadline when its stages began, so routing, context loading and capability probes were
  **outside** the limit on both paths.

Now one start is stamped at the top of `OrchestratorAgent.run`, on `context.extra` so every
sub-agent copy shares it, and both paths measure from it. Every LLM call and every dispatch
in the tool loop is awaited through `bounded()`, which cancels at `limit x 1.2` — the loop's
existing hard cutoff, kept rather than reinvented — and raises `WallClockExceeded` for the
loop to turn into its timeout answer. It is a `BaseException`, like `CancelledError`, because
the loop turns dispatch failures into retry directives inside `except Exception`, and a
deadline caught there reads as "the tool failed, try again".

Writing the tests found three more places the time leaked:

- **after** the loop, the final synthesis and both partial-answer validations were
  unbounded. The synthesis falls back to partial text; the cataloguing validation is
  skipped; the validation that decides the response type fails closed — an answer already
  judged suspicious and then not verified is not sealed as ordinary;
- the fallback answer's **translation** had its own 12 s timeout, on exactly the path where
  the model is already slow: a hanging LLM with a 1 s budget measured **13 s** until
  `localize` took a cap. It gets what is left of the request, or an explicit 3 s grace so a
  reader who asked in Russian still gets a Russian answer;
- **ten test mocks in four files swallowed every exception.** `__aexit__ = AsyncMock()`
  returns a truthy `MagicMock`, and a truthy `__aexit__` suppresses whatever was raised
  inside the block. The deadline surfaced it as `UnboundLocalError: llm_resp` in a test
  written for the timeout path. All ten return `False` now, and a guard fails the next one.

An AST guard fails if any LLM call, dispatch or partial-answer validation in the tool loop
is awaited without the deadline. Verified by unbounding the loop's LLM call: both the guard
and the hanging-LLM test fail.

**Not in this change, and deliberately:** SSE/WS disconnect cancelling the agent task, and
the REST `wait_for` timeout cancelling it. Those are how a *client* stops a request; this is
how the request stops itself, and the production figures above are the second kind.

### Decided — the background model stays on flash, by production A/B (B-14)

A probe over fourteen tables had ranked `deepseek/deepseek-v3.2` first and B-14 recommended
it. Switched on production and run through the real pipeline on all 368 tables, it
**returned no tool call on 88 analyses and lost 4 of 5 tables in 17 batches**. Reverted
to `deepseek/deepseek-v4-flash-0731` and ran the same sync: **0 and 0**, one truncation.

The probe was the wrong instrument: it built its context from stored `db_index` notes
rather than from the pipeline, and never exercised `analyze_table_batch`, so it measured
a workload production does not run. And after B-06's cap fix the verdicts are dominated
by `resolve_sync_status` — 2 of 368 contradict structure — so the model's remaining job is
the prose, and a model that declines the tool writes none.

`scripts/config_drift.py` records both the kept model and `MAX_AGENT_CALLS_PER_HOUR=600`,
which was found deployed and unrecorded (set by the operator's account on 2026-09-14,
release v412; no reason is written anywhere, so none is invented). `make config-drift` is
green again.

### Fixed — a partial run erased a true warning

Read back from production on 2026-09-16, and it is the flip side of *rebuild, never
append*. The index that ran overnight finished `completed_partial`: the sampling budget
was spent before it reached `purchases.currency`. The units caveat therefore had nothing
to rebuild from — and an unconditional strip removed the correct one the previous run had
established. The stored row went from carrying a true warning about **fourteen
currencies** to carrying none, because the sampler ran out of time.

**A caveat is replaced when there is a measurement to replace it with, and kept when there
is not.** Forgetting something true on the strength of not having looked is the defect,
not the fix.

The two caveats are produced by different steps and a run can produce one without the
other, so they are now distinguishable — `MEASURED (units):` and `MEASURED (rivalry):` —
and each step strips only its own kind. The rivalry strip is further conditioned on the
comparison having actually run: a step that was disabled, failed or timed out has
established nothing, and deleting last night's finding on its behalf is the same mistake
at the other end.

The ordering guard was rewritten to read the parse tree rather than source lines. Its
first version matched a one-line call and stopped seeing it the moment the call took a
second argument and wrapped — a guard that silently narrows is the thing this file keeps
being about.

### Fixed — a step already running is not a step to start

Reported from production on 2026-09-15 at 21:33 UTC. The readiness rail showed
*"Database indexed — Run"* and *"Code ↔ DB synced — Run"*, while the database said:

```
code_db_sync_summary.sync_status  = completed   (synced_at 20:52)
db_index_summary.indexing_status  = running     (heartbeat 21:35, current)
```

Two defects on one screen, and neither is about the data being wrong.

**A completed sync had no state of its own.** `is_synced` was consulted only inside
`if indexed:`, so a sync that had finished forty minutes earlier read as not done because
a *different* step happened to be running. One step's progress is not another step's
state.

**A running index was reported simply as not indexed.** Correct — nothing is indexed yet
— and useless: a caller given only that cannot tell *never indexed* from *indexing now*,
so the rail renders the only thing it can, a button. Pressing it starts a second run that
`uq_indexing_runs_active_one` refuses, and the click appears to do nothing at all.

Each step is now asked about on its own and answers three questions: done, running,
neither. `db_indexing` and `code_db_syncing` travel in the readiness payload, a running
step is omitted from `missing_steps`, and the rail shows **"Running…"** where the button
was. A third, smaller thing went with them: `active_connection_id` held whichever
connection the loop stopped on, which when none was indexed was the *last* one.

The tests are written as position and nesting rather than presence, because presence was
never the problem — `is_synced` was always called, and a test asserting the call would
have passed against this. Both verified against the original code.

`docs/ux/scenarios.md` SCN-045 carries the new state.


### Fixed — the trap table stores money in a varchar, and the rule excluded it

`payment_histories.price` is a **`varchar(20)`**. The rival comparison required a numeric
type, so the one table it was built to warn about was the one table it could not see.

That was found the same day and only because the previous change made refusals readable:

```
rival tables: payment_histories not compared — no money-shaped numeric column
rival tables: ai_analyses not compared — `cost_usd` has no currency column beside it
```

Both lines are true and both were wrong about what to do next.

**Money as text is admitted, and marked.** `SUM()` over a varchar is a coercion: the
engine casts each value and a row that does not parse contributes **zero, silently** —
the wrong number this product exists to prevent. So the caveat now says the column is
text, and tells the reader to treat the **ratio** as the finding and the totals as
indicative. Binary floating point stays refused: a coercion is knowable, an accumulated
rounding error is not.

**A column may name its own unit.** `cost_usd` is single-currency by construction and
needs no currency column to say so. The accepted suffixes are a short explicit list —
a rule taking any three letters would read `total_max` as a currency, which is how a
narrow exception becomes the general case.

### Fixed — two correct fixes that cancelled each other

Read back from production after both shipped: **no stored row carried the measured
currency caveat**, while `apply_measured_corrections` and `strip_measured_lines` were both
live and both doing exactly what they were written to do.

The store site corrected the analysis and then stripped it. The strip exists to remove a
*previous* run's caveats from a reused clone, and it removes every line beginning with the
prefix — including the one the correction had just added, three lines earlier.

Neither function is wrong. A test on either passes. **The defect is only visible as a
sequence**, so that is what the guard now checks: within the loop that builds the stored
row the strip appears *before* the correction, exactly once, and the join that follows
does not strip again. Verified by replanting the production order, which fails it.

The stale strip still does its job — a reused analysis arrives carrying last night's
measured lines and loses them before this run's are computed — and
`apply_measured_corrections` strips before it prepends, so the two are idempotent rather
than merely ordered.

### Fixed — an absurd ratio is not a rivalry, and a refusal now says why

The currency rule worked: the second production run of the rival comparison no longer
touched `users`, `user_crm_profiles`, `payment_tokens` or `balance_transactions`. What it
reported instead was worse in a different way:

```
rival tables: purchases vs partner_phone_number_sms    differ 485,521,961.11x over 2026-08
rival tables: purchases vs kyc_verification_requests   differ    162,722.35x over 2026-08
rival tables: zzz_rep_general_cohort_performance vs …  differ         96.43x over 2026-08
```

**Eight orders of magnitude is not a divergence between two accounts of the same thing.
It is proof they are accounts of different things**, and nobody has ever confused them.
The warning earns its place in a middle band: close enough that the two tables could be
mistaken for each other, far enough apart that the mistake is expensive.
`purchases` vs `payment_histories`, the pair this step was built for, sits at **4.3x**;
everything that run produced above 70x was a pair no reader would conflate. `diverges` is
bounded at both ends now — under the floor they agree, over the ceiling they are not
rivals, and an operator who reads one absurd caveat stops reading the next.

**And `payment_histories` was still absent, with nothing saying why.** Every rule in the
selection removed a table silently, so a table that was dropped and a table that was never
there looked identical from outside. Each refusal now names itself and the rule that made
it — at DEBUG, because 214 tables produce 214 lines on a nightly and an operator hunting
one of them can raise the level. The hypothesis is the row ceiling (6.9M rows, and
`created_at` may lead no index), and the next run will say so rather than leave it
guessed.

### Fixed — the third builder, and a caveat that would have stacked nightly

Found by reading production after B-08 deployed: `purchases.column_notes_json` **still**
read *"Currency code, likely USD"*, and the measured currency caveat was **absent from
its hints**. The fix had shipped and had not taken.

**There is a third builder of `TableAnalysis`.** A table whose column signature has not
changed since the last successful index has its whole analysis **cloned from the stored
`db_index` row** (R2-3, incremental reuse). B-08's correction sat on the two paths that
build an analysis from a *tool call*; this one builds it from a *database row*, and the
AST guard beside them was scoped to model-derived analyses, so it could not see it. A
guard on two of three writers is the shape this repository keeps being caught by.

The correction moved to the one place every analysis passes through — the loop that
builds the row handed to `store_results`. It also has to live there rather than at the
builders: the corrections read what `fetch_samples` measured onto `ColumnInfo`, and the
reuse map is built before any of that exists.

**And the caveat would have stacked.** A reused analysis arrives carrying the caveat a
previous run added, and the store site prepends the current run's to whatever it was
handed. A table surviving twenty nights unchanged would have accumulated twenty copies of
the same warning, each quoting a total from a different month, with the field growing
without bound while saying one thing. `apply_measured_corrections` now **rebuilds** the
measured block instead of appending: `strip_measured_lines` drops only whole lines
beginning with the prefix, so a sentence the model wrote that happens to contain the word
is prose, and prose is not the stripper's to edit.

The guard now watches the storage path and was verified against the defect that actually
happened — removing the correction fails it naming `run`. Its selector keys on a dict
literal with a `query_hints` **key**, not on the name, because `_build_reuse_map` mentions
it too and must not be corrected there.

### Fixed — a money table records its unit, and B-09's first production run said so

The rival-table comparison shipped and was run against the real schema within the hour.
It found six diverging pairs in 24 seconds, and **not one of them was the pair it exists
for**:

```
rival tables: users vs balance_transactions        differ   16.16x over 2026-08
rival tables: purchases vs user_crm_profiles       differ 1522.38x over 2026-08
rival tables: purchases vs payment_tokens          differ  649.32x over 2026-08
```

`purchases` vs `payment_histories` was absent, crowded out by tables that rank higher and
are not about money at all. `users.balance` is a **state** in some implied unit rather
than a flow; `user_crm_profiles.total_*` is a tally. A 1522x "divergence" between them
measures nothing, and warning about a table nobody would ask a revenue question about is
exactly the noise that makes a real warning ignorable — which this feature's own tests
were written to prevent, one rule short.

The measurement gave the rule. Of the seven tables involved, **exactly three carry a
currency column** — `purchases`, `payment_histories` and one reporting view — and two of
those three are the pair that matters. So a table is comparable only if it records the
unit its amount is in. A `balance` with no currency beside it is not a quantity this
comparison can hold constant.

It connects to B-08 rather than sitting beside it: a currency column is what makes an
amount interpretable at all, and a table that records one is a table that knows it is
handling money. `currency_rate` remains excluded — it holds a number, and matching it as
a substring would readmit exactly the tables the rule removes.

The noise self-corrects: `query_hints` is rebuilt from a fresh comparison on every
`db_index` run, so the caveats that first run wrote disappear with the next one.

### Fixed — per-workflow state outlived its workflow on the resume path

B-04. `OrchestratorAgent` keeps seven per-workflow maps on an instance `chat.py` builds
at **module scope**, so anything they hold lives as long as the dyno.
`_cleanup_stale_results` frees them, and it enumerates stale ids from `_wf_seen` — a
single timestamp written by `_note_workflow_seen`.

That call sat beside the router under a comment reading *"here because every workflow
reaches this line"*. **Every workflow does not.** Eight lines above it,
`_check_pipeline_resume` returns straight into `_resume_pipeline`, so a resumed run wrote
its maps under a workflow id the sweep had never heard of, and `_wf_sql_results` holds
full `QueryResult`s with every row.

The same shape as ORCH-06, on the same path: the resume is a second implementation of the
tail, and it keeps being the one that misses what the fresh path has. The stamp is taken
at the top of `run` now, before any branch can return.

Two guards, because the two ways this breaks are not the same:

- **the stamp is taken before anything can return** — expressed as a *position*, not a
  presence. `_note_workflow_seen` was there the whole time; a test asserting merely that
  `run` calls it would have passed against exactly this defect;
- **the sweep frees every map that exists** — an eighth map added without a line in
  `_cleanup_stale_results` leaks silently and for ever, which is the worry B-04 was
  opened for. Maps are selected by their annotated type rather than by their name: the
  first version keyed on the `_wf_` prefix and flagged `_wf_sql_lock`, one lock shared by
  every workflow with nothing to free — a false finding, and the kind that gets a guard
  disabled rather than obeyed.

Both verified against planted defects.

### Fixed — a retrieved document says what kind of claim it is

B-11. Production, 2026-09-15, over 782 knowledge documents: **537 are migrations** — and
within those, **286 `alter`, 13 `drop`, 204 `create`**. Every `alter` document describes
an *intermediate* state of a table: the column widths, defaults and names as they were on
the day it ran. Once a later migration touches the same column, the earlier document
describes a schema that no longer exists, and it sits in retrieval with exactly the weight
of the current one.

The agent's only clue was the file path. Sixty-nine per cent of the corpus is history, the
header read `### api/database/migrations/2022_11_24_160945_create_sendmail_tags_mapping.php`,
and nothing said that reading it as the current schema would be wrong.

A retrieved chunk now carries a one-line qualifier by document type:

- **`migration`** — records a schema CHANGE at one point in time, not the schema as it is
  now; where it disagrees with the database index, this document is the older one;
- **`orm_model`** — how the application *declares* the table; the database may hold a
  column the model omits, and name one that was dropped.

Each marker **names where the truth is** rather than only casting doubt: a qualifier that
makes the agent less certain and no better informed has bought nothing.

`raw_sql`, `query_pattern`, `project_summary` and any unknown type carry **no marker**.
Marking everything is the same as marking nothing — the two types that do make a claim
about the database become ignorable the moment every chunk has a qualifier. An unknown
type gets none for the reason that runs through this release: inventing a claim nobody
measured is the defect, not the fix.

The guard walks the renderer and follows the value: the name appended to `parts` is the
text the agent reads, so its assignment is what must reference the marker. Its first
version checked proximity — `claim_kind_marker` anywhere within a few lines — and a
planted defect sailed past it, because the call was still there two lines up feeding a
variable the chunk no longer used. **A guard that checks proximity checks nothing.**

### Fixed — a measurement now says that it was measured

B-12. Production, 2026-09-15, over 214 indexed tables: **139 carry hedged prose**
somewhere in their generated text (*"possibly"*, *"likely"*, *"appears to"*), and **209
carry real per-column statistics beside it**. Guess and measurement sat in one block with
nothing to tell them apart, so an agent reading *"Currency code, likely USD"* had no way
to know the indexer had counted `distinct_count: 14` for that column.

`schema_context_builder` rendered `column_distinct_values_json` under *"Distinct values"*
and **never rendered `column_stats_json` at all** — the same defect B-08 closed one layer
earlier, arriving one layer later. The agent therefore saw the value LISTS, which the
sampler had spent on identifier columns (`id`, `user_id`, `payment_id`), and not the
counts, which is where the answer lives. For `purchases` that meant thirty payment UUIDs
on screen and `currency: 14 distinct` nowhere.

The measured facts are now rendered above the generated prose and labelled:

```
MEASURED (counted by the indexer, not inferred):
  deleted_at: 12 distinct, range 2024-01-01 … 2026-09-01, 98% NULL
  currency: 14 distinct, range BRL … VND
  amount: 6022 distinct, range -3000 … 2147483647
```

Ordered by how much the count narrows the column, so the ones that settle a question lead
and an identifier cannot crowd them out. Above the prose, because the first thing read
should not be the hedge. Capped, because the measurement is the valuable half and a wide
table would otherwise fill the window with it. `min == max` prints no range, since that
would imply variation which is not there, and a null rate appears only where there are
nulls.

It never invents one: no statistics, unreadable statistics, an older row without the
field, or a column with nothing countable all render **nothing at all** — silence rather
than "unknown", because a table the sampler skipped and a table with no variation are
different facts.

The stored null rate arrives from four connectors as a float, as the string `"0"`, and as
absent, so it is coerced by a named helper that returns `None` rather than swallowed by a
bare `except: pass`. Two ratchets caught the first version, and they were right to: the
decision to say nothing about nulls belongs where a reader can see it, which is the whole
argument this change makes about measurements.

### Added — the index compares two tables that both look like revenue

B-09. `payment_histories` sits in the schema index at relevance 4, described as
*"historical payment records for users, including transaction details, payment methods,
and associated metadata"*, with hints on how to join and filter it, and **no warning of
any kind**. It is movement history including internal write-offs: against `purchases` it
is off by **4.3x** for one month and by a different factor every other. An agent asked
for revenue lands there and answers confidently and wrongly.

No amount of reading `payment_histories` produces that warning. The fact is not about the
table, it is about the **relationship** — the same aggregate run on both, compared —
which is why every per-file document generated so far describes the trap accurately and
sells it anyway.

So the index computes it. `BaseConnector.period_total` runs `SUM(money)` and `COUNT(*)`
over the last **complete** calendar month, half-open, with the bounds bound as parameters;
`rival_tables` decides what to compare and stores the divergence in front of the generated
hints, where a recommendation is read.

**The selection is narrow, because every candidate costs a query against the customer's
live database.** A table qualifies only with both a money-shaped numeric column and a date
column. `total_count` is a tally and `amount_rate` a ratio, so neither is money. A money
column in binary floating point is refused outright: summing one would put accumulated
rounding error inside a fact this product presents as measured. A view is skipped, since
its aggregate measures whatever its definition selected. A table above two million rows
whose date column carries no **leading** index is skipped, because the aggregate becomes a
full scan and a background job the customer can feel is worse than a missing fact.
`created_at` beats any other date: an `updated_at` window moves rows between periods
whenever somebody edits one, so two tables compared on it disagree for a reason that is
not their contents.

Candidates are ranked by the index's own relevance, capped at six, and the pairs drawn
from them capped at eight — pairs grow as n(n-1)/2, so the ceiling has to be on the
product. Each table is aggregated once however many pairs it appears in, and the whole
comparison is bounded by a wall clock as well: the caps bound how many queries are issued,
the clock bounds what they cost, and only the second survives meeting a table the planner
decides to scan.

**It degrades to silence, never to a guess.** A failed query, an empty period on either
side, or a spent budget produces no fact — the only thing worse than no warning about
`payment_histories` is a warning about a table that turns out to be fine. A period where
one side is empty measures the backfill rather than the relationship, so it is refused
even though the ratio would be dramatic.

The last calendar month that has ended, rather than "the last 30 days", which moves under
the comparison and makes two nights disagree over nothing.

Settings: `DB_INDEX_RIVAL_TABLES_ENABLED` (on) and `DB_INDEX_RIVAL_BUDGET_SECONDS` (120).
Takes effect on the next `db_index` run.

### Fixed — the index measured fourteen currencies and advised summing them as dollars

B-08, and the shape is one this repository keeps finding: a measurement, a claim and a
consumer that all exist while nothing compares them.

Production, 2026-09-15, **one row of `db_index` for `purchases`**:

| field | content |
|---|---|
| `column_stats_json` → `currency` | `{"distinct_count": 14, "min": "BRL", "max": "VND"}` |
| `column_notes_json` → `currency` | *"Currency code, likely USD."* |
| `query_hints` | *"The `amount` column should be divided by 100 to convert from cents to dollars."* |

Fourteen currencies counted and one guessed, written by the same run into the same row.
`amount` is minor units **of `currency`** and there is no dollar column anywhere, so
`SUM(amount)/100` presented as dollars is wrong by whatever the currency mix happens to
be — and the agent says it confidently, because the index told it to.

**The model was not the failure.** `_build_table_prompt` rendered a column as
`name: type[PK][nullable][DEFAULT][comment]` and read neither `distinct_values` nor
`distinct_count`, both of which `fetch_samples` had already measured and persisted. We
measured it and did not say it.

Two layers, because a prompt is a request and not a guarantee — the rule
`resolve_sync_status` already states for the code↔DB map:

- **The prompt carries what was counted.** A measured column now renders as
  `currency: varchar(3) [measured: 14 distinct; values: BRL, MXN, USD]`. No model writes
  "likely USD" against that. The count leads because it is the part that settles the
  question; the values follow only while they are few enough to be evidence rather than a
  list. A column the sampler skipped renders nothing at all — silence, not "0 values",
  because an unmeasured column and an empty one are different facts.
- **A measured caveat goes in front of the advice.** `apply_measured_corrections` prepends
  what was counted to `query_hints` when a money column sits beside a currency column
  measured at more than one value. Additive on purpose: rewriting generated prose by
  pattern is how a correct sentence gets corrupted by a guard aimed at a different one.
  It fires only where there is a measurement to stand on — an unmeasured currency column
  is left alone, because asserting a mix nobody counted is the same defect facing the
  other way.

`currency_rate` is deliberately not a currency column: it holds a number, not a unit, and
matching the name as a substring would fire the caveat on tables with no mix at all.

An AST guard walks the validator and fails if either path that builds a `TableAnalysis`
from a tool call — the single-table one or the batch — skips the corrector. Verified by
planting a bypass on the batch site.

### Added — a comment that promises a test must name one, and the name must resolve

B-05, and it is a class rather than one stale sentence. This codebase explains itself in
comments, deliberately, and it is most of what makes its history legible — so *"a guard
test now fails if anyone does this again"* is load-bearing prose: it is the only thing
telling the next reader the rule is enforced rather than hoped for.

Unnamed, that sentence is unfalsifiable. It cannot be checked, it cannot be found, and
when the test moves the comment keeps asserting protection that no longer exists.
Measured 2026-09-15: **13 comments promised a test, 8 named one, 5 did not** — among them
the one guarding `orchestrator.py`'s `context.extra` mutation, whose defect left
`exposed_learning_ids` empty on every request the product had ever served. All six are
named now; the sixth was found by the guard itself, not by the survey that preceded it.

Two rules: a promise names a `test_*.py`, and that file exists. The second is why this is
a test and not a convention — a name that no longer resolves reads as a citation and is a
dead link.

**The name check runs over every comment, not only the ones still phrased as a promise**,
and that independence is the whole design. The first version scanned inside promise
blocks, so naming a test removed the phrasing that made it a promise and the reference it
had just acquired stopped being checked: a guard whose coverage shrinks as the codebase
complies is green exactly where the work was done. Both rules were verified against
planted defects before being trusted.

### Changed — the integration suite can run against PostgreSQL, and doing so found four differences

B-02 asked for the unit suite on PostgreSQL as well as SQLite, because `Text` versus dict
and `Numeric` versus float are invisible on SQLite. **128 unit-test files build their own
in-memory engine deliberately, for speed**, so rewriting them buys nothing the integration
suite does not: that suite is what writes through the ORM. `TEST_DATABASE_URL` now selects
the engine there, defaulting to the SQLite it always used — **688 tests pass unchanged**.

Run against `pgvector/pgvector:pg17`, it surfaced four things at once:

1. **`doc_embeddings.embedding` is `vector(384)`**, so `create_all` fails without the
   extension. On SQLite that whole migration is a deliberate no-op, so nothing had ever
   asked.
2. **asyncpg prepares every statement**, so PostgreSQL refuses `cannot insert multiple
   commands into a prepared statement` — the grant trigger had to become three.
3. **The harness holds an uncommitted transaction and every second connection blocks on
   it.** `client` overrides `get_db` to yield the fixture's `db_session` while replacing
   `async_session_factory` with one that opens its own connections. Under `StaticPool` on
   SQLite both are one physical connection and a lock is impossible; on PostgreSQL they
   are two. Reproduced from `pg_stat_activity`: `_grant_project_creation` leaves
   `UPDATE users SET can_create_projects` *idle in transaction* holding the row while the
   request path's `UPDATE users SET email_verified` waits on `Lock`/`transactionid`. A run
   that takes 198 s on SQLite had not finished in 33 minutes.
4. **PostgreSQL aborts the whole transaction after a failed statement** and refuses
   everything until rollback (`InFailedSQLTransactionError`), where SQLite lets the session
   carry on. This one is not about the harness: any code that swallows a database error and
   keeps using the same session is **already broken in production and green in CI**, which
   is precisely what B-02 exists to expose.

**The CI job is deliberately not added yet.** A job failing on hundreds of harness errors
teaches people to ignore it, and the thing to change first is the single-session assumption
in (3). The switch, the extension step, the split DDL and the measurement ship now; the row
stays open with that named as its next step.

### Added — every SQL string that reaches psycopg is compiled before it ships

PRJ-14 / B-03. The narrow check already existed: `test_pgvector_sql_is_valid.py` drives
`PgVectorStore`'s real methods with a stub pool and compiles what they compose, written
after a production rebuild ran 1 174 s and died with `only '%s', '%b', '%t' are allowed
as placeholders, got '%''`.

The board asked for it across `app/`, assuming other modules also compose psycopg SQL.
**Measured: two do.** `PgVectorStore`, and `models/base.py`, whose `pg_advisory_lock`
statement is an f-string — uncovered until now, and safe today only because the value it
interpolates is an integer constant.

So this is a static reader rather than a second runtime harness. It resolves each
statement as far as the syntax allows (a literal, an f-string's literal parts, a
concatenation), neutralises interpolations, and hands the result to psycopg's own
client-side scanner. That reduction is the right one for this defect class: the scanner
reads the **literal** text, so a stray `%` in a literal fragment survives every
interpolation and is caught no matter how the pieces were assembled. Verified by planting
one in the advisory-lock statement — it failed, naming the file and line — and removing it.

A companion test fails if the walker stops finding both known composers by name, because
a guard that has quietly stopped matching passes forever.

B-01 closed with it, as a correction rather than a change: the tool-argument guard was
**already** codebase-wide. `test_no_raw_tool_argument_reaches_a_typed_sink.py` walks
`APP.rglob("*.py")` and flags a type-assuming method, builtin or slice applied to a raw
tool argument anywhere in `app/`. The board row described a narrower state than the code
was in.

### Fixed — a generated non-answer is not stored

Measured on production 2026-09-15 over 782 knowledge documents: **25** said in prose that
the file had nothing to do with the database — including **all three** `query_pattern`
documents, one of which described a translation bundle — and **16 more** described build
output, vendor code and minified assets. Two `.gitkeep` files under
`database/migrations/` were stored as **migration documents**, because the migration
branch tested the path and never the content.

Each cost an LLM call to produce, a row to hold, an embedding to index, and a retrieval
slot it could win from a document that has an answer. The last part is the harm: a corpus
is not improved by documents that say nothing, it is diluted by them.

Two defences, in this order, because the cheapest way to not store a non-answer is to
never buy it:

- **`can_carry_schema()`** refuses the file before extraction, by SHAPE rather than by a
  list of names seen in one repository — a directory the project did not author, a
  placeholder, a file with no content at all, or a line longer than 2 000
  characters, which no hand-written source has and a webpack bundle has little else of.
  The size rule was a 40-byte floor for one CI run, justified by "the shortest real
  Laravel migration measures 232 bytes" — and `CREATE TABLE t1 (id INT);` is 25 bytes and
  a complete declaration. An arbitrary number standing in for a rule; the rule is stated
  instead, and the measured case (`.gitkeep`) is empty and caught by name as well.
  `panel/public/assets/js/vendor.js` is caught by that last rule and not by its name.
  The directory walk's own skip set now reads from the same constant, so the two cannot
  disagree.
- **`is_non_answer()`** refuses the document after generation, for the file that looked
  plausible and turned out not to be — a `SentrySampler.php` sitting among the models,
  which no path rule can predict. Bounded twice on purpose: markers are matched as
  phrases, because the word "database" appears in every document this pipeline writes,
  and a long document is never a non-answer, because *"this model does not define a
  table itself, it extends…"* is the opening of a real answer.

An AST guard checks **both** storage sites — the batch and the retry after a failure.
The second was found by walking, not by a failure, and a guard on one of two writers is
a shape this repository has been caught by before. `generate_docs` now reports
`non_answers=` beside `generated=` and `reused=`.

### Fixed — `make lint` had never run, and its failure looked like a missing tool

`VENV` was defined as `$(BACKEND_DIR)/.venv/bin`, relative to the repository root, while
eight of the eleven recipes using it `cd $(BACKEND_DIR)` first. A relative path resolves
*after* that `cd`, so each of them ran `backend/backend/.venv/bin/<tool>`:

```
$ make lint
cd backend && backend/.venv/bin/ruff format --check app/ tests/
/bin/sh: backend/.venv/bin/ruff: No such file or directory
make: *** [lint] Error 127
```

`make lint`, `make check`, `make test`, `make test-all`, `make test-integration`,
`make migrate` and `make dev-backend` — all of them, including the command `CLAUDE.md`
documents as CI parity and the one `CONTRIBUTING.md` tells a contributor to run before
pushing. The error names a path rather than a cause, so "ruff is not installed" is the
obvious reading and the fix each time was to reach for the venv directly, which left the
Makefile with its defect.

`VENV` is now anchored on `$(CURDIR)` — this Makefile's own directory, so `make -C` and
an invocation from a subdirectory resolve the same venv. `test_the_makefile_resolves_its_own_venv.py`
pins the invariant rather than the spelling: a recipe that changes directory cannot use a
path that was relative to the one it left. Verified against the original definition before
being trusted.

### Removed — the cross-encoder reranker, which never ran

`reranker_enabled` shipped default-on in 1.15.0 behind a benchmark gate, while
`sentence-transformers` was in no dependency list at all. It was corrected to `False` on
2026-08-10; between the two dates it degraded to a no-op in every deployment, and after
them it was off. **No measurement of this stage exists, because it never executed.**

Kept as scaffolding it would keep costing: two retrievers threaded a `reranker` and a
`rerank_candidates` through their constructors, the hybrid retriever widened its per-leg
fetch floor for a candidate pool nobody consumed, the schema retriever over-fetched BM25
hits for the same reason, and four call sites built a reranker from settings on every
construction. A CI gate ran its tests. A boot-time capability claim warned about it. Six
documents described it. All of that maintained a stage that has produced no ranking in
the product's history.

Removed: `app/knowledge/reranker.py`, the settings `reranker_enabled`, `reranker_model`
and `reranker_candidates`, the constructor parameters and over-fetch logic in
`HybridRetriever` and `SchemaRetriever`, the four call sites, the `capability_report`
claim, `test_reranker.py`, `test_w2_flag_flips.py`, the CI eval-gate entry, and the
README bullet. The optional `ml` extra **stays**: it is also what the 768-d embedder
needs, and that capability is live if unused.

Two tests changed subject rather than being deleted. The capability-report tests used
`reranker_enabled` as their worked example of "a flag whose dependency is missing";
`chroma_embedding_model` on the Chroma backend has exactly that shape, so the behaviour
under test is unchanged. And the README guard stops checking a *proximity* — "reranker"
within ninety characters of "default-on", a rule that survived three rewordings of one
bullet — and now checks an absence, which is what it should always have been: a reader
cannot tell a removed feature from an undocumented one, and only one of those is worth
their time.

Bringing it back means a cross-encoder in the image, the memory for it on a worker that
already runs over quota, and a benchmark that measures ranking rather than an oracle.

### Fixed — a nightly orphaned by a deploy is put back, not lost

The orphan sweep put back `index_repo` and nothing else, on the recorded grounds that
"the short kinds are covered by that cron". That is true of a `db_index` somebody started
by hand. It is false of the cron itself.

Measured on production 2026-09-14: a release at 22:20 UTC SIGTERMed the worker twenty
minutes into a nightly that had begun at 22:00. `index_repo` had already finished, so the
sweep found nothing to put back; the `daily_sync` parent and the `db_index` beneath it
were reaped and never retried. The next attempt was the following night.

Closing and re-enqueueing are now separate decisions, and the split is the point:

- **Every orphanable kind is closed** — `index_repo`, `daily_sync`, `db_index`,
  `code_db_sync`. A row belonging to a process that no longer exists is dead whatever its
  kind, and leaving it `running` blocks its own replacement through the partial unique
  index on `(project_id, kind, connection_id)`.
- **`daily_sync` is put back**, because it is the run that was lost.
- **`db_index` and `code_db_sync` are not put back on their own.** They execute *inside*
  `run_for_project`, synchronously, rather than as separate queue jobs — so re-running
  the parent redoes them, and enqueueing a child as well would have the parent's own step
  collide with it on that index. Orphaned standalone, the nightly does cover them, which
  is the original claim holding for the one case it was ever true of. Either way the row
  is closed and catalogued, and the log says plainly that the next attempt is hours away.

The test that asserted the old behaviour is replaced rather than extended: it encoded a
belief the incident disproved.

### Fixed — a truncated tool call is not an analysis, and nothing was reading the reason

The code↔DB map lost 86% of its `matched` rows after the 2026-09-10 model switch, and
the recorded cause was wrong. The board said the model "frequently returns no tool call
at all". It returns one every time; the call is **cut off mid-argument**.

`SYNC_ANALYSIS_TOOL` declares ten parameters, three of them long prose, and the per-table
call allowed 2048 completion tokens. Measured on 2026-09-15 against fourteen real
production tables: **all fourteen stopped at exactly 2048.** Arguments arrive as a JSON
string, so a generation stopped at the cap leaves the object unclosed, `json.loads`
raises, and the OpenRouter adapter substituted `args = {}` and appended the tool call
anyway. `_analysis_from_args({})` then wrote a complete row of defaults — `sync_status`
`unknown`, `confidence_score` 3, every prose field empty — and recorded it with
`is_fallback=False`.

That flag is why it survived five days. `code_db_sync_pipeline` already refuses to
persist a run whose non-fallback ratio falls below `sync_min_success_ratio_to_persist`,
exactly so a degraded model cannot overwrite a good map. A truncated call was not a
fallback, so the guard built for this read 100% success while every row it admitted was
empty: **126 of 263 map rows at `unknown`, 129 with no column notes, 121 at the default
confidence**, over a map that had held 138 `matched`.

The provider had been saying so the whole time. All three adapters set
`LLMResponse.finish_reason` — `length` on OpenAI and OpenRouter, `max_tokens` on
Anthropic — and **no production code path read it**. The signal existed and the reader
did not.

Four changes, and the order matters because only the first two are the fix:

- **A truncated tool call is refused, not parsed.** `tool_call_truncated()`
  (`app/llm/tool_args.py`) reads `finish_reason`, with an empty-arguments belt for a
  provider that reports none. Both knowledge writers — `code_db_sync_analyzer` and
  `db_index_validator`, six call sites — now fall back on it, so the persist guard sees
  the degradation it was built to see.
- **`sync_status` and `confidence_score` moved to second and third in the schema.** A
  model emits arguments in schema order, so a cap removes the end. Those two sat ninth
  and tenth behind three prose fields, which is why the failure looked like a model that
  would not decide rather than one never asked.
- **The caps became settings** — `SYNC_ANALYSIS_MAX_TOKENS` (8192),
  `SYNC_ANALYSIS_BATCH_MAX_TOKENS` (16384), `DB_INDEX_ANALYSIS_MAX_TOKENS` (8192). A
  setting rather than a constant because the right value is a property of the model: the
  eight measured on the same fourteen tables ranged from 1386 to 4735 completion tokens
  for one analysis, a 3.4x spread.
- **An AST guard keeps the class closed.** `test_a_truncated_tool_call_is_not_an_answer.py`
  walks `app/` and fails on any call that hands a model a tool and **chooses** its own
  completion cap without reading `finish_reason` in the same function. A cap forwarded
  from the caller's own parameter is excluded deliberately: `LLMRouter.complete` is a
  pipe, and a pipe cannot know what a half-written answer means for the caller's data.
  Verified against a planted defect before being trusted.

Measured through the shipped path after the change, against the same fourteen tables and
the model production runs today: **0 of 14 decided → 13 of 14.** Raising the cap alone
would only have moved the boundary; the refusal is what stops the next schema finding it.

### Fixed — ten settings that read as levers and moved nothing

`reranker_enabled` was the loud case of this: documented default-on while its dependency
was in no dependency list. That one is findable at boot, because it names a missing
package. This is the quieter case, which `ops/capability_report.py` structurally cannot
catch — a setting referenced **nowhere outside `config.py`**, with no dependency to miss,
while a constant a few files over decides the behaviour it claims to control. An operator
reaches for it during an incident and nothing happens.

`git_freshness_fetch_origin` is the example worth keeping: six lines of docstring, an
entry in `CLAUDE.md`, a line in `CHANGELOG.md`, and a real implementation behind it —
`GitTracker.classify_freshness_async(..., fetch_origin=…)` — that **both** of its two
callers declined to reach. It is passed now.

**Six wired**, because each had a constant it was meant to replace: the three learning
ranking weights (hardcoded `0.4`/`0.4`/`0.2`, and plumbed all the way through
`AgentSettingsView` first, which is what made them look connected),
`learning_subject_blocklist_extra` (the documented extension point, never merged into the
frozenset it extends — so a deployment that added a term kept storing learnings about it),
`max_lesson_length`, and `tool_preview_max_chars` (eight literal `[:500]` slices).

**Four deleted**, because inventing a use for a knob nobody ever wired is adding a feature
under the guise of a fix: `include_sample_data`, `min_synthesis_length`,
`slow_query_warning_ms`, `stripe_publishable_key`. `extra="ignore"` means a deployment
that set one of them keeps booting; it simply stops being told a lie about it.

`test_every_setting_is_read` fails on the next one. Its allowlist carries a reason per
entry and a second test enforces that — `db_connection_ceiling` is consumed by its own
boot validator, and the four `stripe_price_*` are reached through
`getattr(settings, f"stripe_price_{plan.id}")`, so neither is dead and both would
otherwise read as such.

### Fixed — one heartbeat, one truth (PRJ-02)

Four run kinds beat four different ways, and three of them ticked a row the reaper does
not read. Measured on production v409 with both rows in one frame: a `code_db_sync` at
**319 s** elapsed had **302 s** since its `IndexingRun` beat and **11 s** since its
summary beat, while the worker log showed it analysing tables in that same second. It was
reaped at 347 s — 345 s the night before, so the timing is arithmetic rather than luck —
and then **completed successfully at 619 s**, its row reading `failed: stale run reaped`.

The consequence is not cosmetic: `/sync-history`, the UI, the attention rail and the
reaper's own requeue budget all read that status, so the product could not tell a
successful run from a failed one in its own table. PRJ-01's fix had to be verified on the
map it wrote rather than on the run row describing it.

- **One writer.** `run_beat_by_workflow` is extracted from the shape `pipeline_runner`
  already proved, keyed on `workflow_id` because that is what the two pipelines hold
  (`IndexingRun.workflow_id` is UNIQUE). `db_index` and `code_db_sync` now beat **both**
  rows — the summary beats were never the bug, since the reaper sweeps four models and
  each row needs its own.
- **The last status condition is gone.** The `daily_sync` parent beat was the fifth and
  final writer carrying `WHERE status = 'running'` — the shape `pipeline_runner` removed
  on 2026-08-31 under a comment whose first line says it *"mirrors
  daily_knowledge_sync_service"*. It mirrored the version that has since been fixed.
- **A reaped-then-completed parent is reconciled**, not left `failed` forever: the tail
  skipped its own terminal write because the row was already terminal, so the reaper's
  provisional guess became permanent. The reap fact is preserved in `meta_json["reaped"]`
  — both are true.
- **A beat that matches no row says so**, once per gap. A targeted UPDATE matching
  nothing raises nothing, and that silence is why the 2026-08-31 gap could not be
  diagnosed from the data.
- **An AST guard** fails the build on any heartbeat writer conditioned on status. This
  condition has now been written five times; the guard found the fifth.
- Plus two the audit named beside it: the pipeline sets `IndexingCheckpoint.status` when
  it fails (it caught every exception rather than raising, so the caller's `mark_failed`
  never fired and the checkpoint stayed `running` until the reaper flipped it 300 s
  later), and the pre-index schema peek is bounded at 30 s (it connects to the customer's
  database *before* the heartbeat opens, so a hung tunnel was reaped before the pipeline
  had begun).


### Fixed — four controls that described something and would not take you there

Each is small, and each stopped a step of the basic loop for a user who did the
reasonable thing.

- **The Getting Started checklist** told a first-time user to create a project, add a
  connection and connect their code — as three plain `<div>`s with no handler. Each step
  now takes them there, in **both** copies: the sidebar renders the list twice, mobile
  and desktop, and fixing one would have left it inert on exactly the devices least able
  to work around it. A test counts both.
- **The Data panel** printed *"No repository connected. Code questions are unavailable
  without one"* on the panel called Data, with no control to connect one. `repo_url`
  lives on the project, so the way in was the sidebar's project form or the one-shot
  onboarding wizard — and a user who dismissed onboarding read a statement of absence
  with nowhere to click.
- **The demo was reachable exactly once.** `POST /api/demo/setup` had a single caller
  inside a wizard that mounts only while the user is un-onboarded with no projects, and
  every exit from it — Escape included — calls `completeOnboarding()`. Pressing Skip
  burned the fastest path to a working product permanently. `LoadDemoDataButton` loads it
  from anywhere, and says so honestly when it cannot.
- **Past batch runs were write-only.** `GET /api/batch?project_id=` and
  `DELETE /api/batch/{id}` have had typed clients since they shipped and no component
  caller, so a run was readable only in the modal that produced it — closing it was
  final, and the rows stayed in the database and left the product. A `Batch runs`
  section on the Data panel lists them, with empty, loading, error and delete-failed
  all rendered rather than assumed.
- **A failed run showed a string and never its steps.** `GET /api/runs/{id}/events`
  returns each step with its status, detail and `elapsed_ms`, and its typed client had
  no caller — so when a repository index died at `graph_build`, the interface could say
  *"stale run reaped"* and nothing about which step, how far in, or how long it had been
  working, which are the three things that decide what to do next. A failed run now
  offers **What happened**.
- **The Activity panel was hidden from non-owners and not denied to them.** The sidebar
  omits the entry (`Sidebar.tsx:325`), and `?panel=logs` is a URL an editor can be
  handed; the panel itself did not check. The backend refuses the data either way, so
  this is about the UI saying why rather than rendering a screen of empty sections — a
  control that is only hidden is not a control that is denied.


### Fixed — the coercion class, closed by a machine rather than by attention

Three passes by a careful reader over the same defect class produced three incomplete
results. The outage of 2026-09-10 found two fields; the ladder walk after it found a
sixth in a module the outage never touched; a later sweep found **five more in a file
the fix had already edited** — `db_index_validator` received `as_text` on two fields and
left the five siblings in the same constructor raw. The class is invisible at the call
site, because `args.get("business_description", "")` reads exactly like a string.

So the closure is a test, not a resolution. `test_no_raw_tool_argument_reaches_a_typed_sink`
walks every module under `app/` and fails when a tool-call argument reaches something
that assumes its declared type — a `str` method, `int()`/`float()`, a slice — without
passing through `as_text` / `as_int` / `as_float` / `as_bool`. It found three more sites
the sweep had missed, all the same shape: `(args.get("x") or "").strip()`, where a
non-empty dict is truthy and sails through the guard into an `AttributeError`.

**The guard is deliberately narrow.** It recognises `str(…)` as the coercion spelled
inline, and it recognises a call inside a `try` that catches `TypeError`/`ValueError` —
because `int(args.get("max_results", 5))` under such a handler *is* the correct pattern,
and flagging it would teach a reader that this test does not know what it is looking at.
Every exemption carries its reason in the file, and a second test fails if one does not:
a guard that cries wolf is one somebody disables.

`as_int` and `as_bool` join `as_text`. `relevance_score` was the quiet member of the
family — `int({})` raises *inside* the surrounding `try`, so a bad score discarded the
LLM analysis of that table **and of every table after it in the batch**, with no error
anywhere. `as_bool` matters because `bool("false")` is `True`.

**And a claim computed from the input.** `db_index_pipeline` emitted
`Stored {len(analyses)} table entries` **before** the commit that decides whether
anything was stored — so a run losing all 213 tables to one bad field reported storing
213. It counts what `upsert_table` actually took, and reports after the commit.


### Fixed — the first run, and the second interface

**A new email/password account could not create a project, and the interface named the
wrong reason.** `User.can_create_projects` defaults to `False` and is granted *by* email
verification (`auth_service.verify_email`), so an unverified account is one click from
being able to create. The backend has distinguished the two causes since F-PROJ-01, with
two different 403 messages. The UI collapsed them into *"Project creation requires
approval … you need to be approved first"*, whose only button posts to an endpoint that
sends an email to a human — so the one group that could help itself was sent to a
waitlist. Google sign-in sets both flags, which is why this was invisible to anyone who
tested with Google: **the product's basic loop could not start at all for an email
signup.**

**And the resend button claimed a delivery nobody had checked.** `EmailService._send`
returns `False` with no provider configured and after its retries are spent;
`POST /api/auth/resend-verification` discarded that boolean and answered `{"ok": true}`
either way, so the banner said *"check your inbox"* about a mail that was never
dispatched — to the account type that cannot proceed without it. Registration already
carried the field (`verification_email_sent`, and its comment says exactly why); the
resend path did not, and the frontend read neither. The route reports it now and both
surfaces say what actually happened.

**The MCP interface disclosed less than the web for the same answer.** Both run the same
orchestrator, so the reasoning and the gates were already identical; the wrapper was not.
Three things the web has always shown never reached an MCP client:

- the **knowledge-freshness warning** — an agent received a confident answer from a
  six-week-old index with nothing to object;
- **every query-bearing stage's table** — a pipeline answer computed from three stages
  showed one, which is ORCH-09's shape on a surface the remediation board did not cover;
- **which connection answered**, for an agent holding several.

The connection picker took `connections[0]` with no check that it is a *database*, so a
project whose first connection is GA4 answered a natural-language SQL question with no
database attached. Filtered on the row rather than on a built config, because `to_config`
decrypts credentials and re-runs the rebinding guard — a filter that costs that per
discarded candidate is the wrong filter. And `resources.py` returned `str(e)` unscrubbed,
the same defect fixed in `tools.py` as AUTH-06 and left standing one file over, where the
exception can carry a DSN.



### Fixed — the coercion is one rule now, and the ladder walk found a sixth field

PRJ-01's stage-10 ladder walk asks each requirement what its seam is and reads the other
side of it. R1's seam is "a tool-call argument becomes application data", and the other
side of it is not one module: `db_index_validator` writes `summary_text` and
`recommendations` — both declared `type="string"`, both landing in `Text` columns
(`db_index.py:89`) — with no coercion at all. It has not failed yet because the nightly
`db_index` has not met an object in that field; the writer beside it in the same file had
an ad-hoc `isinstance(..., dict)` guard, which is exactly the pattern that let one field
survive while its neighbour broke.

`as_text` now lives in `app/llm/tool_args.py` and both modules use it — **eleven fields
across two modules**, named individually in `test_tool_args_coercion.py` so a twelfth
cannot be added without the test noticing. The ad-hoc guards are gone; they were dead once
the helper ran first, and a dead guard reads like protection.

The rule it states once: **a tool-call argument is untrusted input, and its declared type
is a request, not a guarantee.** Parse it at the boundary or the database will, hours
later, in a background job.


### Fixed — the second defect in the same clause (PRJ-01 follow-up)

The first rebuild after PRJ-01 deployed failed one line further on:

    psycopg.errors.UndefinedColumn: column "doc_id" does not exist

`doc_embeddings` has never had a `doc_id`; its primary key is `(project_id, id)`, and the
`sym:` prefix the filter matches lives on `id`. **Two defects sat in one clause, stacked so
that the outer one hid the inner one** — psycopg refused the statement for its unescaped
percent before Postgres could refuse the column, so escaping the percent did not fix the
clause, it revealed the rest of it. Both `generate_docs` and `code_symbol_embed` call this
method, and production has held **zero** symbol chunks since #344 shipped on 2026-09-11.

The test written for the first defect proved the statement was *parseable*, which is what
the production error had said, and could not know whether the columns existed. It now also
checks every identifier the statement names against `DocEmbedding.__table__.columns` — no
database, so it runs in the ordinary suite. Worse, that test had asserted `"doc_id LIKE" in
sql`, written from the code rather than from the schema: it locked the second defect in
while proving the first was gone. A test that asserts the bug is worse than no test, and
the column check is what makes that shape impossible to write again.


### Fixed — PRJ-01, the production hotfix wave

Wave 0 of ADR-0005. Four defects the 2026-09-13 audit measured against production, two of
them live outages nobody's gate could see, each shipped with a test that is red on the
commit before it.

**The code↔DB map had not updated since 2026-09-09.** Four consecutive `code_db_sync`
runs died in `store_sync` with `asyncpg.exceptions.DataError: invalid input for query
argument $6: {} (expected str)`, while the nightly sync reported it had run. The parsing
line dates from March; what moved on 2026-09-10 is `DEFAULT_LLM_MODEL`, to a model that
returns JSON **objects** for parameters the tool schema declares `type="string"`. One
neighbouring field had a `isinstance(..., dict)` guard and the two beside it did not.
Every string-declared argument of that analyzer now passes through one coercion helper —
six fields, not the two observed failing — and an unserialisable value degrades to the
default rather than reaching the driver. The existing fixture mirrored the *schema*
(`"{}"`), which is why 8 698 tests stayed green through four nights of production
failure; the new ones mirror a *model*.

The same round found a fifth site of the same class: `SyncSummaryResult` takes four
schema-declared `string` arguments into four `Text` columns, and it runs *after* the
per-table store — so while that one was failing it never had the chance to. Fixing only
the observed half would have moved the outage one step later rather than closing it.

**Every repository rebuild that reached `generate_docs` died.** `PgVectorStore.delete_by_source_path`
composed `" AND doc_id LIKE 'sym:%'"` by concatenation into a query psycopg3 scans for
client-side placeholders, so it raised `only '%s', '%b', '%t' are allowed as
placeholders, got '%''` — introduced by #344 at 20:43 UTC on 2026-09-11 and killing a
1 174 s run at 19:48 the next day. The literal is doubled now, and a test runs psycopg's
own scanner over every statement that store composes, needing no database. Nothing had
read the production vector backend's SQL at all: the store's unit test asserts the
factory and the signatures without executing a statement, and `make setup` creates SQLite
where pgvector's migration is a deliberate no-op.

**`exposed_learning_ids` never reached a response, on any request ever served.**
`OrchestratorAgent.run` recorded the router's verdict with `replace(context, extra={…})`,
which builds a **new dict**; every sub-agent then wrote into copies of it while
`ConversationalAgent.run` read the dict it had constructed. `credit_validated_learnings`
was a no-op, thumbs-up and thumbs-down had nothing to attribute, and `times_applied`
never moved — R4-1, R4-2 and R4-3 inert behind one keyword argument. `dataclasses.replace`
copies a *reference* when a field is not passed, so all three sites that rebuilt `extra`
now mutate it, and an AST guard fails the build if anyone rebuilds it again. That guard
found a third site the grep for it had missed.

**A completed answer's `total_duration_ms` was its last query's execution time.**
`QueryResult.execution_time_ms` is a `float` defaulting to `0.0`, never `None`, and
`finalize_trace` writes any value that `is not None` over the elapsed time the buffer
flush already measured. All three transports passed it. The three call sites pass `None`
now, and an AST guard over `chat.py` keeps them there — the duration is the number
ADR-0005's latency criterion is graded on, and a metric computed from the wrong quantity
cannot fail.

### Fixed — three defects every gate was green on

Board row 28. A review of the 25 PRs this programme merged (#343–#367), run with lint,
format, `mypy` over 413 files and 8 698 tests already passing. Two of the three were
introduced by fixes in this same programme, which is the point of asking.

**A rebinding refusal told the user to re-enter their password.** `SQL-07` moved the
DNS-rebinding guard into `ConnectionService.to_config` — the right funnel, since every
query, index and health check passes through it. What that missed is that
`HostNotAllowedError` **subclasses `ValueError`**, and `to_config`'s callers already
catch `ValueError` to mean one specific thing. So the chat path answered a host refusal
with *"Cannot decrypt credentials for connection 'prod'. Please re-enter the password in
Settings → Connections."* They would re-enter it, it would fail again, and nothing
anywhere would say the host now resolves to an address connections may not reach. On the
other 34 call sites it was a 500 with no message at all, because the generic `ValueError`
handler re-raises what it does not recognise. `_safe_to_config` re-raises the host error
rather than translating it, and `main.py` registers a handler for it **before** the
generic one: 422, with the guard's own sentence naming the host and the address.

**The dollar gate cost six queries per LLM call.** The unit was right (ADR-0004); the
implementation was not. `check_budget` ran two token sums and then `_spend_since` twice,
each of which ran a priced sum and an unpriced-token sum — and the gating `DbUsageSink`
calls it after **every** completion, so a twenty-step orchestrator run issued 120 queries
where it had issued 40. The six figures come from one table, one user and one outer
window, so they are now one query with conditional aggregates: fewer round trips than
before the ceiling existed. The result is a frozen dataclass rather than a
`dict[str, float]`, because token counts are integers and money is not — mypy caught that
lie at the first caller that needed an `int`.

**The MySQL row cap was applied per query, and the obvious fix was worse.** `SET SESSION
SQL_SELECT_LIMIT` lives as long as the connection, and aiomysql pools connections, so
setting it before every query was a round trip for a value already set. The first attempt
appended it to `init_command` beside the read-only statement, joined with `;`. aiomysql
sets `CLIENT_MULTI_STATEMENTS`, so the server accepts that — and `Connection.query` reads
exactly **one** result packet, leaving the second OK packet on the wire. That is the
protocol desync `SQL-03(b)` exists to prevent, re-introduced by the fix for `SQL-03(a)`.
The cap is applied once per pooled connection through a `WeakSet` instead, so a
connection the pool discards drops out on its own.

Six planted defects; one of the guards failed against its own — the window test checked
only the dollar figures, so a defect that dropped the day condition from the **token**
total passed. It checks all four daily figures now.

And one pre-existing test went red and was right to: `test_it_sums_total_tokens` asserted
`"TokenUsage.total_tokens" in check_budget`'s own source, and the collapse moved the sum
into a helper. Its docstring had said that if the gate ever sums something else the test
should fail rather than quietly stop mattering — so it follows the sum to where it lives
now, rather than pinning its address.

### Fixed — five places the system said something it had not checked

Board row 27, the last on the board; `OPS-11`, `OPS-14`, `API-07`, `KNOW-09`, `TEST-02`.

**Two writers owned one column and neither knew about the other** (`OPS-11`).
`claim_due` advances `next_run_at` atomically at claim time — that conditional UPDATE
*is* the multi-dyno guard — and `record_run` then overwrote it from `datetime.now()` at
**completion** time. A run that outlasts one cron interval therefore skipped the slot it
had already reserved, and two dynos finishing at different moments disagreed about which
instant comes next. `record_run` now leaves the reservation alone, and computes a slot
only when there is none — `run_now` records a run without claiming, and a NULL
`next_run_at` would drop the schedule out of `get_due_schedules` for ever.

**The web process buffered the worker's spans** (`OPS-14`). `_deliver_local` runs every
persistence hook, including on the Redis rebroadcast path, so every `pipeline_start` a
worker published created a `_WorkflowBuffer` in the web process too — and only a matching
`pipeline_end` **on the same process** frees one. `RunCoordinator._on_event` has guarded
against exactly this since it was written; `TracePersistenceService._on_event` did not.
The guard reads the tracker the service is attached to rather than the module singleton:
the same object in production, and only one of them is the truth in a test.

**Two routes handed out the raw driver exception at a 200** (`API-07`). On a failed
connect that is precisely the message most likely to carry a DSN. Nothing needed
writing — `app/core/redaction.safe_error` already exists, and its docstring already says
*"use at every site that puts an exception's own words into an API response"*; two sites
did not. The log keeps the full text.

**Twelve steps recorded a completion; five were read** (`KNOW-09`). Not uniformly a
defect — `ast_parse` and `graph_build` are ungated on purpose, because they rebuild
in-memory state a resumed process does not have — but three of the writes carried
comments explaining that a resume must re-run a failed step, and **no resume ever read
those names**. The guard those comments described was inert in both directions, and a
comment asserting a mechanism that does not exist is worse than none: the next reader
trusts it. `STEP_RESUME_INTENT` declares `GATED`/`UNGATED` per step with the reason, a
test compares the declaration against what `_run_steps` actually reads, and the two false
comments are corrected rather than deleted — the conditionals stay, because the
completed-step set is also the run's own history and recording a failed step would make
that history wrong.

**The retrieval gate was one-sided, and its docstring said otherwise** (`TEST-02`,
downgraded high → low by its own verifier). `test_the_stub_alone_cannot_pass_the_gate`
proves the dense leg cannot carry the gate; the mirror was missing. Measured here: with
the dense leg returning **nothing** for every question, `run_eval` still passes and
`ndcg_at_k` actually *rises* — the fixture corpus is 29 short documents worded to match
the 10 golden questions lexically, so real BM25 clears every floor alone. Retrieval
**quality** and leg **liveness** are two properties and the floors carry only the first.
The second is measured by contribution rather than score: a document only the dense leg
knows about must come back, and must stop coming back when that leg is emptied. Raising
the floors would not fix it, and rewording the corpus to defeat BM25 would trade one
blind side for the other. The file's docstring now says which property it carries.

**Nine planted defects, and the most important one passed first time.** The OPS-11 test
used an hourly cron, so `claim_due` and a recomputing `record_run` landed on the *same*
instant and "overwrote" was indistinguishable from "left alone". It pins a deliberately
distinctive slot now. Two more of the same family: the API-07 guard searched the source
for `str(exc)` and went red against the comment explaining the fix — the third time in
this remediation that a guard matched its own prose — so it reads the return expressions
through the AST instead.

**And one assertion was wrong rather than the code.** The redaction test claimed the host
was scrubbed. It is not, and should not be: the host is the caller's own configuration
echoed back to the person who entered it, and *"could not connect to [redacted]"* tells
them nothing they can act on. What must never travel is the credential, which they did
not type into this response and may not know.

### Fixed — five connector defects, each a place the data path went round a guard

Board row 26; `SQL-03`, `SQL-05`, `SQL-08`, `SQL-09`, `SQL-10`.

**Two regexes read the same string and disagreed** (`SQL-10`). `SafetyGuard`'s
leading-token pattern allows a leading `(` on purpose — `(SELECT 1)` and
`((SELECT 1) UNION (SELECT 2))` are ordinary SQL — and Postgres's `_ROW_RETURNING_RE`
did not. So the guard admitted the query and the cursor decision refused it, dropping it
into the non-cursor branch, which materialises the whole result set in the dyno's memory.
The row cap is applied after that, so it bounds what is *returned* and not what is held.

**`$` matches before a trailing newline** (`SQL-05`). `_SHELL_SAFE_RE` ended in `$`, so
`"10.0.0.5\n"` was classified shell-safe and returned unquoted, ending the command line
early. `\Z` matches only at the end of the string. Separately, the substitution loop
wrote each value into `result` and then looked for the next placeholder **in `result`**,
so a value that *is* a placeholder string got expanded on a later iteration —
`{"db_host": "{db_name}", "db_name": "secrets"}` put the database name in the host
position, ordered by whatever the caller happened to build. One pass now, with the
quoting context still taken from the characters adjacent to each placeholder.

**MongoDB columns came from document #1** (`SQL-09`). Heterogeneous documents are the
whole point of the model, and `_infer_fields` exists in that same connector because it
knows so. A field absent from the first document was invisible in every row, and
`d.get(c)` filled the gap with `None` — leaving a reader unable to tell "this document
has no such field" from "the field is null". Columns now cover every document, in
first-seen order so they do not shuffle between runs.

**Tables were sampled by bare name** (`SQL-08`). Postgres introspection deliberately
returns every non-system schema and fills `TableInfo.schema`; the index pipeline passed
`table.name` alone, so `SELECT * FROM "events"` resolved against the session
`search_path` and read a table of that name in `public`, or none. The same for distinct
values and column statistics. The three helpers take a schema now, and
`_qualified_identifier` quotes the two parts separately — quoting `"analytics.events"`
as one identifier names a table nobody has.

**MySQL's row cap bounded memory and not the wire** (`SQL-03`). `SSDictCursor` is
unbuffered, and closing it calls `_finish_unbuffered_query()`, which the driver documents
as reading to EOF because the MySQL protocol has no way to say "stop sending". A
`SELECT *` over a hundred-million-row table transferred every row before the call
returned. The fix is to stop the server producing them: `SQL_SELECT_LIMIT`, per session,
set to one more than the cap so the `+1` truncation sentinel still works, and best-effort
because failing a query over a performance safeguard trades a slow answer for no answer.
And a timed-out connection is closed rather than released — `asyncio.wait_for` cancels
mid-cursor, and an unbuffered connection interrupted that way still has unread rows on
the wire, so the next caller's first read is somebody else's result set. `postgres.py`
has terminated its connection for exactly this reason since it was written.

**Two things this taught, both from doing it rather than reading it:**

Widening the three introspection signatures broke five fake connectors, and the failures
did **not** read as `TypeError`. The pipeline wraps each call in a broad
`except Exception`, so a signature mismatch produced no samples, no distinct values and
no statistics, with no error anywhere — indistinguishable from a table nobody could read.
Narrowing that handler is the wrong fix, since it exists so one unreadable table does not
fail a whole index; a test over `ADAPTER_REGISTRY` catches the mismatch where it is loud.

Twelve planted defects, and **two of the guards failed against their own**. One asserted
`"schema=table.schema" in source` — there are four call sites, so removing it from one
left the substring in three and the guard passed while that table went back to
`search_path`; it walks the AST per call site now, and refuses to believe itself if it
finds fewer sites than exist. The other exercised `_apply_row_limit` directly, so deleting
its call from `execute_query` left every test green and the wire unbounded; it drives the
real `execute_query` and reads what was sent.

### Security — an unverified account could accept somebody else's invitation

Board row 25; `AUTH-01`.

`accept_invite` proves the caller's **stored** email equals the invite's — and the caller
chose that string at registration. `POST /api/auth/register` returns a live session
immediately with `email_verified=False`, and until now the only gate on that column
anywhere in the API was project *creation*. So an owner invites `newhire@corp.com`; an
attacker registers that address before the real person does, calls
`GET /api/invites/pending` — which filters on the email string alone and returns the
invite id, role and project name — and accepts it.

The check now sits **inside** the `_skip_email_check` branch, which is the interactive
path and the attack. Both callers that skip it have just proven the address: one runs
immediately after `verify_email`, the other after a Google login, which is pre-verified.
A test pins the placement, because moving the check one level out would stop Google
sign-ins accepting invitations at all.

### Security — the DNS-rebinding guard ran at save and never at connect

`SQL-07`. `host_guard`'s own module docstring argues that both checks resolve DNS and
inspect every address returned, *"because `db.attacker.test` may resolve to a public
address in the operator's check and a private one a second later"*. That reasoning holds
only if the check runs when the socket opens — and it ran once, at write time, after
which the stored host was reused by every connector's `connect()`, by `SSHTunnel.start`
and by `to_config`.

On a deployment with `CONNECTION_ALLOW_PRIVATE_HOSTS=false` — the multi-tenant posture
the guard exists for — a tenant saved a host whose A record was public at that instant,
repointed it at `169.254.169.254` with a short TTL, and called
`POST /api/connections/{id}/test`.

`to_config` re-checks, because it is the one funnel every query, index and health check
passes through and a check per connector is four places to forget it. The cost is a
resolver cache hit on the hot path and a real lookup exactly when the record has expired,
which is the moment that matters — and the metadata-endpoint refusal is unconditional, so
the check earns its place even where private hosts are allowed.

### Fixed — two unbounded inputs

`OPS-08`: the worker's `max_jobs = 8` is right for the short jobs it was chosen for, and
a repo index is not one — measured at 967 MiB peak, and still over quota at batch 32 on a
1 GiB dyno. **One of them already exhausts the dyno**, so eight at once is seven more than
fit. Bounded by a semaphore rather than `max_jobs = 1`, which would serialise the
analytics collection, the batch runner and the db-index behind an index that runs for
hours. Latent on a one-project deployment, which is why it went unnoticed; real for any
self-hosted install whose nightly wave enqueues one per project in the same second.

`ANA-06`: `source_config` is an unvalidated free-form dict on both create and update, and
the clamp the runbook promises (`safeInt(..., 1, 3650)`) lives in the React form, which a
direct API call bypasses. `{"backfill_days": 100000}` was accepted, and every run then
enumerated 100 000 daily periods per report — 500 000 vendor calls — **beginning in
1752**, while `GET /collection-status` rebuilt the same 500 000 period strings on a
read-only endpoint. Clamped on the server to the form's own bounds, because a server bound
that disagrees with the control the user is looking at produces a refusal they cannot act
on.

### Fixed — the board claimed to cover the audit and nothing could check it

With all 24 rows ticked and every one carrying evidence, a set-comparison of the 164
finding ids in the audit against every id the rows reference found **15 with no row at
all** — `AUTH-01` and `SQL-07` among them. One (`TEST-13`) had been fixed anyway as a
rider on row 21; fourteen had not.

Nothing was wrong with any individual row. The failure is the one this remediation
programme keeps meeting: **a completeness claim nobody could compute.** A board is a list,
an audit is a list, and until something compared them, "the board covers the audit" was an
impression formed by reading down the page. `test_every_finding_has_a_row.py` makes it an
exit code, and carries a second test proving the comparison can actually go red. Rows
25–27 carry the remainder, grouped by seam.

Eight planted defects. Two of the guards failed that test in draft, both with the same
mistake — matching a **name** rather than a behaviour. One asserted that
`MAX_CONCURRENT_REPO_INDEXES` and `Semaphore` both appear in `worker.py`; deleting the
`async with` while keeping both passed it. It runs four indexes and measures the peak now.
The other searched `connections.py` for `clamp_backfill_days` or `_validate_source_config`;
emptying the validator's body, leaving the function defined, passed it. It builds a real
`ConnectionCreate` and a real `ConnectionUpdate` now.

And mypy caught a defect the tests could not: the re-check passed `conn.connection_string`,
which the model does not have — an `AttributeError` on every config build, i.e. on every
request that touches a database.

### Fixed — a model deleted from a file that still exists was asserted forever

`KNOW-06`, the last item the 2026-09-09 audit left open, and the board's row 9 recorded
it as staying open **with its measurement** rather than as an oversight.

`_incremental_update` copies every cached entity whose name is not in the fresh set, and
removes only entities whose `file_path` is in `deleted_files`. Delete `class LegacyOrder`
from `app/Models/Legacy.php` while the file itself remains, and the commit puts that path
in `changed_files`, not `deleted_files`: the entity satisfies neither condition, survives,
and is re-copied from the cache on every subsequent run. It then travels into
`project_caches`, into `generate_summary_doc`, into every document's `enrichment_context`
and into `graph_db_bridge`'s lineage — with its inferred table name, columns and
relationships. Only a full rebuild ever removed it.

**The refusal to close it earlier was right, and it named what was missing.** The code
carried a paragraph explaining that the audit's own fix direction — *drop entities absent
from the fresh set* — deletes live entities, because entities come from the database
schemas and an empty fresh set means both "the file stopped defining it" and "no schemas
were passed to this run". What it asked for was a per-file model re-scan. That scanner
turns out to be one call away: `repo_analyzer._extract_model_names` reads class
declarations per file, and is where these names came from in the first place.

So the rule is **positive**, not an absence. An entity is dropped only when its own
defining file was read in this run and no longer declares its name. Kept otherwise: a
file that did not change did not change its declarations; an entity with no `file_path`
has nothing to re-read; and a file that could not be opened vouches for everything it
used to declare — `deleted_files` is how a deletion is stated, and guessing one from a
failed read would delete live entities whenever a working tree is mid-checkout.

Six planted defects. Three were caught; the other three were the useful ones:

- **A real gap.** The test asserting that an unchanged file's entities survive pointed at
  a path that was not on disk, so it passed through the unreadable-file branch and proved
  nothing about `changed_files`. A defect that scanned every file regardless of the
  changed set went green against it. The fixture writes both files now.
- **A guard that decides nothing.** The empty-`file_path` clause cannot change an
  outcome: `repo_dir / ""` is the directory itself and reading it raises, so the entity
  survives either way. It stays — cheaper and self-documenting — with that written in the
  code and in the test, rather than a test claiming to prove a line it cannot
  distinguish.
- **An optimisation mistaken for a guard.** `if not changed_files: return` changes no
  behaviour; the membership test already keeps every entity when the changed set is
  empty. The test holds the behaviour and says so.

### Added — the per-account OpenRouter key finally reaches the provider

Board row 1c; BILL-01's other half, left open by choice in `ADR-0003`.

`provision()` mints a real key against OpenRouter, encrypts it into
`llm_credits.key_encrypted`, meters it, renews it and revokes it — and was the **only**
place that ever decrypted it, inside the same function, whose one caller discards the
return value. `OpenRouterAdapter` bound `settings.openrouter_api_key` at construction and
nothing downstream carried account context, so **no inference call had ever presented a
per-account key**.

ADR-0003 left it that way for a stated reason: a key is not a containment layer if a
request can leave it, and it cannot bind on the OpenAI/Anthropic fallbacks. ADR-0004 then
moved containment to a dollar ceiling that holds whichever provider served the call, which
is what turns this from *the only thing between an account and an unbounded bill* into an
**additive** change whose value is provider-side attribution per customer, plus a second
belt on the OpenRouter path.

**The difficulty the board row recorded held exactly.** `chat.py` builds
`ConversationalAgent()` at **module level**, so one router and one set of adapters serve
every request in the process; a constructor argument cannot reach it, and threading the key
through `complete()` from every call site would touch dozens of them and still miss the
next one. The key travels in a request-scoped `ContextVar` — the mechanism that already
carries the MCP principal and the workflow id — read by the router only after its
constructor argument, so the background indexing routers that pass theirs explicitly are
unchanged. The adapter presents it as a per-request header override rather than building a
client per request, which would throw away connection pooling for a header.

**Three things it deliberately does not do**, each guarded:

- *Claim to bind where it cannot.* An OpenRouter key presented to OpenAI is a 401, not a
  fallback, so the key is offered to OpenRouter alone. A request that falls back now
  carries a second disclosure line: it left the account's key behind, the call is billed to
  the operator account, and per-customer attribution is short by it. Not a refusal —
  `llm_allow_provider_fallback` is where a deployment makes that trade, and it should not be
  made twice in one function.
- *Cost a database round trip per LLM call.* Resolved once per request, by the caller that
  already holds the session and the user id.
- *Fail a request because the key could not be read.* An account with none provisioned, a
  ciphertext written under a retired `MASTER_ENCRYPTION_KEY`, or a database that is simply
  down all yield the operator key — which is exactly what every call used before this
  existed. Refusing here would turn a reporting feature into an outage, and the plan's
  dollar ceiling bounds the spend either way.

Binding is structural rather than a second statement somebody can forget: `account_key_scope`
restores the previous value on every path out, including an exception. `asyncio` copies the
context into each task, so a key left bound is not merely stale — it is the previous
customer's, in the process that serves the next one.

Ten planted defects, ten caught. A third broad `except` was written and then **deleted**
rather than ratcheted: `bind_account_key` wrapped a function documented and tested never to
raise, so its handler could only have caught an ImportError — a suppression that suppresses
nothing, which is the answer that ratchet exists to provoke.

### Changed — the ceiling is denominated in what the tier actually sells

Board row 1b; `docs/adr/0004-cost-denominated-spend-ceiling.md`, which amends ADR-0003.
Ships with DATA-06, which is its precondition rather than a rider.

Every tier sells dollars — `base` includes $30 of LLM credit a month, `scale` $90, `team`
$150 — and that promise reached the gate only after a division:
`promised_usd / BLENDED_USD_PER_MILLION_TOKENS`, with the constant at **$0.25/M against
the $0.1145/M actually measured on production**. The 2.2× is not caution; it is the cost
of the wrong unit, and ADR-0003 said so plainly: `agent_llm_model` is a per-project field
the customer sets, so the customer picks the price per token and no token figure can bound
dollars. Both calibrations are wrong in their own direction — on the priciest stream
`base` caps at 16.2M tokens against a real account's **16 464 277 tokens in 30 days**, a
bound below observed use for the workload `base` is sold for; on the blend the worst case
is ~$221 against a $199 subscription.

What changed is the input: `token_usage.estimated_cost_usd` has carried a value on **every
row since 2026-09-04** (#285). The 44% NULL rate that disqualified it is entirely older
rows.

**Dollars are the gate now; tokens are the backstop behind them.** `plans` gains
`daily_cost_limit_usd` and `monthly_cost_limit_usd`, set straight from
`PROMISED_CREDIT_USD` — no blend, no division, no margin — so `base` refuses at $30
because $30 is what it sells. `check_budget` refuses on the dollar ceiling first, since
that is the one the customer was sold. The token ceilings stay for the case where cost
accounting itself breaks: deleting them would turn an unreachable price table into *no*
gate rather than a looser one, which is why `BLENDED_USD_PER_MILLION_TOKENS` survives —
its margin is the backstop's slack now, not the enforcement.

**A row nobody could price is charged, not forgiven.** `_estimate_cost` returns `None`
when the model is absent from the live OpenRouter catalogue — a native OpenAI/Anthropic
model, or one withdrawn since. Charging zero would be DATA-01's shape on a new column: a
figure computed from an absence, on the number that decides whether to refuse. Those
tokens are priced at `UNPRICED_USD_PER_MILLION_TOKENS = 1.85`, and
`/api/billing/subscription` reports how much of the spend was estimated rather than
measured, so "the gate is guessing" is visible.

**The two constants point in opposite directions on purpose.** For a *ceiling* the blend
was right and the worst case wrong, because the ceiling applies to every token and cheap
indexing tokens dominate the count. For a *fallback on one unpriceable row* the reverse
holds: under-counting is a door — an account routing everything through an unpriced model
would escape entirely — and an unpriced model is usually the expensive native kind.

### Fixed — money stopped being a float, and a reconcile that would have written for ever

DATA-06. `plans.price_usd_month`, `token_usage.estimated_cost_usd` and
`request_traces.estimated_cost_usd` are `Numeric`. This ships with row 1b because that
change turns `sum(estimated_cost_usd)` from a report into a **gate**, and summing
thousands of IEEE-754 doubles is order-dependent: the same month's spend can differ in the
last digits between two calls that see the rows in a different plan order.
`app/models/llm_credit.py` has stated the rule for the codebase since it was written.

The non-obvious consequence, closed in the same change: a `Numeric` column returns
`Decimal`, and `plan_catalogue_reconcile` compares every declared field against the stored
one. `Decimal("10.0000") == 10.0` is True, so every price the ladder holds today happens to
survive a plain `!=` — but `Decimal("199.9900") == 199.99` is **False**, and the first tier
priced with real cents would make the reconcile rewrite the whole catalogue on every boot
of every dyno, silently and for ever. A reconcile that always writes is not idempotent. The
comparison is `Decimal` on both sides now, and a test exercises the $199.99 case rather
than reasoning about it.

Migration `c5d6e7f8a2b3` adds the columns and changes the types; it seeds **no values**,
because `plan_catalogue_reconcile` owns the ladder and a migration that writes prices is
the two-writer shape DATA-01 already cost us. Verified by running every migration from an
empty schema against PostgreSQL 17: five money columns land as `numeric`, the model↔schema
comparison reports **0 divergences**, and downgrade→upgrade round-trips clean.

Nine planted defects, nine caught.

### Fixed — the four the ops row carried, and they share a subject

Board row 11b; OPS-03, OPS-10, OPS-15, OPS-16. PR #347 closed five of nine and named
these four as carried. They belong together: each is a claim the system makes with
nothing behind it, about the process nobody watches.

**Every counter the worker emitted died with it (OPS-03).** `MetricsCollector` is a
process-wide singleton, the `Procfile`'s `worker` line runs `arq` rather than uvicorn,
and `/api/metrics/prometheus` renders the `web` process's collector. So
`indexing_runs_total`, `indexing_run_duration_seconds`,
`daily_sync_budget_near_ceiling_total` and `db_index_sample_budget_exhausted_total`
accumulated in the worker's heap and were **absent** from that page — not zero,
absent, because the name was never emitted in that process. A nightly sync that took
6 300 s of its 7 200 s ceiling fired `budget_warning()`, and the operator who went
looking found nothing at all.

`app/ops/metrics_store.py` gives them a shared home, and each decision is load-bearing:

- *Nothing on the hot path.* The collector is untouched; a process publishes by
  flushing on a 60 s loop, and `web` flushes on the read path so a reader is never
  shown a page missing what their own process just counted.
- *Deltas, not totals.* Two `web` dynos share a namespace, so a flush writing the
  cumulative total would have the second clobber the first. `HINCRBYFLOAT` of the
  delta sums across dynos and makes a repeated flush idempotent rather than doubling.
- *Namespaced by process type, not by boot.* Per-boot keys grow without bound;
  per-type keys are two, and a restart resetting that namespace is exactly what a
  Prometheus counter reset already looks like.
- *Optional.* With no Redis the endpoint renders the local collector — dev's
  behaviour, and the previous behaviour. An unreadable store falls back to the same
  rather than turning a Redis problem into "the product has no metrics".

**The reaper's requeue budget was half what it says (OPS-10).** `reap_once` runs the
`UPDATE … status='failed', error=REAP_ERROR, finished_at=now()`, flushes, and only
then calls `_requeue` — so `_requeue_attempts` counted the reap it was deciding about.
With `reaper_requeue_max_attempts = 2` the first reap saw 1 and requeued, the second
saw 2 and refused with *"the run is failing for its own reasons, not a restart"*. That
halving runs in the same direction as the 2026-09-09 incident, where an exhausted
budget was what refused a third rebuild. The log compounded it by printing
`attempts + 1`, announcing the first requeue as "attempt 2"; it now reads
"attempt 1 of 2".

**A Redis failure at boot demoted the process for its whole life (OPS-15).**
`init_task_queue` caught the connect exception, logged one WARNING, left
`_arq_pool = None`, and nothing retried — so `is_arq_active()` returned `False`
forever. On `web` that means `repos.py` takes the deliberate in-process branch and the
full repo index, measured above 1 GiB, runs inside the dyno serving user requests:
exactly what `allow_in_process=False` exists to forbid, and that guard covers only
enqueue-time failure with a **live** pool. In the worker the same failure silently
restored the state where the orphan sweep and the reaper's requeue return `None` —
the defect fixed on 2026-09-09, re-created by another door. `enqueue` now reconnects,
at most once per 30 s so a dead Redis is not a connect storm, and a deployment with no
`REDIS_URL` attempts nothing: fallback is a configuration, not a fault.

**An orphaned run was terminal without being finished (OPS-16).** The sweep set
`status` and `error` only, leaving a run whose duration `/sync-history` cannot compute
and whose failure has no kind. And unlike a reaped run it never reached `error_log` —
including the one whose re-enqueue returned `None`, which is the very failure the
sweep exists to surface, so `/api/logs` showed nothing. It now stamps `finished_at`
and `failure_kind` and catalogs with the step in the message, as the reaper does: the
marker alone collapses every orphaned run onto one line, and it was the step that made
the 2026-09-08 cause findable. A failed re-enqueue is catalogued `fatal`. `error` stays
exactly `ORPHAN_ERROR`, which `run_coordinator` and the reaper's budget compare
verbatim.

Fifteen planted defects, fifteen caught — after the guard for OPS-15 was rewritten,
because the first version cleared the backoff flag between attempts and a defect that
never retries passes that just as well. Time is advanced now instead.

### Security — a project `viewer` could write to the customer's database

P3 row 24; COR-06. Filed as UX polish; it is not.

The role ladder gates workspace mutations — a dashboard needs `editor`, a schedule
needs `owner` — and **no execution path distinguished a viewer from an owner for SQL
against the connected database**. On a connection with `is_read_only=False` a viewer
could save a note whose `sql_query` is `DELETE FROM orders WHERE 1=1` and execute it:
the guard there is `SafetyLevel.ALLOW_DML`, which blocks DDL and nothing else. Same
shape one route over, in `POST /api/batch/execute`. An owner who adds a contractor as
`viewer` to keep them read-only got neither, and the deletion was audited as an
ordinary `note.execute`.

`MembershipService.require_write_role` is the gate, asked once per execution route
after the connection is resolved — the role that is needed cannot be known before
then. **On a read-only connection `viewer` still suffices**: running a SELECT is what
the role is for, and the engine already refuses a write there, so the role is not the
layer that has to. Bounded in practice by connections being read-only by default
(vision §7), which is why this is a fix rather than an advisory.

The guards are behavioural — a real viewer, a real writable connection, a real
`DELETE` over HTTP — because the first draft asserted the string `"viewer"` was absent
from the route body, which any rename satisfies without moving the gate. A discovery
sweep over `app/api/routes/` fails on any route that builds a `SafetyGuard` or
enqueues `run_batch` without asking for a role above viewer, so a new execution route
joins the check by existing.

### Fixed — six surfaces that stated something they did not know

FE-04, FE-06, FE-07, FE-09, FE-10, FE-11, COR-04, COR-05, COR-08.

**One shape runs through four of them**: a fetch fails, the catch clears the data and
raises a toast, and the render reaches the branch written for *there is nothing here*
— so a failure is published as a positive claim about the account. The toast carrying
the real reason dismisses itself after ten seconds; the false sentence does not.

- **A dashboard that failed to load said it did not exist** (FE-04). A network
  failure, a 500, a 504 and a genuine 404 all produced the same permanent screen,
  with no Retry on it. `classifyLoadFailure` now separates 404 — a fact about the
  account — from everything else, which is a fact about this moment, and the
  unavailable state keeps the reason and offers Try again.
- **A saved-queries panel whose fetch failed said "No saved queries yet"** (FE-07),
  complete with the hint explaining how to save a first one, over forty queries that
  still existed. `notes-store` carries `loadError`; the panel has a third state.
- **A background task whose completion event was missed spun forever** (FE-06). The
  only transition to terminal was an SSE `pipeline_end`, so a reconnect landing after
  the run finished left a pill spinning with an elapsed counter climbing past the real
  run and a Cancel button for a run that had ended — only a reload cleared it.
  `reconcileFromActive` now reads an *absence* from the authoritative list as an
  ending, after a 30-second grace window that lets an optimistic insert be legitimately
  missing. It records `failed` with "outcome unknown" rather than `completed`, because
  the outcome arrived on a channel nobody was listening to. Separately, a task one
  click old read **"✓ 1 done"**: the pill counted `running` and `failed` and let
  `queued` fall into the final `else`. The arithmetic now lives in `summarizeTasks`,
  so the test measures the shipped decision instead of a copy of it.
- **The chat scrolled itself once per streamed token** (FE-09), with
  `behavior: "smooth"` named in JavaScript, where the `prefers-reduced-motion` block in
  `globals.css` cannot reach it — that block zeroes the `--dur-*` properties and
  declares no `scroll-behavior` at all. A reader scrolling up to re-read the previous
  answer's SQL was yanked back on every chunk. The scroll is now instant while
  streaming, instant under reduced motion, and skipped entirely when the reader is not
  already following the output.
- **The MCP token list painted two states in raw Tailwind palette hexes** (FE-10).
  They compiled — `globals.css` uses `@theme inline` and never resets `--color-*` —
  so nothing failed; they were simply the same mid-emerald and mid-rose in both twins
  the pack ships. Now `text-success` and `text-error`; no raw palette class remains in
  `components/`.
- **The readiness cache recorded when it was checked and nothing read it** (FE-11).
  Once `ready: true` was recorded, the gate never re-appeared for the life of the
  document, and invalidation was entirely event-driven — so a connection deleted in
  another tab arrived by no event and the chat presented itself as ready to query a
  source that no longer existed. `checkedAt` now bounds the cache at five minutes. The
  TTL does not replace the events; it bounds how long a missed one can lie.

**The context meter could not move with the conversation** (COR-04).
`/api/chat/estimate` took no session, reported `max_history_tokens` unconditionally as
"History remaining", and computed utilization from the size of the schema, rules and
learnings — none of which change while a conversation runs. So a bar the UI paints red
above 80% read the same number on a user's thousandth message as on their first, and
`rotation_imminent` shared no variable with the trigger: `chat.py` compares stored
history against `max_context_tokens * session_rotation_threshold_pct / 100`, while the
meter used `max_history_tokens` — 2 500 against 32 000, not even the same constant. The
arithmetic now lives in `app/core/session_rotation.py` and **both** the trigger and the
meter call it, because a meter that merely matches the trigger is one refactor from
lying again. Without a `session_id` the response says `history_measured: false` rather
than reporting a constant as a reading.

**Degraded answers arrived in English** (COR-05). `README.md` promises the
multilingual rule at "step-limit/emergency synthesis", and the rule is a prompt
instruction — so it holds wherever an LLM writes the text. The step-limit and
wall-clock fallbacks, the pipeline stage-failure answer and the context-overflow note
bypass synthesis entirely and were hardcoded English joined in Python. A Russian
question that hit the 20-step budget was answered *"I reached the maximum number of
analysis steps."* — the moment comprehension matters most, in a product whose
degradation honesty is a §7 invariant. `app/agents/localize.py` translates the static
text with one short call, and **can only ever return the original**: no router, a
refused budget, a timeout or an implausible answer all yield the English text
unchanged, because a localiser that can raise would turn a degraded answer into no
answer. A catalogue was rejected deliberately — it needs a language detector, and
"Cyrillic means Russian" is wrong for Ukrainian, Bulgarian and Serbian; an answer
confidently written in the wrong language is worse than one in English. *Not covered:*
`staleness_warning`, which is a separate banner and would cost a second call on a path
that has already exhausted its budget.

**The workflow tracker's bounds were dead code on the process that serves users**
(COR-08). `broadcast_external` — the path every worker workflow takes to reach the web
dyno — wrote `_workflow_owners` and `_ended_workflows` with no cap, and those caps are
applied only in `begin()`/`end()`, which the web dyno never calls for a worker
workflow. Each map now has exactly one writer. Separately, an `_active_workflows` entry
was removed only by a matching `pipeline_end`: drop that one Redis message — a worker
SIGKILL mid-publish, a Redis blip — and `/api/tasks/active` reported the workflow
running for ever, to every member of the project. Entries older than the longest job
budget are now expired, and the ceiling is **derived from the job budgets** rather than
hardcoded, so raising one moves it instead of leaving a stale constant behind.

### Fixed — six documents that described a product other than the one that ships

P3 row 23; BIZ-08, BIZ-10, API-13, ANA-08, ANA-09 and OPS-12.

**An answer could go out with real rows and a null query.** The comment above the
back-fill says `results`, `explanation` and `query` must stay consistent and back-fills
two of them; `query` stayed `None`, `chat.py` persisted it that way, and neither the
response nor the stored message could show the SQL the landing page promises is always
shown.

**`vision.md` §8 denied storing production data.** The product stores up to
`CHAT_RAW_RESULT_ROW_CAP` rows (500) of the result behind each answer, in that message's
metadata, and per-column value samples in the database index — which is how the agent
knows `status` holds `'shipped'` rather than `3`. The Terms and Privacy pages disclose
both; §8, the document described as load-bearing, did not, so two of the product's own
promise documents contradicted each other about the same behaviour. Both carve-outs are
named now, with what bounds them.

**The rate-limiting paragraph named five throttled endpoints as unthrottled**, stated a
route count seven low, and gave the billing paths without the router's own `/billing`
prefix. Measured from the tree: **128 mutating routes, 125 carrying `@limiter.limit`,
3 without** — and each of the three now says *why*, which is the part a count cannot
carry. A test compares the stated figures against the tree.

**Two required-field lists validated the same service-account JSON.** The credential
store accepted a key missing `token_uri`; the adapter that uses it refuses one. The
store is the layer that can answer 422 while the user still has the file open — so its
refusal arrived hours later, as a `_connect` sentinel row nobody is watching. One list
now, imported rather than restated.

**The runbook documented a `_connect` bug the code does not have**, telling operators to
expect the sentinel as a sixth row in `reports[]` while `connection_service` subtracts it
explicitly. A runbook describing a defect that is not there sends the reader looking for
it, and teaches them the document is not to be trusted about the things that are.

**And `config.py` asserted that 21 600 stays below 7 200**, citing a test whose own
docstring explains that this invariant was deliberately removed because tying the two
ceilings capped the manual path below what a full rebuild needs — the exact error that
test file exists to stop anybody repeating.

### Fixed — the UX base is three documents and only one of them was checked

P3 row 22; TEST-08, TEST-12, TEST-14 and BIZ-14.

**`screens.md` and `flows.md` had no guards at all.** They were added on 2026-09-07,
carry 26 path references between them, and had no body/index pairing test, no
path-existence test and no status test — while `scenarios.md` has had all three since it
was written. SCR-01's Coverage named `ConnectionsPanel.tsx`, a component `scenarios.md`
states in prose was deleted: the two halves of the base disagreeing about the same file,
with nothing comparing them. Every check now iterates the three documents, so a fourth
is covered by adding one line rather than by remembering to copy four tests.

**166 `file:line` citations were unchecked.** `_PATH_RE` captures the path token and
stops before the `:1511-1523`, so the line anchors were never parsed — and the scenario
guard's own re-audit record says the citations are precisely what decays: three batches
of five scenarios found **15 of 15 behaviourally correct and 22 stale citations**. One
reference already pointed at line 749 of a 651-line file.

**`CLAUDE.md` stated a scenario tally the document itself contradicted** — 151 / 128 /
23 against a generated block counting 153 / 141 / 12 — with nothing comparing the two.
That is the same shape as a board quoting a tally that has moved, one document over.

**A suffixed id was credited to a different scenario.** The row parser was widened to
accept `SCN-101a` after that row was found invisible to every count; `anchored_ids()`
two functions below still ran `git grep -oE "SCN-[0-9]+"`, which captures `SCN-101a` as
`SCN-101` — so the anchor was attributed to a **different scenario** while the suffixed
one reported none, and `audit_backlog` never listed it at all. The id shape is written
once now and used in all five places, in both regex dialects the script needs.

The suffix fix is visible as a measurement: the generated block's *Referenced from code
or tests* figure moved from **33 of 153 to 37** — four anchors that were being credited
to the wrong scenario, now credited to the right one.

**And SCN-052 contradicted itself while stamped `implemented / PASS`.** Its Expected
result promised the `WrongDataModal` investigation flow; its own `Errors & recovery`
note said thumbs-down sends a canned prompt instead. A reader taking the Expected result
as the contract got the opposite of what ships. Every cited line number was 40–55 lines
adrift, and the scenario documented neither of the two effects that actually carry the
invariant — the `exposed_learning_ids` rollback and the parallel `validate-data` write.
All three are fixed, and what is *not* built now has its own line rather than being
folded into the note about errors.

### Fixed — nine gates that reported a check they were not performing

P3 row 21; TEST-03, TEST-04, TEST-05, TEST-06, TEST-07, TEST-09, TEST-10, TEST-11,
TEST-13. A green gate nobody has watched fail is not evidence, and every one of these
was green over the thing it was written to catch.

**`DEPRECATED` was a coverage pragma.** `exclude_lines` entries are regexes matched
against source lines, and a match on a clause header removes the **whole block** from
both the numerator and the denominator. The other four entries are explicit coverage
directives; this one is an ordinary English word a developer writes as documentation —
so `# DEPRECATED: use foo() instead` above a function deleted it from the gate, with no
way to know.

**The guard proving "a coverage gate exists in CI" was satisfied by a comment.** It ran
`re.findall` over the raw workflow text while its sibling parsed the same file with
`yaml.safe_load`. And **the guard keeping one number consistent** matched exactly two
phrasings, never opened `CONTRIBUTING.md`, and missed a third statement inside the very
file it reads — so the defect its own docstring describes was present, there, while it
was green: `CONTRIBUTING.md` and two lines of `CLAUDE.md` said 72% for a fortnight after
the gate moved to 80.

**Six smoke tests documented as running "at server boot / in CI" were run by neither.**
CI ran three explicit path lists and none included them; the `Procfile` runs alembic and
uvicorn. Only `make smoke` reached them, which is to say only when somebody remembered.
They are a CI step now, and a test names every suite CI invokes — so deleting the
integration step would no longer be invisible either.

**A test named `test_they_are_below_what_the_real_retriever_measures`** took the `bm25`
fixture, built a full index, never used it, and asserted only that four thresholds were
numbers in `(0, 1]` — which is true of `0.0001`, the "one far below it catches nothing"
half of its own docstring. It measures now, and bounds the headroom from both sides.

**Three guards grepped a module's source for a literal string**, so the token satisfied
them from a comment and a behaviour-preserving rename turned them red. Each is now read
from the AST or from a value: the layer gate's actual condition, both retriever legs
handed to `to_thread`, and the vector pool's size compared against the config helper
that duplicates it on purpose.

**The contrast test hardcoded the alphas it exists to measure.** Its `parse()` throws on
`rgba(...)` and `rgb(from … / α)` — which is how `--ink-2` and `--muted` are declared —
so a file whose premise is *"contrast, computed from the token layer rather than
asserted about it"* measured a composition the stylesheet no longer had to agree with.
It reads the alpha from the last declaration now, the one the cascade takes.

**And two more.** Two module-level `skipif` guards left over from a dependency that
shipped turned "the thing this file tests was deleted" into a silent skip, which CI
prints as a dot. And `importlib.reload(app.main)` rebound `app.main.app` to a new
FastAPI instance while six modules held the original — with the restore reload sitting
*after* the assertion, so one failure left the module swapped for every later test in
the session. The mount decision is a function now; nothing reloads anything.

### Security — one webhook secret authorised every tenant's project, and five more drifts

P2 row 20; AUTH-04, AUTH-05, AUTH-06, AUTH-07, AUTH-08 and BIZ-07.

**A git webhook proved the wrong thing.** `POST /api/repos/{project_id}/webhook` HMACed
the body against one process-wide `GIT_WEBHOOK_SECRET`, and nothing bound that secret to
the project id in the path — so a valid signature proved *"someone holds the deployment's
secret"* and never *"someone controls this project's repository"*. Every tenant who wired
a webhook had to be given the same string, and could then sign a body for anybody else's
project id and drive their memory-constrained worker into `generate_docs`, on demand and
repeatedly. The endpoint also answered three distinguishable ways — a 404 for an unknown
id, a different 404 for an unindexed one, a 401 for a bad signature — so it enumerated
which project ids exist and which have a repository, to an unauthenticated caller.

Each repository now carries its own secret, Fernet-encrypted like every other secret in
the schema, minted by `POST /api/repos/repositories/{repo_id}/webhook-secret` and shown
once. **There is deliberately no fallback to the global secret**: a fallback would keep
the hole open for exactly the projects that have not been migrated, which is all of them
on the day this ships, and nothing would ever close it. A repository with no secret
refuses every webhook, and refuses it with the same 401 the bad signature gets.

**Operator action:** existing webhooks stop working until their owner mints a secret and
pastes it into the provider. That is the migration, and it is deliberate — the previous
credential authorised more than its holder was entitled to.

**Every MCP agent call took the concurrency slot twice.** Once at dispatch
(`limited=True`) and once inside the tool body, and `AgentLimiter.acquire` is a counter
rather than a re-entrant lock — it increments `_concurrent` *and* appends to the hourly
window on every call. Two parallel MCP queries therefore took three of three slots and
the second was refused with a message naming a limit it had not reached; the same client
was cut off after **50** calls against a configured ceiling of 100. Both F-MCP-02
comments claim to be adding the gate for the first time, in two places, which is why
neither author could see it.

**And four smaller ones.** `execute_raw_query` handed the raw connector exception to the
MCP client, bypassing the scrubber every sibling path uses — and wrote no audit row, the
one query path that did not, against an invariant that says every answer is traceable and
on the path that runs caller-supplied SQL. `get_accessible_projects` was a third,
**member-only** reader of a rule whose own docstring calls itself the single source of
truth and states it as *owns OR is a member of*, so an owner whose member row is missing
was refused there and admitted by the other four. And `update_member_role` wrote the role
without validating it: the F-PROJ-07 guard reached one of the two writers, and a stored
typo ranks 0 — it locks the member out of everything, silently.

### Fixed — six ways the orchestrator's bookkeeping disagreed with the run it describes

P2 row 19; ORCH-01, ORCH-03, ORCH-05, ORCH-07, ORCH-10, ORCH-11.

**A shipped capability was unreachable on the pipeline path.**
`query_analytics_source` is in the planner's prompt, in its explicit CROSS-SOURCE
RECIPE, and in the executor's dispatch — and it was not in the plan validator's tool
set. `_CREATE_PLAN_TOOL`'s enum is literally `list(_VALID_TOOLS)`, so the schema did not
even offer the name to the model, and a plan that followed the prose was rejected twice:
once for the tool, once for "at least one data-retrieval stage". `plan()` then fell back
to a one-stage `query_database`, which tripped the trivial-plan bounce into the flat
loop — so "compare GA4 sessions with signups per day" silently dropped the analytics
half after paying for two planner LLM calls. Both sides were already tested; nothing
tested the seam, and a test now walks the executor's dispatch against the validator's
set.

**A rejected layer was seeded straight into the next plan.** `_process_one_stage` commits
each result into `stage_ctx` *before* the cross-item gate runs on the finished batch, and
the gate never changes their status — so the replan copied in exactly the siblings it had
refused, the new plan was free to depend on them, and they were never re-run.
`layer_checker.py` states the requirement it violated verbatim: *"the convergence must
depend on this verdict rather than on the branches, or the gate has a bypass and the
shape is decoration."* A quality gate that reports a rejection and is then overruled by
the recovery path is worse than no gate, because the SSE event told the operator it
fired.

**Two per-workflow caches were never swept.** The sweep enumerated stale ids from
`_wf_enriched`, which only `process_data` ever writes — so a workflow that ran
`query_database` and nothing else, which is most of them, was unreachable by it, and its
`_wf_sql_results` entry pinned a full row set for the life of the dyno on the
memory-constrained process. One clock per workflow now, stamped where every workflow
passes.

**The flat-loop fallback overwrote the router's real verdict**, in the exact field
`#267` existed to make honest after 222 production traces of 222 read `"unknown"`.
`_fallback_to_unified` re-enters `run()` with `_skip_complexity`, which synthesises
`route="explore", complexity="moderate"` — and its own docstring claims the original
complexity is preserved. Nothing preserved it, so every pipeline→flat-loop bounce was
mis-attributed and *"how often does the pipeline bounce, and on what?"* was unanswerable
from history.

**A resumed stage's prompt claimed five thousand rows beside ten.** `from_summary_dict`
restores at most ten rows while keeping the original `row_count` and marking the result
truncated; the prompt builder never read the flag. The `process_data` path was protected
all along — `derive_result` carries `truncated` and `_aggregate_data` prefixes PARTIAL
DATA — and the LLM path had no such guard.

**And a dropped connection re-ran the identical statement.** "Not a query defect" holds
for a `SELECT` and `error_types.py` says so in those words; it does not hold for a
statement that may have committed before the socket closed — MySQL's `Lost connection`
arrives *after* the server has done the work. `UPDATE … SET n = n + 1` ran twice and
nobody was told. The SSH reconnect path settled this already (F-SSH-07) with the same
primitive, and the check now degrades towards refusing: an unknown connection means the
caller could not say, and the repeat is the irreversible half of the choice.

### Fixed — the database the migrations build was not the one the models describe

P2 row 18; DATA-02, DATA-03, DATA-04, DATA-05, DATA-07, DATA-08, DATA-09, DATA-11.

The tests build their schema with `Base.metadata.create_all`; production builds it with
Alembic. Where those two disagree, every test in the suite exercises a database that
does not exist — and the divergence is invisible from either side.

**Eighty-one columns were `NOT NULL` in the model and nullable in the migrated schema.**
`Mapped[str]` without `| None` makes SQLAlchemy infer `nullable=False` and the models
rely on that inference throughout; the migrations that created those tables passed
`server_default=…` and no `nullable=False`. A 2026-03 hardening pass closed eighteen
tables and stopped.

The models are the authority here, because they are what the application is written
against, what `create_all` builds, and what `autogenerate` compares to — three readers
of four. And the column list is **derived from `Base.metadata`, never written down**:
eighty-one entries across nineteen tables is a list that is stale the day it is typed,
and the next table added would quietly rejoin the divergence. Verified end to end
against a real PostgreSQL 17: the sweep tightened **81 columns** — the audit's own
figure, arrived at independently — and a model-versus-`information_schema` comparison
then reported **0 divergences**.

A column with no safe answer to "what does an existing NULL become" is skipped and
logged by name rather than filled with an invented value, and a fill that actually
touches rows logs at WARNING with the count: on a column that has carried a server
default since it was created the honest expectation is zero.

**Seven more, each small and each a different kind of wrong.** `audit_logs` was missing
from `app/models/__init__.py`, so the table was absent from the metadata Alembic reads —
the next autogenerated revision would have emitted `drop_table("audit_logs")`, for the
table the security work added to make sensitive auth actions durable.
`ix_code_graph_symbols_cluster` existed in a migration and in no model, so it was absent
from every `create_all` schema. `db_index.row_count` was a 32-bit `Integer` fed from
`reltuples::bigint` and ClickHouse `UInt64`, which the connectors deliberately widen on
the way in with nothing clamping between. `mcp_api_keys.token_hash` carried two btree
indexes, and the object named `ix_mcp_api_keys_token_hash` meant different things in the
two schemas. `uq_error_log_project_sig` was a unique index over a nullable column, and
both engines treat NULLs as distinct — so the dedup rule imposed nothing at all on
system-scoped errors, which is most of them; it coalesces now, as
`uq_indexing_runs_active_one` already did one table over, and the read-then-write that
feeds it catches `IntegrityError` instead of turning a race into a 500 while recording
an error. The `doc_embeddings` expression index covered `source_path` while the delete
path filters `source_path OR path`, so PostgreSQL could not build a `BitmapOr`.

**And the schema had zero CHECK constraints**, while `indexing_runs.status` is the
predicate of the single-active-run guard: the partial unique index is scoped by a
literal list of three status strings, so a value outside the vocabulary escaped the
guard entirely while still reading as an active run to every Python caller.

### Fixed — every rate limit in the product was one counter shared by everybody

P2 row 17; API-05 and API-06.

**The key was the router's address, not the caller's.** `Limiter` was built with
slowapi's `get_remote_address`, which returns `request.client.host` verbatim; uvicorn
only rewrites that from `X-Forwarded-For` when the peer is in `forwarded_allow_ips`,
which defaults to `127.0.0.1`, and the container CMD passes neither `--proxy-headers`
nor a trusted list. Behind a platform router every request therefore presented the same
host — so `POST /api/auth/register` at `5/minute` meant the sixth registration attempt
*anywhere in the world* in a given minute was refused, and `/api/chat/ask` at
`20/minute` was a global twenty across the whole tenant base. The documented contract
("per IP") was true of neither the IP nor the user.

A limit now counts against the **authenticated user** where the request carries a
readable token — two colleagues behind one office NAT are two callers, and one person on
two networks is one — and otherwise against the caller's address, read from
`X-Forwarded-For` by counting `TRUSTED_PROXY_HOPS` entries in **from the right**.

Trusting the header outright is the other wrong answer, and the counted hop is the whole
difference: each proxy *appends* what it saw, so every entry to the left of the trusted
one is whatever the caller sent, and taking the right-most is what stops a client
minting an unlimited number of buckets by prepending addresses. `0` ignores the header
entirely and uses the peer address — correct for a direct-to-internet deployment, and
the safe direction: it can over-count a shared address, never under-count a forged one.

An unreadable token falls back to the address rather than to a constant, because
collapsing every anonymous caller onto one key is the defect this is removing and must
not return through the error path.

**And one status carried two incompatible bodies.** `API.md` states every error is
`{"detail": …}`; slowapi's handler emits `{"error": "Rate limit exceeded: 20 per 1
minute"}` with no `detail` key at all. Worse, the same 429 also carries token-budget
exhaustion — which resets with the billing period, not in a moment — and nothing on the
wire distinguished them, so the frontend discarded the body and told a user whose
monthly budget was spent to wait a moment. The limiter's 429 now speaks the documented
envelope with `error_type: "rate_limit"` and `is_retryable: true`; the budget 429s carry
`error_type: "token_budget"` and `is_retryable: false`; and the client shows the
backend's own prose — the one that names `/pricing` — for the kind that waiting cannot
fix.

### Fixed — five promises the product makes on a schedule and did not keep

P2 row 16; COR-01, COR-02, COR-03, COR-07 and BILL-09. Each is a feature that exists,
is sold, and quietly did something other than what its own interface said.

**"Every day at 9 AM" meant 9 AM UTC.** Every cron evaluation in `SchedulerService`
ran against `datetime.now(UTC)`, while the creation UI offers presets labelled in bare
wall-clock time and renders stored crons back as "Daily at 9:00" with no qualifier. The
product's *other* two schedulers deliberately share `daily_knowledge_sync_timezone` "so
both agree what 3 a.m. means" — user-facing scheduled queries were the one scheduler
that ignored it, so a user in UTC+3 got their morning revenue check at noon, every day.
The expression is now evaluated in that same timezone and converted back to UTC, which
is what `next_run_at` has always meant.

**`notification_channels` was accepted, validated, stored, returned and read by
nothing.** When an alert fired, the only artifact was a `Notification` row behind the
bell icon — an alerting feature that can only alert people already looking at the
product — while two code comments asserted a mail delivery that did not exist and the
`EmailService` it needed sat in the repository, in use for invites. Alerts now reach
`email:<address>` channels, **and only addresses belonging to project members**: without
that restriction a stored field on a customer-controlled row would mail arbitrary
addresses on a schedule, which is a spam relay with this product's sending domain behind
it. An unsupported channel is refused when the schedule is saved rather than ignored at
03:00.

**Alerts were evaluated against a truncated head built for storage.** The loop handed
the evaluator `rows[:500]`; run-now re-cut to 50 *before* evaluating whenever the summary
exceeded 1 MB. So the same query alerted differently depending on how wide its rows were,
and `pct_change` — defined as "compare the latest two periods" — compared rows 499↔500 of
the head once a daily series passed about seventeen months, while every run read
`success`. The alert pass now sees every row the query returned; only storage is bounded,
and both paths take their caps from one place so they cannot drift again.

**Nothing pruned notifications or run history, and the loop's payload was uncapped**
where the identical run-now path bounded it at 1 MB — into *two* tables. A `* * * * *`
schedule with an always-true condition wrote 1 440 notifications and 1 440 run rows a day,
for ever. The maintenance pass already pruned three other journals in the same function,
so retention had been considered and these two were missed;
`UNATTENDED_HISTORY_RETENTION_DAYS` (90) closes it.

**And seats were priced, published on the pricing page, carried through entitlements, and
compared to nothing.** Nine references — one column, one API projection, one dataclass
field, four catalogue literals — and zero comparisons, so a `base` customer paying for
five seats could accept two hundred members. `seat_limit` is shaped exactly like
`index_quota_bytes` and degrades **open**: a billing outage must not stop a team adding a
colleague they are already paying for. The cap is the project *owner's*, because the plan
is theirs, and it is checked only on the branch that adds a member — a role change on an
existing member must not be refused because the project is already at its cap.

### Fixed — the lexical leg was rebuilt per question, and then never rebuilt at all

P2 row 15; RET-05 and RET-06. Opposite halves of one seam: the process paying for the
corpus paid for it over and over, and the copy it paid for could never change.

**Every ContextPack request built a fresh catalog service.** The snapshot cache is an
*instance* attribute on `BM25Index`, and `build_context_pack` created a
`KnowledgeCatalogService` as a local variable — so each question constructed a new
service, a new `HybridRetriever`, a new `BM25Index` with an empty cache, and gunzipped
and re-indexed the whole corpus. Measured at production shape (31 392 chunks from 763
documents): **2.23 s and about 245 MiB of RSS per question**, on the process type this
deployment has repeatedly had SIGKILLed for memory. The two long-lived retrievers —
`ContextLoader`'s own and `KnowledgeAgent`'s — have always cached; this third path
never did, and it now shares one catalog for the life of the process.

**And that corpus was frozen at the first read after boot.** `web` and `worker` are
separate Heroku process types with separate filesystems. Every writer of a snapshot runs
in the worker; the start-up reconcile on web rebuilds *missing* snapshots only, on
purpose; and the in-process cache had no invalidation and no TTL. So after the nightly
re-index, a question about a file added that night fused a current dense hit against a
lexical corpus that had never seen it — and a file deleted that night still returned a
BM25 hit whose `doc_id` no longer existed in the vector store. `query_with_reason`
reported `"ok"` throughout: staleness had no name in the vocabulary at all.

Three things changed. The cache now carries the file's `(mtime, size)` and re-reads when
they move — one `stat` per load, and enough on its own for any process whose file gets
rewritten. Snapshots carry a **corpus fingerprint** (document count and newest
`updated_at`) beside the commit sha, because the sha alone cannot say the corpus moved: a
nightly re-index regenerates documents without the repository head changing, and the
reconcile writes `"unknown"` when no indexed commit is recorded. And
`reconcile_local_bm25(refresh_stale=True)` runs on a loop
(`BM25_REFRESH_INTERVAL_SECONDS`, 900) that rebuilds on a fingerprint mismatch — two
aggregates per project per pass, no document body read.

The boot pass stays missing-only, and the reasoning in its docstring still holds: it is
about the commit sha, which a process with no clone cannot verify. A corpus fingerprint
is a different claim, and one this process can make for itself — it is two aggregates
over the very rows the snapshot is derived from.

`MISS_STALE_CORPUS` is the name the condition did not have. It is counted where it is
found, by the refresher: a per-question check would cost a database round trip on the
chat path to learn something that changes once a night.

### Fixed — three ways one request could take the whole web process with it

P2 row 14; API-04, API-09, API-11. One shape in all three: work whose size the caller
chooses, done where it blocks everybody else.

**An ordinary export blocked the event loop for about a hundred seconds.** `export_xlsx`
is synchronous Python called straight from an `async def` handler, and the F-VIZ-04
formula-injection defence added `for cell in ws[ws.max_row]` after every `ws.append` —
which reaches `Worksheet.max_column`, which walks every cell written so far. Writing a
sheet was therefore quadratic in its rows: 3 000×20 measured 5.67 s against 0.09 s for
the appends alone, and a 10 000-row export took **102 s** — on a schema that permits
50 000 and a rate limit that allows twenty a minute. The row index is passed in now
instead of read back off the sheet (10 000 rows: **2.4 s**), and all three exporters run
in a threadpool. That second half matters on its own: this repository has already paid
for a CPU-bound stretch starving the heartbeat coroutine, at `graph_build`.

**Pagination that bounded the response body and nothing else.** Six endpoints declared
`limit`/`offset`, ran an unbounded `SELECT` and sliced the Python list.
`GET /api/repos/{id}/docs?limit=1` loaded all 763 `KnowledgeDoc` rows — `content` is
`Text` and holds the generated prose — to return one object of five scalar fields. The
bounds reach SQL now, and they are optional on the service methods because the indexing
pipeline genuinely wants every row.

**An unbounded batch, run on the process that serves HTTP.** `note_ids` has been capped
at 100 and `sql` at 50 000 characters since the schema was written, so the bounds were
placed deliberately — `queries` had none, leaving the 10 MB body limit as the only
ceiling, and ~150 000 minimal items was an accepted request. It also ran as an in-process
`asyncio` task even with Redis configured, alone among the product's heavy operations: no
run row, no heartbeat, no cancel route, no `/api/runs` entry. It goes to the worker now,
and a failed enqueue marks the batch failed and answers 503 rather than "pending".

### Fixed — a stream that held what it had stopped using, and five failures the interface misread

P1 row 13; API-01/02 and FE-01/02/03/05/08.

**A routine 429 wedged a chat session for an hour.** `/ask/stream` entered the
per-session lock by hand and the matching release lived only in the streaming
generator's `finally`, created some seven hundred lines later. Three calls could raise
in between; the author guarded exactly one, and that guard's own comment named the
consequence — *"otherwise the session is wedged 'busy'"*. The agent limiter's 429 — the
expected outcome when three streams are already running — sat outside it, and the lock
then survived until its `TTLCache` entry expired, answering `409 "currently processing
another request"` on a session where nothing was processing. Everything between taking
the lock and handing it to the generator now runs under one release path.

**A streaming response pinned its database connection for the whole stream.** FastAPI
closes a yield dependency's exit stack only after the response is sent, and for a
`StreamingResponse` that means after the generator finishes. Both streaming routes run a
bare `SELECT` first, which autobegins a transaction and checks a connection out of the
pool — so `/api/chat/ask/stream` sat idle-in-transaction for up to 360 s, and
`/api/workflows/events`, whose loop was `while True` with no rate limit, held one for as
long as a browser tab stayed open. Against a pooler this deployment's own notes record as
saturated at 14 of 15 at rest, four tabs is the difference between no headroom and
`FATAL: (EMAXCONNSESSION)`. Both commit before streaming, and `SSE_MAX_STREAM_SECONDS`
(3600) bounds the SSE connection — an `EventSource` reconnects by itself.

**`abort(reason)` with a string rejects with that string**, not with a `DOMException`,
so both catch blocks written for it — one in the HTTP client, one in the chat stream —
have never run. In the client that turned a 60-second timeout into a three-minute one:
the timeout fell through to the retry path, so one GET became three requests and ~182 s
of waiting, tripling load on a backend that had just shown it could not answer. In the
stream it meant a two-minute stall was reported as *"An unexpected error occurred"*
instead of *"The response timed out"* — the one message that tells a user retrying is
reasonable. Both abort with no reason and branch on a flag.

**A poll that landed after a navigation dragged the user back.** `poll()` closes over the
session id it started with; the effect's cleanup clears the interval but cannot cancel an
in-flight request, and nothing re-checked which session was active when it resolved.
`setActiveSession` also swaps the message list, so the whole panel changed underneath the
user and their sidebar click looked ignored.

**Any refresh failure signed the user out.** A bare `catch` treated a 502, a DNS blip and
a genuine 401 identically: the persisted session was deleted and `AuthGate` redirected to
`/login` with no message — and `/auth/*` is excluded from the session-expiry flash, so
nothing told them the session was fine and the server was not. The status was on the
error object all along, and `logout()` in the same file already discriminates on it.

**And a clarification question survived a reload while the way to answer it did not.**
`mapDtoToMessages` is the single function that rebuilds history for a reload, a session
switch and the background poll, and its `responseType` union stopped at `"error"` while
the backend has written nine kinds for as long as they have existed. The amber "Question"
chip came back and the answer card did not; "Continue analysis" restarted without the
state the backend had saved for it.

### Fixed — twelve places the analyzer described a run that did not happen

P1 row 12; ORCH-02/04/06/08/09 and ANA-01/02/03/04/07/11/12. None of these is a
crash. Every one of them publishes data — correctly fetched, correctly stored —
under a label that is false, which is the failure mode this product exists to
refuse.

**The collector's taxonomy had no class for "this request can never work."** A 404
became `AnalyticsEmpty`, whose own docstring says the period is *done* and is never
retried — so a deleted or mistyped GA4 property recorded every period as *collected,
and it was zero*, the connection badge read `ok`, and the agent answered over the
fabricated zero with "all 30 periods in this window have been collected, so the
values below are real measurements". A 400 became the bare `AnalyticsError`, which
the collector isolates per period and continues past — so a metric GA4 has retired
re-issued every period in the window, once a day, indefinitely.
`AnalyticsInvalidRequestError` now covers both and stops the report the way auth and
permission already did, and `AnalyticsEmpty` keeps its one honest meaning: a 2xx that
carried no rows.

**One property's failure discarded every other property's rows.** `fetch` accumulates
across `property_ids` and any raise propagated out of the whole loop, so a
multi-property connection with one dead property journalled the period `empty` —
permanently — while the healthy properties had real traffic. Each property is isolated
now; what survived is published with a degraded sentence naming what did not, and only
a period where *every* property failed raises.

**The request that legally spent the last quota token was destroyed.** GA4's
`QuotaStatus.remaining` is what is left *after* the request, so `remaining == 0`
describes the call that succeeded and emptied the bucket. The check ran inside the
retried attempt and raised before returning, so a complete page was thrown away and
two more doomed calls followed — at exactly the moment quota was scarcest. The bucket
is remembered instead and the *next* request is the one refused.

**A refetch overwrote but never deleted.** The tail refetch exists because vendors
revise, and GA4's revisions include removals — spam-filtered events, reattributed geo.
A dimension value that vanished from the fresh response kept counting into totals
published as real measurements. The sweep is scoped to the `(property, date)` pairs the
response actually covered, never the whole period: with per-property isolation a failed
property contributes no rows, and treating its absence as a removal would turn one
outage into data loss.

**A quiet day was reported as a truncation.** The journal's `error` column carries the
vendor's degraded sentence on an `ok` row and the `AnalyticsEmpty` text on an `empty`
one, and every reader keyed the truncation caveat on `status in DONE_STATUSES and
error`. So a day GA4 genuinely had nothing for was announced as *"the vendor truncated
this period … the values below are real, but lower than the true total"*, and the
health panel rendered the same string amber on a correct connection.

**A figure with no window behind it shipped bare.** Grounding is satisfied by
`list_reports()` or `coverage()`, neither of which returns a measurement — and with no
window open, the partial caveats are empty, the freshness lines short-circuit,
`pending_periods` is empty, and the validator's only numeric warning is keyed on
`pending`. Refusing was the obvious fix and is the wrong one, because both catalogue
tools have legitimate numeric answers; what was missing is the sentence saying which
kind of number this is.

**And the pipeline disagreed with the flat loop about zero.** `ResultValidation`
returns `requery` for a clean zero-row result, which the flat loop appends as a warning
and the pipeline mapped onto a non-retryable stage error — so *"how many refunds were
there in July?"* against a month with none burned both planner replans and returned a
failed pipeline. One gate, two opposite outcomes, decided by which path the router
happened to pick.

Three more of the same shape: both production call sites built `StageValidator()`
without a router, leaving one substring (`"no negative"`) as the entire business-rule
evaluator while every stage still published `{"passed": true}`; the resumed pipeline
ran with no freshness warning and no answer-quality gate, publishing as
`pipeline_complete` an answer the fresh path downgrades; `execute()` discarded the
synthesis' own degraded reason, so a failed final synthesis was sealed as a clean
completion whenever the plan ended in `analyze_results` — which the planner prompt
sanctions; and the truncation caveat and the answer gate read only the *last* stage
with rows, so a capped SQL stage followed by a fresh GA4 stage published the capped
total as complete.

### Fixed — the background process was the one nobody could see

P1 row 11, first seam; OPS-01, OPS-04, OPS-06, OPS-09, OPS-13. (OPS-03 — worker metrics
with no endpoint to read them — needs a shared store and follows separately.)

The worker is where this product does its expensive unattended work, and this repository's
own incident history names it as the recurring failure surface. It was also the process
with **no error reporting at all**: `init_sentry()` runs at import time of `app/main.py`,
which only the `web` dyno loads, so no exception from the repository index, the nightly sync
or analytics collection has ever reached Sentry. It now initialises in `worker.startup`,
alongside the **capability report**, which also ran only on web — in the process whose
capabilities decide whether indexing works at all.

**A claim that could not be evaluated is not a claim that passed.** The capability report
logged such a claim at DEBUG — invisible at production's INFO — and still printed "all
satisfied", in the module whose own docstring says silence must not read as a pass. It now
warns, names the claims, and refuses the clean summary when any could not be checked.

**Four maintenance jobs were gated behind uptime the platform does not grant.**
`_maintenance_loop` slept a full 24 h *before* its first tick, measured from process start,
with nothing persisted — and Heroku cycles dynos roughly daily. Billing reconcile, telemetry
retention, the analytics journal prune and insight decay therefore may never have run on
this deployment, and a job that never starts logs nothing at all. The schedule is anchored
on a `deploy_state` marker now, the same table the embedding and encryption reconciles use,
so a restart resumes it rather than restarting it.

**The BM25 reconcile blocked job pickup** while its own comment said it never does: it was
`await`ed inside `on_startup`, which arq completes before it polls. Detached.

**`run_db_index` inherited a whole-job ceiling identical to one of its own steps' budgets**
— 1800 s, exactly `db_index_fetch_samples_budget_seconds` — so arq could cancel the job
while that step was still inside its allowance and every later step had yet to run.
`DB_INDEX_JOB_TIMEOUT_SECONDS` (5400) is its own knob, shared with the code↔DB sync.

### Fixed — nine places reported the work they asked for, not the work that happened

P1 row 10; API-03, API-12, OPS-05, OPS-17, ANA-10.

`task_queue.enqueue` returns `None` on failure rather than raising, and with
`allow_in_process=False` — correctly set at every one of these sites, because the
alternative is a repository index running inside the web dyno — a Redis fault produces
exactly that. Its own docstring says the caller "should surface a retryable failure". Six
handlers discarded the return value and answered `202 {"status": "queued"}` over a run row
they had already set to `running`, which then blocked the single-active-run guard until the
reaper timed it out: the user waits for something nobody is doing, and every retry is
refused meanwhile.

`enqueue_or_fail` is the one helper they now share — same queue, same guard, an exception
instead of a `None` nobody reads — and the repository-index route marks its run failed and
answers `503` rather than leaving the row to the reaper.

**Both cron waves counted their input.** `dispatched += 1` ran unconditionally after an
enqueue that can return `None`, so a night on which every project failed to queue logged
exactly what a perfect night logged — and that line is the only record either way. Counted
from the outcome now, with a `failed=` beside it.

**The feed scan returned `len(connection_ids)`** while swallowing per-connection exceptions,
so a connection whose scan raised was reported as scanned. It counts successes and returns
the failures by id.

**"Collect now" shared the hourly wave's day-scoped task id**, so arq refused the manual
request as a duplicate for the rest of the day after any wave run — while the route answered
`202 queued`. The wave keeps its day scope, which is what stops it dispatching one
connection twice a day; the button gets its own key. The route already ignores
`collection_enabled` on purpose, since pulling on demand is how a credential fix is
verified, and a dedup that silently swallowed it defeated that reasoning one layer down.

### Fixed — an incremental run lost the edges it could not see

P1 row 9, third seam; KNOW-04. **KNOW-06 stays open**, and the reason is recorded below
rather than worked around.

`_resolve_call` resolves a callee through `file_local`, `import_map` and `global_index`, all
built from the symbols of `parsed_files` — which on an incremental run is the changed files
alone. A call from a changed file into an unchanged one therefore resolved to nothing and
its edge was never emitted, while `save_incremental` had already deleted the edges that file
owned. **The graph lost edges on every incremental run** and recovered them only at the next
full rebuild.

`build()` now takes `resolution_symbols`: symbols from files this run did not parse, usable
as callees and **not** emitted as the graph's own — those rows belong to files the merge is
about to preserve. The incremental branch already loads the pre-merge graph for its
reverse-dependency closure, so this costs one rebuild of the changed batch and no extra
query. `GRAPH_EXTRACTION_SCHEMA` is bumped, which is what makes the deploy enqueue the one
idempotent full rebuild a better resolver needs to be applied everywhere.

**Why KNOW-06 is not fixed with it.** The audit's direction — "drop entities whose defining
file no longer yields them" — presumes `_incremental_update` re-extracts entities per file.
It does not: `knowledge.entities` comes from the **database schemas**, and `file_path` only
records where a matching model was once found. "Absent from the fresh set" therefore cannot
distinguish *the file stopped defining it* from *no schemas were passed to this run*.
Implementing it as written turned `test_deleted_file_entities_removed` red on a changed file
whose class is still present. Closing it needs a per-file model re-scan that does not exist
yet; the constraint is now pinned by a test so the next attempt starts from it.

### Fixed — the vector store kept losing chunks nobody asked it to lose

P1 row 9, second seam; KNOW-01, KNOW-02, KNOW-03. Each is invisible from outside, because a
collection missing half its chunks answers queries exactly like a complete one, only worse.

**`generate_docs` deleted the symbol chunks `code_symbol_embed` had written earlier in the
same run.** Symbol chunks are stored under `source_path = symbol.file_path`;
`delete_by_source_path` then removed **every** chunk with that path before the file's prose
was written. Any file with both a document and symbols lost its symbols on every run that
regenerated its document. `delete_by_source_path` now takes a `kind`, on **both** stores —
pgvector is what production runs, so a filter reaching only Chroma would reach only
development.

**Nothing ever swept a *changed* file's symbol chunks.** The id is
`sym:{path}:{uid}@{start_line}:{idx}` and `start_line` moves whenever anything above the
symbol changes, while `embed_symbols` only upserts — so a function that moved down ten lines
left its previous body in the store, retrievable, under the same symbol's name. The embed
step sweeps the file's symbol chunks before writing, kind-filtered so it cannot take the
prose with it.

**The document cache and the embedding reindex cancelled each other out.**
`queue_embedding_reindex` drops the whole collection and enqueues a `force_full` run; inside
it the cache reuses every document whose inputs are unchanged and skips the branch that
writes chunks. The documents survived, their vectors did not, and nothing re-created them —
the next run reused them again. The cache stays (it is worth 71% of a rebuild) and reused
documents are re-chunked from their **cached content**: no LLM call, because the document is
already right. The store is asked once per run, not once per document.

### Fixed — three indexing steps reported success for work they did not do

P1 row 9, first seam; KNOW-05, KNOW-07, KNOW-08.

**A parser outage wiped the code graph and the run said "complete".** `_run_graph_build`
skipped only when `parsed_files` was *empty* — but a `ParsedFile` carrying `parse_errors`
and zero symbols is still stored, so a full rebuild saw a non-empty file list and an empty
graph, and `save()` is delete-then-insert. The **incremental** path has had a zero-symbol
guard since R3-3; the full path — the one every `force_full` and every fingerprint bump
takes — never got it. It keeps the last-good graph now and says why.

**`code_symbol_embed` counted its own input.** Three layers turned a failure into a
non-event: the per-batch `except` continued the loop, the step's blanket `except` swallowed
what got past it, and the number it logged was `sum(len(pf.symbols) …)` — the work asked
for. A store rejecting every write produced log warnings and a checkpoint saying the step
was done, so every later resume skipped it. The chunker now returns `(written, attempted)`,
a partial write is an ERROR naming both numbers, a total rejection raises, and
`complete_step` is gated on the outcome the way `graph_build` already was.

**The nightly incremental silently continued an abandoned full rebuild.** A checkpoint left
by an interrupted `force_full=True` run carries `last_sha = None` and the whole blob list as
`changed_files`, which a resume reads as "everything changed" — so the nightly sync redid a
full rebuild (measured 5 600–12 300 s) under its own 7 200 s ceiling while calling itself
incremental. `indexing_checkpoint.force_full` records how a checkpoint was produced, and the
resume refuses anything that is not explicitly incremental. `NULL` — a checkpoint written
before the column existed — counts as full, because treating an unknown as incremental is
the mistake being fixed.

### Fixed — five public claims the code contradicts

P0-5; BIZ-03, BIZ-09, BIZ-11, BIZ-13, BIZ-15. In all five the code does what it was built
to do and the false statement is on the page, which is why the guards added here read the
pages rather than the code.

**The Privacy Policy told a security reviewer that result rows never reach the model.** Its
two-column table listed `Raw database rows/values` under **NOT sent to LLM**, while
`format_query_results` renders up to 20 of the customer's actual rows into the
`execute_query` tool message on every answer, and sampled column values ride the schema
context. The product's entire ask is production database credentials; this is the sentence
diligence reads first. The row now says what is sent and how much.

**Two processors were missing from §6.** Stripe receives the user's email and display name
at first checkout; Sentry receives error events from the backend and the browser. §6 named
only LLM providers and Google OAuth, and the landing page said "No tracking, no telemetry"
— which is not true of error monitoring under any reading a reader would accept. The
section now has 6.3 and 6.4, and the landing claim is narrowed to what it can support: no
advertising or analytics trackers, and errors scrubbed twice before they leave.

**The architecture described was not the deployed one.** §5 sold a "local-first
architecture" of SQLite and ChromaDB; the hosted service runs managed PostgreSQL with
pgvector, and SQLite is the self-hosted path — a different sentence, now written as two.
§9 said the authentication token sits in local storage; it is an httpOnly cookie, which is
the stronger claim and the one a reviewer checks.

**The pricing FAQ still sold a Free plan and a Pro tier**, both retired on 2026-08-31 —
and `_no_plan()` means an unsubscribed account resolves to no tier at all rather than to
the cheapest one.

**The README advertised the cross-encoder reranker as default-on.** It is default-off, its
dependency is not in the production image, and it has therefore been a no-op in every
deployment that has ever run.

No brand pack exists in this repository (`docs/brand/` is absent), so the voice layer was
deliberately skipped rather than improvised: each page keeps its own register and only
false statements changed. `/brand-init` is the route if a pack is wanted.
### Fixed — the "hybrid" retriever was running as BM25-only

P1 row 8; RET-01, RET-02, RET-04.

`_run_chroma` dropped every dense hit whose cosine distance exceeded
`rag_relevance_threshold` (0.45) **before** RRF saw it. `all-MiniLM-L6-v2` is a symmetric
similarity model: a natural-language question against a code chunk lands at 0.4–0.75 **when
the chunk is the correct answer**, so the floor sat inside the answer band rather than above
it.

**Measured here rather than inherited** — 367 chunks of this repository's own
`app/knowledge/*.py`, production chunker, production ONNX embedder, five real questions.
Correct nearest neighbours at **0.402, 0.429, 0.474, 0.524, 0.702**; the 0.45 floor kept two
of five and deleted the rest before fusion. The audit's headline example reproduced exactly:
*"how does the BM25 snapshot get rebuilt when it is missing?"* → `bm25_index.py#16` at
**0.474**, correct and discarded.

Raising the number to 0.75 was the obvious repair and is the wrong one: it swaps a constant
measured against one corpus for another constant measured against one corpus. This codebase
settled that argument once already, when `hybrid_min_score` became `hybrid_max_rank` —
a rank means the same thing at any `rrf_k`. So the floor now defaults to **0 = off**, RRF
and the rank cut-off do the work, and the knob stays for an operator who has measured their
own corpus.

**One setting, two readers.** `knowledge_agent.py` keeps its own copy of the filter for the
dense-only path, and teaching only the retriever the new meaning turned the default change
into "no relevant documents found" on a path nobody edited. Both honour `0 = off` now.

**The gate could not have caught any of this.** The eval helper the retrieval gate calls
"the production `HybridRetriever`" omitted the one parameter that can empty the dense leg,
so `RAG_RELEVANCE_THRESHOLD=0.05` — a value returning nothing for every query in the product
— left the whole suite green. It passes the configured filter now.

And the dense leg's degradation label stops saying the cause is unknown when the retriever
itself is the cause: a floor that emptied a non-empty result reports `filtered_by_distance`,
which needs the opposite fix from an empty collection.

Two tests asserted the 0.45 constant against itself and are inverted with what they claimed
— the eleventh and twelfth occurrences of that shape in this programme.

### Fixed — five public claims the code contradicts
### Security — the sweep the audit could not finish, run and made repeatable

P0-7. The 2026-09-09 audit's cross-cutting gap hunter was killed by an account spend limit
and recorded its ground as **not covered**: headers and CSP, cookie flags, secrets hygiene,
webhook replay, the WS ticket lifecycle, the demo path, key-rotation edges.

**Run on 2026-09-11: no new hole.** The two real gaps in that territory — `AUTH-05` (one
global webhook secret for any project id) and `API-05` (rate limiting keyed on the proxy's
address) — were already on the board and stay ranked where the audit put them; this sweep
produced no evidence that changes either.

A sweep that finds nothing is worth what not sweeping is worth unless it leaves something
behind, so five checks now run on every commit
(`tests/unit/test_security_sweep_invariants.py`): every route is authenticated or named in
an allowlist that says **which credential stands in for the session**; no value whose name
suggests a secret reaches a log line; the CSRF double-submit is compared in constant time;
and a retired encryption key can never write. The full pass, with what was read for each
area, is `docs/audits/2026-09-11-security-gap-sweep.md`.

Two measurements worth keeping: of eleven log arguments naming a secret, **none carries
one** — they are token counts, ids, a fingerprint, a redacted form — and of every HTTP and
WebSocket handler, **eleven take no session**, each authenticated by a signature, a ticket,
a single-use token, or public by design.

### Fixed — a Stripe webhook that lost money and could resurrect a cancelled account

Six findings, one handler chain (P0-6; BILL-03, BILL-04, BILL-05, BILL-06, BILL-07,
BILL-08).

`handle_event` was already right: it claims the event id, applies the event, and on an
exception **rolls back and re-raises**, so the claim disappears and Stripe redelivers. Four
handlers underneath it swallowed their failures and returned normally — which committed the
claim and guaranteed no retry.

**A refund or chargeback whose reversal failed was recorded as processed.** The comment
said "never raise: the money has already moved, and a failed webhook makes Stripe retry
something that cannot be un-done". Retrying the *webhook* does not retry the *refund*; it
retries taking the credit back, which is the thing that did not happen. What the comment was
right about is double-application — answered now by a claim keyed on the reversal rather
than by never retrying at all.

**A failed renewal was worse than a skipped grant.** `renew()` bills
`spent − included_grant_usd` to the purchased pocket, so a period that never rolled leaves
`usage_at_period_start` behind and the *next* renewal charges purchased credit for spend the
missed allowance already covered. Claimed per invoice, and allowed to raise.

**Subscription events had no ordering guard.** Stripe does not promise delivery order and
the `deleted` branch is a full teardown — status `canceled`, spending key revoked — so an
`updated` arriving after it resurrected a cancelled account and minted it a fresh key.
`subscriptions.last_event_created` stores Stripe's own `created` for the last event applied;
anything older is dropped with a log line, and a missing timestamp is never treated as stale.

**The duplicate-subscription guard could not see a checkout in flight.** It read
`stripe_subscription_id`, which stays NULL until a webhook lands minutes after Checkout is
created — the exact window its own comment says it exists to close ("before the money
moves"). `subscriptions.checkout_pending_at` closes it, with a 15-minute window: long enough
to cover Checkout → webhook, short enough that an abandoned checkout does not lock an
account out for a day.

**The stale-catalogue fallback wrote a foreign key it never checked**, so a `metadata.plan_id`
Stripe knows and the catalogue does not made every redelivery 500 — forever, because a 5xx is
what Stripe retries. And **`Charge.retrieve` ran on the event loop**, against the module's
own stated invariant; an AST guard now holds every Stripe SDK call to it.

Migration `c9d0e1f2a3b4` adds the two columns, nullable with no backfill: there is nothing
true to write for rows that predate the rules, and an invented watermark would silently drop
the next legitimate event.

### Fixed — the only gate between a merged commit and production could not report a failure

Five findings, one pipeline (P0-4; TEST-01, TEST-15, TEST-16, TEST-17, DATA-10).

**The release step could not fail.** The two `curl -s -X PATCH` calls that put the new image
into production passed no `--fail`, and `curl` exits 0 on any HTTP status — so a rotated
`HEROKU_API_KEY` (401), a quota refusal (403), a renamed app (404) or an image id Heroku
will not accept (422) was a **passing step**. The verification that followed then polled the
public health URL, which is served by whatever release is currently live: when the release
never happened, the *old* one answered 200 and the job went green. Production could stop
receiving deploys with the pipeline reporting success indefinitely.

The release is now read from the API that creates it: the release version is captured
**before** the PATCH and the job waits for a *higher* version whose `status` is `succeeded`,
failing loudly on `failed`. "A release exists and is healthy" and "my release happened" are
different statements, and only a before/after comparison tells them apart.

**Migrations ran in no channel this pipeline uses.** `deploy.yml` PATCHes the formation with
images whose CMD is uvicorn-only; `Dockerfile.worker` already recorded that "the repo
Procfile is not honored" for container releases; `heroku.yml`'s `run.web` belongs to a
channel this pipeline does not use. Measured on production 2026-09-11: `heroku ps` shows
`sh -c uvicorn app.main:app …` and no alembic, while `alembic_version` happens to equal the
repository head — correct because some other channel applied it once, not because anything
in the pipeline does. The next PR carrying a migration would have deployed code onto the old
schema with every step green.

`Dockerfile.release` is now built from the deployed backend image with one different CMD —
the shape `Dockerfile.worker` already uses — and the formation PATCH declares it as the
`release` process type, which Heroku runs **before** the new release goes live. A migration
that does not apply now aborts the release instead of booting new code on an old schema.
Verified by building the image and running it against a throwaway database: exit 0, full
chain applied to `b8c9d0e1f2a3`.

**The worker was verified by nothing** — both checks speak HTTP and the worker serves none,
on the process type this repo's incident history names as the recurring failure surface. The
job now polls `/dynos` until a `worker` dyno is `up` **on the new release version**.

**`cancel-in-progress: true` could cancel between the two release steps**, leaving the
backend on the new commit and the frontend on the old one until the next run's ten-minute
build. Deploys queue now.

**And the one piece of non-idempotent DDL was the only thing without a lock.** Three callers
run `alembic upgrade head` on a restart — the start command, the web lifespan and
`worker.startup` — while every *idempotent* reconcile in `app/ops/` takes an advisory lock.
`run_migrations` now takes a session-level `pg_advisory_lock`, blocking rather than the
`try_` form: the caller's next line assumes the schema is at head, so a migration that
quietly did not run is worse than one that waited.

### Security — a chat session with no owner belonged to everybody

Three findings, one guard chain (P0-3; AUTH-02, AUTH-03, BIZ-04).

`chat_sessions.user_id` is `ON DELETE SET NULL`, and the migration that added it made the
column nullable with no backfill — so an ownerless row is what an account deletion leaves
behind, not a corner case. `_require_session_owner` guarded with
`if session_obj.user_id and session_obj.user_id != user_id`: a falsy owner short-circuits
the comparison, so **any authenticated user** holding the session id could read the
transcript — the questions, the generated SQL, the sample rows, every turn's metadata —
and rename or delete it. The same function checked no project membership at all, so the
caller need not belong to the project or to the tenant.

`list_sessions` and the welcome-session count **unioned** `user_id IS NULL` into a
user-scoped query. That is an affirmative widening, and it is the delivery mechanism: it
hands the ids to every remaining member of the project. `validate_session_access` — which
`POST /api/chat/ask` and `/ask/stream` use to decide whether a session may be continued —
repeated the short-circuit, so those members could append their own turns to a departed
colleague's history and have both interleaved in one persisted transcript.

The codebase already refuses this exact union by name for its other two owner-scoped
stores, with the reason written out: `ssh_key_service.py:71-76` and
`vendor_credential_service.py:158-165`.

**An unattributable session is orphaned, not public.** Nothing can recover whose it was,
and inventing an owner would assert something false, so the row becomes unreachable rather
than shared — and there is no backfill for the same reason. Measured before shipping:
production holds 28 sessions, **0 of them ownerless**, so no live access changed.

`DELETE /api/auth/account` now deletes the user's sessions wherever they live. Projects
they owned cascaded; sessions in **other people's** projects did not, and the `SET NULL`
then widened who could read them. Deleted rather than anonymised: the handler's contract is
"permanently delete the current user and all associated data", and an anonymised transcript
still carries the questions they asked.

Two existing tests asserted the defect as the requirement — one of them named
`test_allows_null_user_sessions` — and were inverted with what they used to claim. That
makes ten occurrences of the shape in this programme.

### Security — SSH-exec was the weakest surface in the product, and the guard above it was written against the wrong executor

Seven audit findings, one seam (P0-2; SQL-01/02/04/06/11/12/13).

**A project viewer could run a shell command on the customer's bastion.** In SSH-exec mode
the query was piped to `psql` on stdin, and psql reads client meta-commands from stdin
exactly as it does interactively: `\!` runs a shell command, `\copy … TO PROGRAM` runs one,
`\i`/`\o` read and write files. `SafetyGuard` checks a leading token and SQL keywords —
neither knows that `\` introduces a command for the client the connector actually feeds.
The route in needed no privilege: `notes.py:97,111` lets a **viewer** create and execute a
note. Closed on both sides. The guard refuses any backslash outside a string literal; and
the built-in templates pass the SQL as an **argument** (`psql -c`, `mysql -e`,
`clickhouse-client -q`), which removes the capability instead of denying it. A custom
template still pipes, because the client is unknown — the guard covers that path.

**A read-only SELECT could read the server's filesystem or make requests.**
`pg_read_file('/etc/passwd')`, `pg_ls_dir('/')`, `lo_import`, MySQL `LOAD_FILE`, ClickHouse
`file()` and `url()` — SSRF needing no file privilege — all returned `is_safe=True`: they
are SELECTs, so the allow-list passes them and the DML denylist never looks, and a
DB-enforced read-only session does not block a read. Denylisted per dialect, matched on the
call rather than the word, so `SELECT file, url FROM downloads` still works.

**The DML denylist could not see past a space.** `WITH t AS (UPDATE "my table" SET x=1
RETURNING id) SELECT * FROM t` passed, because the UPDATE pattern spans the table name and
a quoted identifier contains a space. DML is now caught by POSITION — start of text, or
after `(` or `;` — which needs to know nothing about table names.

**`is_read_only` reached the CLI nowhere.** It appeared once in the connector, deciding
retry idempotency. Every native connector opens a DB-enforced read-only session; on
ssh-exec the documented layering was the regex alone — the regex SQL-11 and SQL-12 had
just walked through. The client is now asked for one, per dialect. A custom template
cannot be decorated and says so instead of implying enforcement.

**Output was cut mid-line at 10 MB and reported as complete.** `QueryResult` omitted
`truncated=`, whose default is `False`, so an answer over a fragment carried no caveat —
and the parser read the trailing half-line as a row, which is a wrong value rather than a
missing one. The cut now lands on a line boundary, is reported, and the row and byte caps
every other connector applies are applied here too.

**`ssh_command_template` was never validated**, while `ssh_pre_commands` were screened for
`;`, `&`, `|`, redirects, backticks and `$(` — and the two are joined onto one shell line
with `&&`. Screening one half of a shell line screens neither. Validated now at save and at
build, because a stored row can predate the check. **`format_template` escaped for the
wrong context**: a placeholder inside `'…'` inside `-e "…"` got bare-shell quoting, so a
database called `my db` produced `''my db''` — broken SQL for any ordinary multi-word name —
and a quote in the name reached the parser unescaped.

Two existing tests asserted the defect as the requirement and were inverted with what they
used to claim: `test_build_query_command_pipes_via_stdin` and
`test_the_query_is_still_piped_to_the_client`. That makes eight occurrences of the shape in
this remediation programme.

### Fixed — nothing bounded LLM spend, because each of the two layers was disarmed by the other

Six audit findings, one seam (P0-1; BILL-01/02, BIZ-01/02, DATA-01, API-08, BILL-10).
Decision recorded as `docs/adr/0003-token-ceiling-is-the-binding-layer.md`.

**The per-account OpenRouter key has never been presented to the provider.** It is minted
on subscription, Fernet-encrypted, metered in two pockets, renewed on cycle and revoked on
cancellation — and `OpenRouterAdapter` binds the shared operator key at construction while
`LLMRouter` carries no account context, so `key_encrypted` is decrypted in exactly one
place: inside `provision()`, whose only caller discards the return value. The plan's token
ceilings were `0` (unlimited) *because* the key was believed to hold, in as many words in
`plan_catalogue.py`'s docstring. Belt off to make room for braces that were never fitted.

**And the ceilings that did exist were erased on every boot.** Migration `c3d4e5f6a7b8`
wrote 2.5M/7.5M into `plans`; `plan_catalogue_reconcile` runs in the FastAPI lifespan —
after the release phase — and carried `PAID_TIERS`'s zeros over them. The test that was
meant to catch this loaded the migration with `importlib` and asserted against its own
constant, never reading the table a request resolves against.

The token ceiling now binds and lives in one place, **derived** from each tier's promised
dollars rather than typed. The blend is $0.25/M — 2.2× the $0.1145/M aggregate measured on
production after the 2026-09-10 model switch. The first calibration used the priciest
stream, $1.85/M, and capped `base` at 16.2M tokens/month against a real account's
**16 464 277 tokens in 30 days**: a bound below observed use, for exactly the workload
`base` is sold for. `agent_llm_model` is customer-settable, so no token figure bounds
dollars exactly; the margin is named, and the worst case is ~$221 against a $199
subscription. `base` 40M/day · 120M/month, `scale` 120M · 360M, `team` 200M · 600M,
`enterprise` unlimited.

**A top-up forgave everything spent before it.** `_limit_for` anchored the ceiling on live
`usage` rather than on `usage_at_period_start` — the watermark the same class already uses
to compute "spent this period" — so $28 spent of a $30 allowance plus a $10 top-up produced
$40 of headroom instead of $12, and a chargeback raised headroom from $2 to $30. The
existing test enshrined it: `_limit_for(included=30, purchased=20, usage=100) == 150`.

**`team` and `enterprise` provisioned keys with a $0 lifetime ceiling**, through a
`.get(..., 0.0)` default, while `team`'s own page sells "$150/month of LLM credit". The
dollar figures now come from the same table the token ceiling is derived from. `enterprise`
is provisioned **no key**: "no monthly cap" has no ceiling to carry, and `key_hash is None`
is a state every method already handles.

**Six routers spent through a `NullUsageSink`** — `/explain-sql`, `/summarize`,
`generate-title`, session rotation, cluster labelling, the MCP orchestrator's default — plus
the learning analyzer, which `llm_first` fires after nearly every answer that took more than
one attempt. Those tokens counted against no limit and appeared in no usage figure. All now
carry a `DbUsageSink`; the chat utilities also check the budget first, and
`tests/unit/test_no_unmetered_llm_router.py` reads the AST to keep it that way.

### Fixed — the nightly index had been dying for a month, and every fix exposed the next one

`index_repo` failed 54 of 66 scheduled runs over thirty days, always at `graph_build` or
`code_symbol_embed`, always with `error='stale run reaped'`. Six defects, found in that
order because each one hid the one behind it.

**Building the code graph blocked the event loop.** `CodeGraph.__init__` used
`key=f"{e.edge_type}:{len(self._graph.edges)}"`, and `G.edges` is a view whose `__len__`
walks the adjacency structure — so asking once per edge made construction O(E×(V+E)).
Measured at the production shape (25 695 symbols, 68 263 edges): **209.6 s on a laptop**,
several times that on a dyno, all of it synchronous. `StaleRunReaper` measures whether a
coroutine can be *scheduled*, so a live run read as dead. The key's value is read by
nothing — it only keeps parallel edges distinct — so the position in the list serves:
**0.10 s**. Production after deploy: `graph_build: completed … 49625ms`, where the gap had
been fourteen and a half minutes.

**A beat nobody can schedule is worth what no beat is worth.** Two earlier fixes were both
necessary and both insufficient: N1 (2026-08-25) put the beat inside `RunCoordinator.step`,
and the repo-index paths do not enter a `step`; the follow-up gave them a beat on
`IndexingCheckpoint`, which is not the row the reaper reads. Both are recorded because the
failure hid the same way twice — *a heartbeat does exist nearby, on a different row.*

**An incremental save rewrote the whole graph.** `save_incremental` merged in memory and
handed the union to `save()`, which deleted and reinserted everything: **837 571 parameter
values for a 408-symbol delta**, now **1 176**. Merge semantics are unchanged, including
R3-1's dangling prune — reframed from a whole-project question to `doomed_uids − new uids`,
which is 0.06 s where a correlated `NOT EXISTS` took **1 195 s**. That narrowing also
settled a disagreement between the two write paths in the surprising direction: `CodeGraph`
keeps edges to unresolved UIDs deliberately and a full rebuild stores them, while the old
incremental prune deleted every one — so the incremental was the lossy path.

**A restart is not a failing run.** Three rebuilds died in one night; two matched deploys
to the second, and the third was `SIGTERM` seven seconds after the last beat with no
release behind it — Heroku cycles dynos on its own. `StaleRunReaper._requeue` was the only
recovery and it is the wrong instrument twice: it waits 300 s to conclude death, and it
spends a budget meant for runs that fail on their own merits, so the third reap was refused
with *"failing for its own reasons, not a restart"*. A restarting worker now puts back what
it replaced, before taking any job: runs carry `boot_id` and `owner`, and an `index_repo`
run still `running` under a different boot id belonged to the process this one took over
from. `BOOT_ID` rather than the release, so a deploy and a dyno-cycle are covered alike.

**The worker could not enqueue anything at all.** `init_task_queue` was called in the
FastAPI lifespan and nowhere in the worker, so `_arq_pool` was always `None` there. The
worker *consumes* through arq's own connection, which is why this was invisible — but
everything that puts work *back* returned `None`, including `StaleRunReaper._requeue`
reached from the worker's own reaper loop. The requeue budget had looked *exhausted* when
it was *unusable*. Found within the hour by the ERROR line the orphan sweep above was
given for exactly that purpose. arq's own retry does exist, and arrives after the full
`job_timeout` — **21 611 s**, which is not recovery in any useful sense.

**A reindex that drops the vectors must confirm the rebuild was queued.**
`queue_embedding_reindex` dropped a project's collection and then logged
`enqueued run_repo_index … (job=None)` at INFO — a failure in the grammar of a success —
while `reconcile_embeddings` discarded the return value, advanced the
`embedding_fingerprint` marker and reported `len(ids)`. Three claims computed from the
input instead of the outcome, in a row. The marker is no longer advanced when nothing
could be queued, so the next boot retries.

### Fixed — sampling a customer's live database was unbounded, and `auto` meant a person

`db_index` runs with `trigger='auto'` took **30 279 s (8 h 25 m)** and **23 198 s** against
the same 213 tables a scheduled run covers in **1 544 s** on average. All completed, all
ended at `fetch_samples`, and the log named **not one table**.

Establishing who starts an `auto` run changed what those hours were: three paths reach it,
and the only background one (`FreshnessReconciler`) is gated on a flag that is **not set on
production**. So every one of those runs was started by a person pressing "test connection"
or "refresh schema", and what they saw was an operation that never came back.

`db_index_fetch_samples_budget_seconds` (1800; non-positive raises at boot rather than
being clamped) now bounds the step. On exhaustion it keeps what it sampled and skips the
rest **by name**, and the run completes — a table without column statistics is a gap the
prompt can work around. Per-table timing is logged above 5 s only, and the one-line summary
prints on clean runs too, so silence never reads as a passing check.

### Fixed — a rebuild re-bought prose about files that had not changed

`generate_docs` is the most expensive step the product runs: ~9 375 s of a 12 039 s full
rebuild, 758 documents, 1.7–2.0M tokens — and **535 of them describe database migrations**,
files never edited after they merge. Full rebuilds are routine, since every extractor- or
embedding-schema bump enqueues one, so each structural fix paid for the same prose again.

`knowledge_docs.content_hash` now records what a document was generated *from* — content,
`doc_type`, enrichment context and `DOC_GEN_SCHEMA` — and `should_reuse_document` decides.
The commit sha and the UID/graph constants are deliberately absent: a rebuild triggered by
a schema bump has not edited one migration. And `DOC_GEN_SCHEMA` stays out of
`embedding_fingerprint()` for the mirror reason, asserted in both directions.

`existing_docs_map` was loaded only on the incremental branch, which is why the expensive
path had nothing to compare against at all. First production run with the cache:
**`reused 304 cached doc(s)` — migration=113, orm_model=181** — 459 of 763 documents left
to generate.

### Fixed — a zero token total was stored as a measurement, and the budget summed it

Ten `token_usage` rows carried real prompt and completion counts with `total_tokens = 0`,
among them `prompt=175 669 / completion=4 587` at $0.99. `check_budget` sums exactly that
column, so those calls charged **nothing** against daily, monthly and plan limits with
billing on.

This was the 2026-08-28 defect, half-fixed: that change put the derivation in
`router.py::_usage_total`, the per-LLM-call sink, while the four request-level writers in
`chat.py` still read `usage.get("total_tokens", 0)` and handed the zero through. The
derivation now lives in `UsageService.record_usage` — the one funnel all five writers pass
— and treats a falsy total as absent. Not backfilled: 361 410 uncounted tokens against
64 263 898 counted is 0.56%.

The test that was supposed to be the belt asserted the literal string
`if total_tokens is None`, and its docstring said `chat.py` passes `None`. It passes a
zero. Grepping for the spelling made a wrong belief look verified.

### Fixed — a table with no side in either place was reported as existing in the database

Of 256 rows in `code_db_sync`, **43 named tables absent from `db_index`** and 20 of them
carried `db_only` — a claim about the customer's database, made about `axios`, `vue`,
`const`, `export` and `import`. `resolve_sync_status` returned `db_only` from inside the
branch that had just established there is no database side, contradicting its own
docstring. It returns `unknown` now, a write-path guard refuses any status claiming a
database side for a table absent from `db_index`, and `_scan_table_usage` no longer
registers a table before knowing whether anything reads or writes it. Production after the
fix: **0 phantoms of 308 rows.**

### Added — the plan sells a 1 GB index, and something compares against it now

`plans.max_index_bytes` has been sold since 2026-08-31 and `estimate_index_bytes` existed
beside it, called from a test and nothing else. Over quota now puts one warning line on the
rail and increments `index_over_quota_total`; indexing runs exactly as before, for the
reason the scheduled-work gate already settled. The `Entitlements` protocol is deliberately
**not** widened — a warning asks no permission — so the figure is read through a module
helper that degrades open.

### Added — the nightly sync says when it nearly ran out of night

The longest **completed** `daily_sync` took **7 214.9 s** against a 7 200 s budget. It
finished by luck and nothing said so; ARQ's timeout does not warn on the way up, it
cancels. `budget_warning()` logs above 85% of the budget as a *fraction*, not a second
constant — a hard-coded alarm beside a configurable limit fires on every run after the
ceiling is raised, until someone deletes it.

### Fixed — the connection budget could not be checked against the pooler's limit

Supavisor session mode caps this project at `pool_size: 15`; the application was configured
for up to **34** (`db_pool_size` 5 + `db_pool_overflow` 10 + the psycopg pool
`PgVectorStore` builds inside itself). It survived only because the pools are lazy — 14 of
15 at rest, no headroom — and one `psql` session was enough to produce
`PoolTimeout` on `web` and `EMAXCONNSESSION` outside, while `/api/health` stayed 200.

The arithmetic lived in three files that never referred to each other. `DB_CONNECTION_
CEILING` is what the pooler permits in total, and when set the boot refuses a configuration
that cannot fit, reserving one connection for an operator — the saturation was found by a
`psql` session failing. Default `0` checks nothing, so no existing deployment changes.

### Fixed — repo integration tests depended on live public DNS

`validate_repo_url` DNS-resolves the host as an SSRF guard and rejects what it cannot
resolve, so `https://github.com/org/repo.git` becomes a 422 whenever the runner's DNS
hiccups. Five tests failed that way on a documentation-only branch. Resolution is stubbed
for the four public hosts these tests name; anything else falls through to the real
resolver, so a test that deliberately points at a private host still exercises the guard.

### Changed — `EMBEDDING_UPSERT_BATCH_SIZE` stays at 8, and now there is a measurement for why

The worker is Standard-2X (1 GiB), twice the quota that picked 8, so 32 was the obvious
move. `code_symbol_embed` went over quota **within twenty seconds** of starting on 26 014
symbols — 1082 → 1094 MiB, climbing — and was reverted the same hour. So the sentence to
carry is not "8 was for 512 MiB": **batch 32 does not fit in 1 GiB on this workload
either**, and doubling the dyno bought less than doubling the batch. 16 is untested and
stays untested; each trial costs a full rebuild of the only production project.

### Changed — repo-index mutual exclusion was documented as an open gap; it was not

The note said exclusion was per-process only, because `_indexing_locks` is a dict of
`asyncio.Lock`. Both halves of that evidence were true and the conclusion was not:
`IndexingRun` is constructed in exactly one place, and the rule is enforced by
`uq_indexing_runs_active_one` — a partial unique index declared for **both** SQLite and
PostgreSQL — with the TOCTOU window closed by catching `IntegrityError`. Now proven by a
test that inserts a duplicate row by hand, bypassing the coordinator entirely. A Redis lock
would add nothing, and its TTL would need renewing by the same heartbeat that failed in the
incident that prompted the note.

### Changed — four paid tiers priced on data, and no free one under them

An unsubscribed account resolved to the retired `free` plan and inherited its
100 000-token daily ceiling. `free` was deactivated on 2026-08-31 so it could not be
bought, but `EntitlementService.get_plan` deliberately does not filter on `is_active` —
sold subscriptions must keep resolving — so the row kept being the fallback.

Production, 2026-09-06: a full repository index of the one real project burned
**1 666 411 tokens**, and the code↔DB sync queued behind it was refused with
`Daily token budget exceeded (1,666,411/100,000) — upgrade your plan at /pricing`. A
3 h 37 m index completed and the step it exists to feed was turned away, pointing the
operator at a page that cannot take payment because no Stripe keys are set.

- **No subscription now means no plan.** Resolution leaves the ladder rather than
  descending it: no subscription, or one that is `canceled`/`unpaid`/`incomplete`,
  returns `_no_plan()` — plan id `"none"`, every limit `0`, the catalogue not consulted.
  It degrades **open**, which is the absence of a product decision rather than one;
  whether an unpaid project should be blocked is still unmade, and the global
  `USER_DAILY_TOKEN_LIMIT` cap remains the operator's lever.
- **The ladder is four paid tiers**: `base` $199, `scale` $599, `team` $900,
  `enterprise` $1500 — differing by `max_index_bytes` per project (1 GB / 2 GB / 5 GB /
  unlimited). The axis is not new; the tier copy has promised "1 GB index" since
  2026-08-31 with no column behind it.
- **One home for the ladder.** `app/services/plan_catalogue.py` holds it, and
  `app/ops/plan_catalogue_reconcile.py` carries it into `plans` at boot — advisory-locked,
  idempotent, never blocking. Migration `e5f6a7b8c9d0` adds only the column: seeding a
  price list in a migration freezes it at that revision, so the code would say $900 while
  the row a customer resolves against still said $199.
- The retired `free` and `pro` rows are **deactivated, never deleted** — `BillingService`
  writes `plan_id="free"` as a foreign-key target on subscription create and on Stripe
  delete, so removing the row turns a cancellation into an integrity error.
- `/api/billing/plans` and the pricing table now carry `max_index_bytes`. `list_plans`
  already hides a tier with no Stripe price, so the public page shows the self-hosted
  fallback until live prices exist rather than advertising a broken checkout.

### Added — analytics could not be reached by the pipeline that runs every multi-source question

The product is sold on one agent over every connected source. Asking about a database and
an analytics source at once did not work, and nothing said so.

`StageExecutor` dispatched six tools and `query_analytics_source` was not among them
(`stage_executor.py`'s `match stage.tool`), while `PLANNER_SYSTEM_PROMPT` — the constant
listing what a stage may name — did not mention it either. The second absence hid the
first: the planner never emitted an analytics stage, so the missing branch was never
reached and produced no error to notice.

The orchestrator **knew**. `_run_complex_pipeline` carried a documented T13 workaround
that bounced an analytics-*only* project to the flat loop, where the tool is offered. What
that could never cover is the case the feature exists for: analytics **plus** a database,
where `use_complex_pipeline` is true precisely because the question needs more than one
source. Those ran, silently, without the source they asked about.

Now: the stage is dispatched, and it **carries rows forward**. `AnalyticsResult` already
exposed `columns`/`rows` for the viz agent, so `StageResult.query_result` is populated from
them and a following `process_data` or `analyze_results` stage can align a vendor's daily
numbers against a daily aggregate from the database — instead of the synthesis comparing
two prose summaries by eye. The bounce is removed, because the pipeline can execute those
stages now.

**The tenant check did not get copied.** `AnalyticsAgent.run` needs the resolved
connection's identity, so the stage has to resolve one — and #267 was that same check
written once per entry point with one entry point missing it. The decision moved into
`ConnectionService.resolve_analytics_connection`, which both callers now ask; the
dispatcher renders its machine-readable `reason` into the exact strings it used before, so
no learning trained on that text goes stale.

**Availability is per project, and that is a fix to `query_mcp_source` too.** The system
prompt is a constant, so every tool it names is offered to every project — and a stage
naming a source that is not connected fails `configuration`, which is deliberately
non-retryable and ends the run. `build_planner_user_prompt` and `build_replan_prompt` now
carry a `Connected sources:` line beside `Database type` and `Available tables`, where
per-project facts already lived. An empty list renders **nothing** rather than "none": the
probes degrade to `False` on error, and a probe that failed must not be reported to the
model as the fact that nothing is connected. The pipeline's *resume* path passes nothing,
deliberately — it has no probes in scope, and a partial list is a false statement where an
absent one is silence.

Also fixed while in that function: `_fallback_tool`'s ladder ended at `query_mcp_source`
unconditionally, so an analytics-only project's last-resort quick plan named a tool it had
no source for.

45 new tests, 28 red before. Two negative controls executed rather than assumed: deleting
the dispatch case turns 12 red, deleting the tenant comparison turns 1 red.
`test_analytics_only_pipeline_bounces_to_the_flat_loop` was **inverted** — it pinned the
workaround as the requirement, the sixth time that pattern has appeared in this
programme. Scenario SCN-128 covers the behaviour; `docs/AUDIT_REMEDIATION_2026-09.md`
opens Track A and records three carry-over rows, including the unprotected resume replan.


### Fixed — freshness had two states where it needed three, and no signal for the failure it exists to warn about

**"We could not check" read as "we checked and it is fresh."** `ContextLoader.check_staleness`
caught every exception, logged at DEBUG and returned `None`. That `None` becomes the
answer's `staleness_warning`, and `Seal.tsx` renders `stalenessWarning ? "inferred" :
"verified"` — so a crashed check and a clean one produced the identical green seal. The
invariant's whole point is that the third state, *unknown*, must be visible, and the code
had only two. It now returns a sentence a reader can act on, the seal downgrades to
`inferred`, and the log is WARNING because that branch decides how much to trust an answer.

The same shape sat inside the service: all five checks swallowed their exception and
dropped the signal, so a snapshot with no warnings meant either "nothing is stale" or
"nothing could be examined". Each failing check now records *"could not be checked …
freshness for it is unknown"* — deliberately at `info`, **below** `critical`, because
unknown is its own state and dressing it as a failure teaches the reader to ignore the
ones that are.

**And the fourth signal, which never existed.** `KnowledgeFreshnessService` combined
DB-index age, code↔DB sync, code-graph symbols and git HEAD versus the indexed SHA — and
never asked the vector store how many chunks it holds. All of those live in Postgres and
survive the dyno restart that wipes an ephemeral Chroma directory, so after the wipe this
repository documents most carefully (*"`index_repo` completed 16 times in 94 runs"*) every
signal still read fresh while the store was empty and the answer was written from no
documents at all. `count(project_id) == 0` is now a **critical** warning with a re-index
action, and `VectorStore` gained the `count` that `PgVectorStore` already had, so freshness
can ask either backend the same question.

Found while writing it: the first version built a vector store on the path of every
question. The agents already hold one for their own lifetime, so `ContextLoader` now hands
its own down, and the new memoised `get_vector_store()` is the fallback for callers with no
such lifetime — the health endpoint, a cron sweep.

New: `tests/unit/test_freshness_is_honest_about_unknown.py`, 7 cases, 5 red against the old
code.

### Fixed — a learning that reached the prompt could never grow stale

`AgentLearning.updated_at` carries `onupdate=func.now()`. `expose_learning` issues an
`UPDATE`, and `decay_stale_learnings` selects on `updated_at < now() - 30 days`. The SQL
agent exposes every surfaced learning on every run (`sql_agent.py:2117`), so the top
learnings for any active connection reset their own staleness clock faster than the clock
runs out. They could never lose confidence and never be deactivated; only three explicit
user downvotes could remove a wrong lesson.

Measured in production on 2026-09-02, and the split is exactly the shape of the defect:

| | rows | oldest `updated_at` | oldest `created_at` |
|---|---|---|---|
| ever exposed | 35 | **14 days** | 5 months 13 days |
| never exposed | 44 | 27 days | 5 months 12 days |

The never-exposed ones cycle through decay normally. The exposed ones cannot reach 30 days
at all. **74 of the 79 active learnings were created over a month ago and not one was
eligible to decay.**

`expose_learning`'s own docstring already said it "separates read-side traffic from
citation so `times_applied` (and the decay score derived from it) remains a meaningful
signal". The column default silently undid that separation. Exposure is read-side traffic,
not a substantive update, so it must not move the clock that measures substantive updates —
`updated_at` is now pinned to itself in that one statement. Every other writer in the
service already sets it by hand; this was the only one relying on `onupdate`, and the only
one that must not.

New: `tests/unit/test_learning_decay_clock.py`, 4 cases, 2 red against the old code. One
of them asserts the *other* direction — a confirmation still refreshes the clock — because
a pin applied too widely would break the window rather than fix it.

### Fixed — the billing model's ceiling was never armed for a single account

`b48fcfc1524b` created `llm_credit` — two pockets over one OpenRouter counter, an
`included_grant_usd` that expires monthly and a `purchased_balance_usd` that does not —
and `OpenRouterCreditService.provision` fills it, creating a per-account key with a dollar
limit. **Nothing called `provision`.** Not `_sync_subscription`, not checkout, not the
reconcile sweep; no caller anywhere in `backend/`, `frontend/` or `scripts/`.

Two consequences, both live. Every request ran against one shared operator key with no
per-account ceiling — which is what made the token ceilings shipped earlier in this
release the only thing standing between an unpaid trial and an unbounded provider bill.
And `create_topup_session` refused every top-up with *"No LLM key to credit yet"*: the
paid feature was unreachable because the thing it depends on was never created.

`revoke` had the mirror problem — cancelling a subscription left the key alive and
spending.

Both are now wired to the subscription's own transitions:

- **Activation** provisions, for `active` and `trialing` only. `past_due` has not paid and
  `incomplete` may never; a trial *is* armed, because an account that has paid nothing for
  fourteen days is exactly the one that must not run uncapped.
- **Deletion** revokes, keeping the row and the purchased balance — that credit is still
  owed, and a re-subscription provisions a key whose limit includes it again.

Safe on every update, not only on the transition: `provision` returns the existing key
*before* it touches `included_grant_usd`, so a re-run cannot reset a grant mid-period.
What it also cannot do is **raise** the grant on an upgrade — that follows at the next
`subscription_cycle` invoice, which is `_renew_credit`. Recorded rather than silently
chosen.

Both are allowed to **raise**, following the top-up fix in this same release:
`handle_event` rolls its idempotency claim back on an exception, so Stripe redelivers and
the work is retried. On the success page the opposite holds — `verify_checkout` is a
safety net over the webhook, so it rolls back and reports `settled: false, reason:
pending` instead of 500-ing the page while the subscription is still being set up.

The first version of this wiring passed `None` where the database session belongs. It read
fine and would have died in production at `self._row(db, …)`; the stub shrugged at the
argument, so the tests passed. The stub now records the session and two cases assert it —
`test_provision_receives_the_session_not_none`.

New: `tests/unit/test_subscription_provisions_the_key.py`, 10 cases, 6 red against the old
code. Two existing `TestWebhookSync` cases now stub the key work, because they are about
the subscription fields and reached a third party once provisioning landed.

### Fixed — the public pages said query results are never stored; up to 500 rows per message are

Four surfaces carried it, not the two the audit named: `privacy`, `terms`, `about` and the
support FAQ. *"Query results are transient — they exist only in your browser session and
are never stored on our servers."* *"Chat history does not include raw database rows."*

Measured against production on 2026-09-02:

- **55 of 131** chat messages carry a `raw_result` key; **39** contain a `rows` array —
  `chat.py` puts the result table into the assistant message's `metadata`, capped at
  `chat_raw_result_row_cap = 500`.
- **213 of 213** `db_index` rows carry `column_distinct_values_json` — sampled live values
  from the customer's database, on every indexed table.

The product's entire ask is production database credentials, so this is the one promise a
security review tests, and it was false in both directions. `vision.md` §8 says the system
"never stores data out of a user's production database", which is the claim the code
contradicts.

The pages now say what is kept and why — the result table behind an answer, so a
conversation you return to still shows what it was based on; a sample of distinct values
per column, so the agent can write correct queries — and what removes it: deleting the
chat, the connection, the project or the account, each of which cascades. What stays true
is the part that actually matters and is now stated as the narrower claim it always was:
**no standing copy of the database — no replication, no mirror, no bulk export.**

`tests/unit/docs/test_privacy_claims_match_storage.py` fails if any of the eight retired
phrasings returns, if a marketing page moves out from under the guard, or if
`chat_raw_result_row_cap` stops being the 500 the pages quote. Against the old pages it
reports 7 failures. It is a **text** test on purpose: the defect was never in the code,
which does exactly what it says.

A retention *setting* — letting an operator turn the row storage off — is the other half
of the audit's suggestion and is recorded as backlog rather than pretended here.

### Fixed — a top-up that failed to credit was marked permanently processed

`handle_event` claims a `StripeEvent` row **before** `_apply_event` runs and rolls it back
only if `_apply_event` raises. `_credit_top_up` caught every exception and returned, so it
never raised: the claim committed, the customer's money was taken, nothing was granted,
and every Stripe redelivery was then refused as a duplicate.

Its docstring named "the reconciliation sweep" as the recovery. `reconcile()` iterates
`Subscription` rows; a top-up is a one-time payment and appears in none of them. The named
recovery path did not exist.

The comment's reasoning was nearly right, and that is what made it survive: *"refusing the
webhook would make Stripe retry a charge that cannot be un-taken."* Retrying the
**webhook** does not retry the **charge** — it redelivers the event. Redelivery is exactly
what a failed grant needs, and it is the only retry Stripe offers. So the handler now
re-raises after logging, `handle_event` rolls back, the claim goes with it, and the next
delivery can succeed.

**`verify_checkout` now credits what it calls settled.** The success page exists to close
the window before the webhook lands; it handled the subscription branch and returned
`{"settled": true}` for a payment-mode session it never credited.

Mirroring that branch naively would have been worse than the bug. `_credit_top_up` is
**additive**, so the webhook and the success page would both grant. The docstring's promise
that "the idempotency ledger arbitrates" held for the subscription branch, whose writes are
idempotent, and had no mechanism behind it for a top-up. The claim is therefore now real and
keyed on the **checkout session**, which is the only thing both callers hold — the event-id
ledger cannot see a success-page race, nor a redelivery under a new event id, as a
duplicate. It is taken inside a SAVEPOINT so a lost race does not poison the transaction
`handle_event` still has to commit.

When the success page cannot grant, it rolls back and reports `settled: false, reason:
pending` — the webhook is the primary path and is still owed the grant, and telling the
customer it is done would be the same lie in a different place.

A test pinned the swallow as the requirement (`test_it_does_not_raise`), carrying the same
nearly-right reasoning. It now asserts the opposite and explains why. That is the fifth
test in this remediation pass that encoded the defect.

New: `tests/unit/test_topup_grant_survives_failure.py`, 9 cases, 6 red against the old
code, behavioural against a real database because idempotency is a property of the
database and not of the shape of the code.

### Fixed — money could leave without the credit it bought leaving with it

`_HANDLED_EVENTS` listed six Stripe events and none of them was a reversal. A customer
buys $200 of LLM credit, it lands in `purchased_balance_usd` via `_credit_top_up`, and
then the charge is refunded — by the operator, or by the customer's bank as a chargeback.
Stripe takes the money back; the credit stayed. The account kept both.

**The obvious event is the wrong one.** `charge.refunded` carries the charge, whose
`amount_refunded` is **cumulative**: two partial refunds emit two events reading 5.00 and
then 17.00, and debiting that field twice takes 22.00 for a 17.00 refund. Stripe's own
guidance is explicit — *"during each partial refund, we send a `refund.created` event"*,
and *"listen to the `refund.created` event instead of `charge.refunded` to accurately
process individual refunds."* So `refund.created` is handled and `charge.refunded` is
deliberately **not**, with a test pinning that: handling both would double every reversal.

Three distinctions that are easy to get backwards, each with a test:

- A refunded **subscription invoice** is not a refunded **top-up**. Only a one-time
  payment has `invoice = None`, and only that one ever added to `purchased_balance_usd`.
  Debiting the purchased pocket for a refunded month of subscription would take credit
  the customer never bought with that money.
- `charge.dispute.created` reverses the credit and nothing else — the subscription's own
  fate arrives separately as `customer.subscription.deleted`.
- `charge.dispute.closed` restores credit **only** when `status == "won"`. A lost dispute
  is a refund that already happened and was already reversed.

The debit **floors at zero**. A negative balance is not a state this ledger has, and
inventing one would make the next top-up silently pay off a debt the customer never
agreed to. What the balance could not absorb is returned as `shortfall_usd` and logged at
ERROR with the number — that is credit the customer already spent, so the operator paid
for those tokens and gets nothing back, and a silent floor is exactly how such a loss
stops being visible.

`OpenRouterCreditService.debit` / `restore` deliberately do **not** copy `top_up`'s refusal
to act before the key is provisioned: a refund has to reduce what the customer is owed
whether or not a remote key exists to enforce it.

The credit-layer tests are **behavioural**, not source greps — on a money path a source
pattern proves nothing about what the arithmetic does. New:
`tests/unit/test_refund_and_dispute_handling.py`, 12 cases, 7 red against the old code.
The suppression ratchet is raised 625 → 628 in the same commit, with the reason for each
of the three new handlers.

### Fixed — the RAG leg was empty on the production vector backend, and nothing said so

`_get_hybrid_retriever` asserted `isinstance(self._vector_store, VectorStore)`. `VectorStore`
is the concrete ChromaDB class; `PgVectorStore` implements the same method surface and
inherits from `object` alone (`__mro__` is `[PgVectorStore, object]`, executed). Production
resolves to pgvector — `resolve_backend(None, "postgresql…")` returns `"pgvector"`, also
executed — so the assert failed on **every** request.

`_rag_artifacts_async` catches `Exception`, logged at **DEBUG**, and returned `[]`. So
`pack.rag_chunks` was always empty, `sources.add("rag")` never fired, and answers were
composed with no documentation context at all — with no counter, no event, no sentence and
no trace span saying so. Live since the 2026-08-28 backend flip, and #263 made `auto` the
code default, which extended it to every fresh install on Postgres.

The assert guarded nothing it could guard: a **nominal** `isinstance` over a **structural**
contract fails exactly when the contract is honoured by a different class. The other two
call sites pass the same object with no check and work.

Both `except` blocks now log at WARNING. Reaching them means the store *raised* — an empty
result is `chunks = []` and never comes through that branch — so returning `[]` still keeps
the vision-§7 graceful degradation while the reason stops being invisible. Writing the test
caught that the sync leg and the async leg carry the same handler and only one had been
fixed.

New: `tests/unit/test_catalog_rag_leg_backend_agnostic.py`, 4 cases, 2 red against the old
code. Its stub carries a `distance`, because `PgVectorStore.query` returns one shaped
exactly as ChromaDB's and the fused path drops any hit without it — a stub without it would
have passed for the wrong reason.

### Fixed — the paid tiers had no token ceiling, and their own descriptions said they did

`4f1a29a0e973` activated `base` ($199) and `scale` ($599) with `daily_token_limit = 0` and
`monthly_token_limit = 0`, where **`0` means unlimited** (`usage_service.py:138` returns
early when neither limit is set). Both rows describe a ceiling in their own `description`
— "$30/month of LLM credit at cost" and "$90/month" — so each row contradicted itself: the
sentence sold a cap, the columns removed one.

Nothing downstream caught it. `USER_DAILY_TOKEN_LIMIT` / `USER_MONTHLY_TOKEN_LIMIT` are
unset in production, `effective_token_limits` takes the strictest **non-zero** of plan and
config, and `trialing` is in `ACTIVE_STATUSES`. A 14-day trial that had paid nothing ran
the agent against the operator's single OpenRouter key with no gate anywhere.

**The numbers are measured, not chosen.** Against production `token_usage` on 2026-09-02:
the `openai/gpt-4o` prompt/completion split is 14 593 199 / 3 768 306 (79.5% / 20.5%), and
gpt-4o lists at $2.50/M prompt and $10.00/M completion (fetched from OpenRouter, not
recalled) — a blend of **$4.0392 per million tokens**. So $30 of credit is 7.43 M tokens
and $90 is 22.28 M; rounded to 7.5 M and 22.5 M, about 1% above the promise, which errs
toward the customer. The blend agrees with the project's own earlier arithmetic:
`test_plan_catalogue_transition` records the retired Pro tier's 15 M tokens as "worth
~$61", i.e. $4.07/M.

The daily cap is one third of the monthly one — 2.5 M and 7.5 M. Measured over 79 real
user-days: median 540 804, p95 2 111 241, max 4 975 830. It therefore sits above p95 and
bounds a runaway loop to a third of the month rather than all of it. The heaviest user-day
on record (≈$20) *would* exceed base's daily cap, and that is the plan's economics rather
than a mis-set number: $30 of credit for a month cannot afford a $20 day.

`test_plan_token_ceilings.py` recomputes the ceiling from the recorded blend and fails if
the constant and its derivation drift apart — the failure mode this pass keeps meeting, of
which `hybrid_min_score = 0.03` was the last example. Planting the original defect
(`monthly = 0, daily = 0` on base) turns 4 of the 9 red.

**What this stands in for.** The mechanism designed for this is already in the schema and
dormant: `b48fcfc1524b` created `llm_credit` — two pockets over one OpenRouter counter, an
`included_grant_usd` that expires monthly and a `purchased_balance_usd` that does not — and
`OpenRouterCreditService.provision` fills it. **Nothing calls `provision`.** Until that is
wired, a token ceiling is what stands between an unpaid trial and an unbounded provider
bill, so it ships now.

Recorded, not fixed here: `estimated_cost_usd` is NULL on all 6 771 production rows,
because `estimate_cost` reads an in-process cache of the `/api/models` HTTP response that
the worker — serving no HTTP — never populates. The operator has no cost figure for any
request ever made.

### Fixed — nobody could create a project, and no code path could grant the right

`User.can_create_projects` defaults to `False` (`models/user.py:26`) and `projects.py:152`
refuses creation without it. The only endpoint calling itself a grant —
`POST /api/projects/access-requests` — sends an email and returns `{"ok": True}`. It sets
nothing. Every visitor who clicked "Get Started Free" hit a waitlist about forty seconds
later, drained by hand. It is the strongest single explanation for one customer and zero
traffic.

It stayed invisible because the integration `conftest` installs a SQLite trigger setting
the flag on **every** insert (`tests/integration/conftest.py:75-79`), so no test in the
suite could reach the wall. The new tests bring their own database for exactly that
reason, and say so.

The right is now granted where the address is proven owned: when email verification
succeeds, and at creation for a Google login, which Google has already verified. Granted
on the **transition**, never on every login — the flag stays a revocation switch, and a
re-grant per sign-in would silently undo an admin's decision. A test holds that line.

Migration `a1c2e3f4b5d6` backfills existing verified users. It is safe as a blanket
`UPDATE` for one reason that will stop being true: no code path could ever set the column
`True`, so `False` on a verified user means "never granted", not "taken away". Its
`downgrade` is deliberately empty — after the fact those rows are indistinguishable from
rows granted by verification, and guessing wrong locks a customer out of their own
workspace.

The 403 now says what to do, and distinguishes the two ways to reach it: an unverified
address is told to verify (with the resend route), a revoked account is told it is not
permitted. "Please request access" was said to everyone while the request endpoint
granted nothing.

`SCN-004` and `SCN-016` updated in the same change. New:
`tests/unit/test_project_access_grant.py`, 6 cases, 3 red against the old code.

### Fixed — the synthesis prompt told the model to pass a truncated analysis off as a complete one

`ResponseBuilder.build_synthesis_messages` is reached from exactly one place: the `else`
branch of the orchestrator's tool loop, entered when the step budget is spent
(`orchestrator.py:1869-1883`). Every answer it builds is therefore, by construction, an
answer the agent stopped working on. The user message it sent said, verbatim:

> Do NOT mention step limits, partial results, or that anything was cut short — present
> this as a complete answer.

`vision.md` §7 lists honesty about partial data as an invariant, `SCN-055` promises "an
honest partial answer plus Continue analysis", and W0/W1 shipped an entire
truncation-caveat workstream. One sentence in the prompt inverted all of it. The honest
fallbacks (`build_partial_text`, `build_timeout_text`) exist but only fire when synthesis
returns nothing at all — when it succeeded, the badge said partial and the text said
finished.

The orchestrator already told the *next* turn the truth (`orchestrator.py:1271-1274`: "The
LAST assistant message was a partial result cut short by the step limit"). Only the reader
was kept from it.

The prompt now says the run stopped at its budget and asks the model to name, in one short
closing sentence, which part of the question it did not reach. It is honest in **both**
directions: when the collected data does fully answer the question the model is told to add
**no** caveat, because a caveat invented for a complete answer teaches the reader to
discount every caveat after it.

A test pinned the sentence as the requirement — `test_prompt_instructs_no_limits_mention`
asserted `"Do NOT mention step limits" in user_msg`. It now asserts the opposite and
carries the reason. New: `tests/unit/test_synthesis_prompt_honesty.py`, 7 cases, 5 red
against the old prompt. `SCN-055` updated in the same change.

### Fixed — hybrid retrieval was an AND-gate, and the floor that made it one was pinned by two tests

RRF gives a document `1/(rrf_k + rank)` **per leg that found it**, and `hybrid_min_score`
is compared against the sum. With `rrf_k = 60` the most a document found by one leg alone
can ever score is `1/61 = 0.01639`. The floor was `0.03`, chosen (RET-R5, Wave 2 T10) to
sit above a rank-30 contribution of `1/90 ≈ 0.0111` — and therefore above every single-leg
hit there is, rank 1 included.

Measured over ranks 1..40 at `rrf_k = 60`: **0 of 40 single-leg documents survived the
floor**, and **82 of 1 600 two-leg rank pairs** — a document had to be found by both legs
*and* by both within about rank 6 (`2/66 = 0.03030` passes, `2/67 = 0.02985` does not).

So a question with no lexical overlap — "how do we decide when a subscription lapses?" —
returned nothing however well the embeddings ranked it, which is the exact case the dense
leg exists for. Compounding it, the BM25 corpus is built only from generated markdown while
symbol bodies go only to the vector store, so code chunks can never be in both legs at all:
the `code_symbol_embed` stage that costs ~2 300 s of every rebuild produced data this gate
made unreachable. (Feeding symbol chunks into the corpus is a separate change.)

A scalar floor on a sum cannot express "rank ≤ N", so the rank cut-off is now a rank
cut-off: **`hybrid_max_rank` (default 30)** drops a document only when *both* legs ranked it
worse than that, and `hybrid_min_score` defaults to `0.0`. Being deep in one leg can no
longer bury a document the other leg ranked first. The cut-off also survives an edit to
`rrf_k`, which the tuned float did not.

An explicit `HYBRID_MIN_SCORE` at or above `1/(HYBRID_RRF_K + 1)` is **refused at boot**
rather than clamped, naming the consequence: at that value the retriever is an AND-gate.
The operator meant something by the number and it cannot be delivered.

Two tests pinned the broken value as correct — `test_retrieval_floor.py` and
`test_cosine_distance_validation.py`, both asserting the floor sits *above* the rank-30
contribution. They now assert RET-R5's actual goal against the mechanism that can meet it,
and both files carry the reasoning so the next reader does not re-derive the old one.
New: `tests/unit/test_hybrid_rrf_floor.py`, 10 cases, 8 red against the old code.

### Fixed — CI was red on `main`, and the reason had nothing to do with any commit

`npm audit --audit-level=high` is a blocking gate by design, so a fresh advisory against a
transitive dependency turns every branch red at once, including `main`. Two advisories
landed against `browserslist <= 4.28.6` (GHSA-c83g-rgw3-j3cx, GHSA-73wf-gq98-2v4g), reached
through `@sentry/nextjs` → `webpack` and `@babel/core`. Deploy to Heroku was consequently
**skipped**, not failed, which is the quieter of the two ways a release can not happen.

Lockfile only — `browserslist` 4.28.2 → 4.28.8, 25 lines each way, no `package.json` change.
`npx tsc --noEmit`, `npx eslint . --max-warnings=0`, `npm run build` and 709 Vitest tests
across 94 files all pass on the bumped tree.

The gate is left blocking. Its comment in `ci.yml` already says what to do when an advisory
has no fix — record the decision, the way `scripts/config_drift.py` records a deliberate
divergence — and this one had a fix.

### Security — a string literal walked the query past SafetyGuard, in read-only mode

`SafetyGuard` checks a copy of the query with comments stripped while the connector
executes the **original**, so stripping is only safe in one direction: removing what the
database ignores is fine, removing what it would execute is a hole in `vision.md` §7 #1.
Two regexes could not tell the difference — `/\*.*?\*/` matched from a `/*` inside one
string literal to a `*/` inside another.

Executed against the shipped code:
`SELECT '/*' AS a; DROP TABLE users; SELECT '*/' AS b` was checked as `SELECT ' ' AS b`
and returned `is_safe=True` in **both** READ_ONLY and ALLOW_DML. Pooled drivers blunt it
(asyncpg refuses stacked statements) but the SSH-exec path pipes the query into `psql` on
stdin, which runs it as a script — and `is_read_only_statement` delegates to the same
function, so the mutating statement was also classified safe to **re-send** after a lost
connection (F-SSH-07).

The fences are now found by one left-to-right scan that also knows the quoting forms;
only the comment branches are replaced and every literal is handed back untouched.

The scan is dialect-aware, because a comment form the engine honours and the guard does
not is an evasion, while one the guard strips and the engine executes is a blind spot.
Both existed: `DROP#\nTABLE users` passed on MySQL, where `#` opens a comment; and
`SELECT 1--2; DROP TABLE users` passed on MySQL, where `--2` is arithmetic and the guard
deleted the rest of the line the server was about to run. `#` is deliberately *not* a
comment on PostgreSQL, where it is an operator character, and dollar quoting is
PostgreSQL-only, since `$` sits inside identifiers and placeholders elsewhere.

Where a dialect is ambiguous the scan keeps text rather than dropping it — leftover text
can only cause a refusal, missing text causes an execution. So block comments are not
treated as nesting (PostgreSQL and ClickHouse nest them) and backslash escapes inside
literals are not honoured: both are false refusals by construction, never false passes.

Dialect facts are the vendors' own lexical references, not recall. 27 cases in
`tests/unit/test_safety_comment_lexing.py`; 12 of them failed against the old code.

### Fixed — the counting tokenizer returned a truncated count, so the chunker stopped splitting

Found while fixing something else, and much worse than the thing it was found under.

`WindowTokenizer` loads a HuggingFace tokenizer to **count tokens and place chunk
boundaries** — never to build model input. A tokenizer loaded from the hub carries the
truncation and padding its author saved, and `encode()` honours both. So the count is wrong
in two directions: truncation makes a long document report the window size instead of its
real length, and padding makes a short one report the window size too.

Measured: **14 149 characters counted as 128 tokens**, and `chunk_document` emitted **one
chunk** for the whole document. After disabling both: 3 040 tokens, 20 chunks, largest
exactly 256 — the window. The previous default model, `BAAI/bge-base-en-v1.5`, happens to
ship no truncation, which is the only reason this stayed latent: a defect whose existence
depended on which model somebody configured.

### Fixed — the chunker was sized for an embedder that never ran

`chroma_embedding_model` defaulted to `BAAI/bge-base-en-v1.5` (768-d, needs the optional
`ml` extra that no shipped install carries) and `embedder_max_tokens = 512` is documented as
"the real tokenizer context window of `chroma_embedding_model`" — true of bge, and it is the
number the chunker sizes to. What embeds is ChromaDB's bundled ONNX `all-MiniLM-L6-v2`,
whose own source does `tokenizer.enable_truncation(max_length=256)`.

Measured over 1 500 production chunks: p50 112 tokens, p90 **490**, max 513 — chunking
respected 512 faithfully — with **434 (28.9%) above 256**, so roughly 9 900 of 34 348 rows
carried a vector built from the first half of their text. The text stays in `document` and
is returned once retrieved; it simply cannot be *found* by the half that was cut. (Counted
with bge's tokenizer, since that was the configured one; MiniLM's would differ, so the
figure is an order rather than an exact value.)

**This is the second attempt at this defect.** Wave 2 (CODEIDX-C1) found chunks targeting
1 500 tokens against a 256-token embedder and fixed it by **raising the embedder** — making
bge the default and declaring 512 authoritative — rather than lowering the chunker. Since
bge never embedded anything here, an ~80% truncation became an invisible ~50% one.

**And its validation lock never ran.** `test_embedder_window_validation.py` opened with a
module-level `importorskip("sentence_transformers")`, so on every shipped install and every
dev machine without the optional extra the entire file collected as one skipped item:
`1 skipped in 0.04s`. The invariant is now asserted without the optional package, and a test
fails if a module-level skip returns.

The embedder's facts (`BUNDLED_EMBEDDING_MODEL`, `BUNDLED_EMBEDDING_MAX_TOKENS`,
`EMBEDDING_DIM`) now live in one leaf module. `EMBEDDING_DIM` was a second declaration of the
same fact, and two homes for one number is the mechanism by which the window and the model
drifted apart. The 256 is **pinned against ChromaDB's own source** by a test rather than
restated in a comment.

Both keys ride `embedding_fingerprint()`, so deploying this enqueues one idempotent,
advisory-locked `force_full` rebuild — **about 3.4 hours of worker time**. That is required,
not incidental: `save_incremental` merges by file, so without it the new boundaries would
reach only files somebody happens to edit.

### Changed — the suppression ratchet is tokenised, because prose hides in two shapes

It counted its own explanations five times in one session. Four were `#` comments; the fifth
was a module **docstring** quoting `except Exception: pass`, which a comment-only strip
cannot see. Handler shapes are now counted over text with comments *and strings* blanked by
token, while the two comment directives are counted from the comment tokens themselves —
each metric from the source that can answer it. Blanking comments alone had zeroed both
directives, since those directives *are* comments.

`except ...: pass` rose 55 → 57, again from the counter becoming more accurate: two handlers
were hidden by a **trailing** comment, where the old regex backtracked around the colon
inside `# pragma: no cover` / `# noqa: BLE001` and never reached the `pass`
(`required_filter_guard.py:257`, `git_tracker.py:84`). The second already declared itself in
the `# noqa` metric while its shape stayed invisible here. Both predate this change and are
recorded rather than edited.


### Fixed — the boot-time honesty check was not honest about one setting

`capability_report` exists because "the operator reading `heroku config` sees a feature
switched on, and nothing ever tells them otherwise" — its own docstring. The
`chroma_embedding_model` claim was that failure mode pointed at itself.

It asked two questions: is the setting non-empty, and is `sentence_transformers`
importable. It never asked **which store is in use**. Production runs pgvector, and
`PgVectorStore._embed` constructs `ONNXMiniLM_L6_V2()` directly (`pgvector_store.py:114-116`)
— it never reads that setting at all. So on pgvector the configured model is ignored
*unconditionally*, and installing the `ml` extra would have made the warning **stop firing
while its condition persisted**. A check that goes quiet without the thing being fixed is
worse than no check, because silence then reads as a pass. Its remedy also named a
re-index, which on pgvector cannot help.

There are now two claims for the one setting, because the backends make different promises
and a single claim has to pick one and be wrong on the other. On chroma the extra is still
the remedy. On pgvector `provided` is `False` unconditionally — the same inversion the
`chroma_server_url` claim already uses for a condition nothing in the image can satisfy —
and the remedy is to clear the variable, with a note that `.[ml]` only hides the line.

The backend is **resolved**, not read: the default is `auto`, so comparing
`settings.vector_store_backend` literally would have matched neither branch and the claim
would have vanished on the default configuration. Resolution failure yields `None` rather
than raising, because an explicit `pgvector` on SQLite raises by design and a boot
diagnostic must never be able to stop a boot.


### Fixed — a reap is a guess, and two places treated it as a fact

Measured in production on 2026-08-31, every timestamp from the database:

| Time | What happened | Evidence |
|---|---|---|
| 22:00:20 | schedule run `745c6ff3` starts (web dyno, in-process) | `indexing_run_events` |
| 22:01:22 | `graph_build` starts | event |
| 22:07:11 | that step is **reaped**; the row flips to `failed`/`REAP_ERROR` | `error_log.last_seen_at` |
| 22:13:32 | the reaper's replacement starts (worker dyno, via ARQ) | event |
| 22:49:08 | `745c6ff3` emits `pipeline_end completed` | event |

The reaped run was never dead. **Two full repo indexes ran concurrently for 36 minutes**
on the process this project documents as SIGKILLed at 1053 MiB against a 512 MiB quota.
The re-enqueue that produced the second one shipped earlier the same day.

Two defects, each sufficient alone:

- **The pipeline's heartbeat was conditioned on `status == "running"`.** The moment the
  reaper flipped the row, the beat stopped matching and the working run could never
  re-assert liveness — the provisional verdict made itself true. The codebase already knew
  the verdict was provisional: `_reconcile_reaped_run` exists to fold a late `pipeline_end`
  into a row the reaper gave up on.
- **The duplicate guard read status**, and status is exactly the field a wrong reap
  falsifies. It now reads `heartbeat_at`, which is what a run writes *while it works* — and
  only the reaper's verdict is treated as provisional. `completed`, `cancelled` and a
  genuine `failed` are statements; treating a recent final beat as life there blocked
  legitimate retries, which the existing coordinator tests caught.

**A beat that matches no row now says so.** A targeted `UPDATE` matching zero rows raises
nothing, and that silence is why the gap behind the 22:07 reap cannot be explained from the
data even now. "Could not measure" is kept distinct from "zero" — warning about a beat you
did not measure is how a real warning gets ignored.

Still open, and stated rather than implied: **mutual exclusion for repo indexing is
per-process only.** `_indexing_locks` is a module-level dict of asyncio locks, while the
entry points span both process types — `daily_knowledge_sync_service` calls the task
directly on `web`, the reaper enqueues to ARQ on `worker`. This pair closes the observed
path, not the general one. A Redis lock was considered and deferred deliberately: its TTL
would have to be renewed by the same beat that failed here, so it would guarantee
exclusion only where exclusion already held.

### Changed — the suppression ratchet counts suppressions, not mentions of them

It counted its own explanations four times in one session, including a comment reading
"getattr rather than `# type: ignore`" that added no suppression at all (mypy: 0 errors).
Each time the response was to reword the prose, which teaches an author to avoid naming a
suppression rather than to weigh adding one.

The rule is now structural: a whole-line comment cannot suppress anything, and
`# type: ignore` / `# noqa` count only where they trail a line of code — on their own line
neither directive suppresses anything in mypy or ruff.

`except ...: pass` rose 53 → 55, and that is the counter becoming **more accurate**: the
old regex needed `except …:` and `pass` on consecutive lines, so a comment between them hid
the handler. Two were hidden (`vector_store.py:43`, `db_index_service.py:128`); both
predate this change, both are defensible, and both are recorded rather than edited.


### Changed — the vector store default resolves by database instead of naming a winner

The condition recorded beside the old `chroma` default — *the code default flips once one
full re-index has reached pipeline_end on pgvector* — is met. pgvector went live in
production on 2026-08-28 (release v285), a full rebuild ran 2026-08-31 08:32–11:57 UTC and
finished `completed`, and `doc_embeddings` holds 34 348 rows for the one project.

The default is now **`auto`**, not `pgvector`, because neither literal serves both cases:

- `pgvector` breaks a fresh `make setup`, which creates SQLite — where the migration that
  creates `doc_embeddings` is a deliberate no-op.
- `chroma` leaves the real deployment on a store written to the dyno's container
  filesystem, wiped on every restart and unshared between `web` and `worker`. That is what
  made `index_repo` complete 16 times in 94 runs.

An explicit value still pins it, and an explicit `pgvector` on SQLite **raises** rather
than downgrading silently: `auto` is how you ask for whatever fits, so naming a backend is
a claim about where the vectors are.

Two things fell out of building it. The decision now lives in a pure `resolve_backend()`,
because constructing `PgVectorStore` opens a psycopg pool and registers the vector type
against a live server — so the choice could not be tested through the factory anywhere
Postgres is absent, which is the entire test suite. And **`auto` means the answer is
written nowhere an operator can read**, so the boot log names it and says whether it was
derived or pinned.

`VECTOR_STORE_BACKEND=pgvector` in production is now redundant rather than a divergence.
It stays set until this ships — unsetting it against a `chroma` default would move the
whole knowledge layer back onto the dyno's local disk — and the `config_drift` entry
records that, with the measurement behind it.


### Fixed — three background routers spent tokens that reached no table

A rebuild makes hundreds of LLM calls (`generate_docs` alone ~758), and none of them were
recorded. The customer's usage screen understated what their account actually spent, and
the number it showed was the chat path alone.

The reason they were skipped is the interesting half: `DbUsageSink` did two jobs at once —
**record this call** and **refuse the next one** — and only the first is wanted here.
Wiring the existing sink in would have fixed the count and started halting rebuilds for an
account merely over its allowance, trading a wrong number for a stopped product. So `gate`
became a flag on the one sink rather than a second class: two objects with identical
recording drift apart at the recording, which is the half that must not.

`build_metering_sink()` records and never refuses. It is bound **per run**, not per object:
`DocGenerator` is a module-level singleton and the owner differs by project, so mutating
its router in place would attribute one project's rebuild to whoever started last —
`with_router()` returns a copy instead. `CodeDbSyncPipeline` is constructed fresh at all
four call sites, so it mutates safely; the difference is why one needed a clone and the
other did not.

Where the owner cannot be resolved the run continues **unmetered and says so at WARNING**.
Bookkeeping does not get to decide whether an index runs.

### Fixed — switching off budget enforcement also switched off the counting

`code_db_sync_pipeline` built its usage sink inside `if settings.sync_budget_enforcement_enabled`.
That flag answers one question — may this sync be refused for an owner over budget — and it
was silently answering a second.

The outer check was also redundant: `preflight_owner_budget` reads the flag itself and
returns the owner either way, so it added nothing to the refusal and held only the defect.
The refusal stays under the flag; the sink no longer does, and takes the metering variant
when enforcement is off — a gating sink under a flag that says *do not refuse* would still
halt the run mid-way, which is the refusal the flag just declined.

The claim underneath is asserted rather than read: `budget_exceeded()` can only become
non-null inside `if self._gate:`, so the refusal cannot reappear a level deeper at the
pre-summary check. The test is paired — the gating sink **must** report the breach — because
`observe` swallows its own exceptions and a mock that never arrived would leave the metering
half looking correct for the wrong reason.


### Added — buying LLM credit, which had a webhook but no way to start

`_credit_top_up` handled the completed payment; nothing created it. Half a path with no
other half, and it would have stayed invisible until someone tried to buy credit.

`POST /api/billing/topup` opens a one-time Checkout. Three things it does deliberately:

- **`mode="payment"`**, not `subscription`. Sent as a subscription a $50 credit purchase
  becomes a recurring charge — and `mode` is also what the webhook reads to tell a top-up
  from a plan.
- **No amount is sent.** The price carries `custom_unit_amount`, so Stripe's page asks the
  customer for the figure. That is what makes "we take no margin on API tokens" literally
  true rather than true of a pack size we chose, and it is why the webhook credits
  `amount_total` instead of anything we requested.
- **Metadata goes on the PaymentIntent too.** A refund or dispute arrives long after the
  session is gone, and those events carry the intent.

It refuses with 400 until the account has a provisioned key: crediting a balance with
nothing to spend from takes the money and grants nothing.

Config gained `stripe_price_base`, `stripe_price_scale` and `stripe_price_credit_topup` —
it knew only the retired `pro` and `team`. Live/test separation lives in the env because one
column cannot hold both, and a mode mismatch surfaces as `resource_missing`, which reads as
"product deleted" rather than as the configuration error it is.

Live-mode products and prices now exist: `base_monthly` $199, `scale_monthly` $599,
`credit_topup` $10–$2 000. The Scale figure is still the placeholder standing in for
"500 or 600" and is two commands to change while no sale has happened.

### Fixed — an entitlement provider could leak from one test into every test after it

One integration test failed in a full run and passed alone. The reading that costs nothing
is "flaky"; the truth was that `app.entitlements` holds one provider per process — correct
in production, where it is installed once at start-up — with a hand-written reset in three
test files. A forgotten one leaves every later test facing a 402 it never asked for, and it
surfaces anywhere except where the mistake is.

The reset moved into `conftest.py` as an `autouse` fixture, where forgetting it is not
possible.

The pair that guards that fixture lives in its own file, and that is the point: the first
version sat in `test_entitlements_seam.py`, which has a local `autouse` reset of its own, so
it passed with the conftest fixture deleted and guarded nothing. Verified by deleting the
fixture and watching the second test go red.

### Added — a verify endpoint, so the redirect stops being a dead end

Stripe redirects the moment the card clears; the webhook lands when it lands. In between the
customer is on a success page and the database knows nothing about their payment.
`POST /api/billing/verify` performs exactly the writes the webhook would and lets the
idempotency ledger arbitrate.

A safety net, never the primary path — a customer who closes the tab is served by the
webhook alone, and code that grants on the redirect is the failure this design exists to
avoid. The docstring says so, and a test asserts the docstring says so, because the next
reader's temptation is to drop the webhook once this exists.

Ownership is the load-bearing check: without it any authenticated user who learns a `cs_…`
id claims someone else's purchase. A wrong-owner session and a missing session answer
identically, so the response is not an oracle for which ids exist — asserted by comparing
the two messages rather than by reading them.

The Stripe exception is **imported** rather than read off the configured client. Reaching
through `_stripe()` for it coupled the handler to whatever that returns, and made it
uncatchable the moment a test substituted a double: `TypeError: catching classes that do not
inherit from BaseException`. The class does not depend on the api_key.

### Fixed — the pricing page would have advertised a checkout that cannot complete

Found by asking what the tier migration does on deploy rather than by reading the diff.
Activating `base` and `scale` makes `/api/billing/plans` return $199 and $599 while their
`stripe_price_id` is null until live-mode prices exist — so the public, indexable pricing
page would show both numbers next to a button answering
`400 Plan 'base' has no Stripe price configured`. Not merely reachable: advertised.

`list_plans` now returns only what can be bought. `is_active` was never sufficient; a free
plan is exempt, because there is nothing to charge and therefore no price to have.

And the other half, which is the same rule from the other side: `PricingTable.tsx` carried
`FALLBACK_PLANS` quoting $0/$49/$199 for the three tiers retired the same day. Nothing
would have failed — the page would simply have lied. The fallback no longer quotes a price
at all: a self-hosted install has no tier to sell, so it describes the build instead.

While fixing it: `seats: 0` rendered as "0 seats", which reads as a plan nobody can use. `0`
means unlimited here as it does for every other limit in this codebase, and the
self-hosted entry is precisely the one carrying it.

### Added — per-account OpenRouter credit: two pockets over one counter

The billing model gives every account $30 of LLM credit at cost ($90 on Scale), tops it up
pay-as-you-go, and takes no margin on tokens. Implementing it moves the meter off our own
broken estimator and onto the account's own OpenRouter key: `estimate_cost` reads an
in-process cache of the `/api/models` route, which the worker — where most LLM calls happen
— can never populate, which is why `estimated_cost_usd` was 0.00 on all 6 771 rows. With a
per-account key, OpenRouter counts and we read.

**OpenRouter has one counter; the model has two pockets.** `limit`, `usage` and
`limit_remaining` describe a single spend ceiling. The included allowance expires monthly;
purchased credit does not, because the customer paid for it separately. `llm_credit` holds
the split, with `usage_at_period_start` as the hinge — OpenRouter's `usage` never resets by
design, so "spent this period" is a subtraction against a stored watermark.

**Spend depletes the included pocket first, and that ordering is not a preference.**
Reversed, a customer who spent $10 of a $30 allowance while holding $50 of bought credit
would end the month with $40 instead of $50 — $10 taken for nothing. A test states it as
that number rather than as a principle.

Money is `Numeric`, not float. mypy caught `Mapped[float]` over a `Numeric` column, which
is a lie the driver corrects at runtime; `0.1 + 0.2 != 0.3` in binary and a balance drifts
by cents over a year.

**Two Stripe events that must not be confused.** `invoice.paid` rolls the credit period only
on `billing_reason == "subscription_cycle"` — it also fires for the first invoice, which
checkout already granted, and for every mid-cycle proration, so a customer who changed plan
four times would otherwise be handed four months of allowance.
`checkout.session.completed` arrives for both a subscription and a top-up, separated by
`mode`; the amount is read from `amount_total` rather than from what we requested, because
`custom_unit_amount` is how "no markup" is expressed and lets the customer name the figure.

**A top-up never raises.** The charge has already succeeded, and raising would make Stripe
retry a payment that cannot be un-taken. The failure path logs at ERROR with the amount and
session id — `PAID BUT NOT CREDITED` — because that is money paid and not granted, and a
human has to finish it.

Error bodies are never echoed: OpenRouter's failure payloads can carry the key, and an
exception message quoting one would put a spending credential into every log downstream.

### Fixed — the credential rotation sweep assumed every primary key is called `id`

Adding `llm_credit.key_encrypted` turned the derived-coverage guard red, exactly as
designed: a `_encrypted` column the sweep does not carry becomes unreadable the moment the
old key is dropped, and for this column that means the account can make no LLM call at all.

Registering it surfaced the second half. `credential_rotation` ordered and reported by
`model.id`, and all six models it covered until now happened to have one — so the
assumption read as a property of models rather than of those six. `LlmCredit` is keyed on
`user_id`, one row per account, and the sweep failed with
`AttributeError: type object 'LlmCredit' has no attribute 'id'`. It now asks the mapper for
the primary key. The crash was the good outcome; the alternative was a sweep that silently
skipped a spending credential.

### Changed — plans: base $199 and scale $599, replacing free/pro/team

The old catalogue priced token allowances above the tier: Pro at $49 included 15M tokens
worth ~$61, Team at $199 included 75M worth ~$306. Measured 2026-08-31, and invisible until
then because the cost estimator had never returned a number.

The new one prices what costs money. Measured on the single production project: 295 MB of
index for a 9 981-file repository and 91.7 worker-hours in August, of which **33.9 went to
re-indexing the schemas of three connections** — which is why data sources are a tier axis
and not a free extra, and which corrects the same day's audit recording connections as
"marginal cost ≈ 0". That was true of storage and false of compute.

Old rows are **deactivated, not deleted**: a live subscription may still reference `pro`.
`get_plan` deliberately does not filter on `is_active` while `create_checkout_session` does
— a retired plan must still resolve and must not be purchasable, and that asymmetry is now
held by a test.

Stripe products and prices exist in **test mode only**: `base_monthly`, `scale_monthly`, and
a `credit_topup` price using `custom_unit_amount` ($10–$2 000, preset $50). Live mode waits
on a final price, because changing one after the first sale is dearer than deciding it now.

### Fixed — eight seams in a Stripe integration that had never executed

`STRIPE_SECRET_KEY` has never been set, so none of the billing code has ever run. Every
defect below is latent: it would have appeared for the first time on a real payment.
Reviewed against `sheleg-dev:stripe-billing` and Stripe's own documentation.

- **The API version was not pinned.** `_stripe()` set only `api_key`, so the account's
  default governed and response shapes moved on Stripe's schedule. Now
  `STRIPE_API_VERSION = "2025-09-30.clover"`.
- **The subscription period was read from the wrong object.** It moved onto the
  subscription ITEM in `2025-07-30.basil`; the old top-level fields return nothing and
  `_ts_to_dt(None)` stores NULL without an error. `_period_from()` reads the item, falls
  back to the top level for subscriptions created under older versions, and answers
  `(None, None)` rather than raising when a payload has no items.
- **`billing_mode` was inherited rather than chosen.** The choice cannot be reversed and
  was being made by whichever API version the account happened to sit on. Now
  `flexible`, explicitly.
- **Metadata was written once.** `subscription_data` carried only `trial_period_days`, so
  the subscription knew no `user_id` — and session metadata does not propagate. Every
  renewal invoice a year from now would arrive with `_find_by_customer` as the only link.
- **Nothing stopped a second subscription.** `_active_subscription_id` now guards before
  the money moves; `trialing` counts as live, because a trial is a subscription that will
  bill.
- **`success_url` carried no session id**, so the window between the redirect and the
  webhook could not be closed at all. `{CHECKOUT_SESSION_ID}` is appended.
- **A signature failure answered 500**, which tells Stripe to retry forever. A wrong
  signing secret is a deploy that is broken now: it answers **400** and logs which setting
  to look at, without echoing the detail into an oracle.
- **There was no reconciliation.** `BillingService.reconcile()` re-reads Stripe and repairs
  drift, wired into the 24-hour maintenance loop. Its load-bearing guard: rows with no
  `stripe_subscription_id` were never Stripe's — comped plans, manual grants, the free
  tier — and cancelling them because Stripe has never heard of them would be a
  self-inflicted outage.

Three things the code already got right are now pinned by tests so a refactor cannot lose
them: the idempotency claim is taken before the work and released on failure; the
signature is verified against the raw body; and `invoice.paid` does not grant product,
which makes the `billing_reason` trap — four months of product for four proration
invoices — structurally impossible here.

### Added — an entitlement seam, so billing can leave the open-source build

The repository is public and MIT-licensed. The commercial layer is meant to live outside
it while the product keeps working for anyone who clones it.

Measured before designing: **four call sites** ask an entitlement question, and they ask
two things — may I create another project, may I create another connection — plus
`usage_service`, which asks what the token ceiling is. Three methods is the whole surface,
which is why this is a seam rather than a rewrite.

`app/entitlements` defines that protocol and a permissive default. A build with no
commercial layer answers yes to every quota and `0 = unlimited` to every ceiling, because
a product that fails closed on a missing billing package is one nobody can clone and run.
The cloud image registers its provider at start-up and degrades to permissive if that
fails — an outage caused by the component whose job is collecting money for uptime is a
bad trade.

**Metering deliberately stays.** `usage_service`, `token_usage` and `usage_sink` are
imported by eight modules including the LLM router and the chat path; knowing what you are
spending is not a commercial feature. A test fails if that ever changes.

`QuotaExceededError` moved to the protocol module **verbatim**. The first version of this
change invented a narrower signature and left the original class in place — two classes of
the same name, with the routes catching one and the service raising the other, which
surfaces as a 500 instead of a 402 the first time a paying customer hits a limit. mypy
found four call sites passing the fields the invented version had dropped.

`# noqa` ceiling 129 → **130**, not 132: two of the three additions came from
`global _provider` in the registry, and the suppression ratchet asking whether they were
worth recording was the right prompt — the provider is held in a one-slot dict and needs
no suppression at all. `except Exception` 618 → 621, each named individually.

## [1.17.0] - 2026-08-31 - Intelligence, ingestion and observability: what the measurements found

**Release summary.** No new product surface. Every entry below is a defect found by
measuring production rather than by reading code, and the range is unusually wide because
`[Unreleased]` was never drained when `[1.16.0]` was cut — entries here date from
2026-06-25 onward, and `v1.16.0` carries no tag at all. That is stated rather than tidied
away: this release is the first tagged point since `v1.15.1`, 192 commits back.

The load-bearing ones, each with the number that found it:

- **The required-filter guard enforced 1 predicate out of 159.** 59 were unsatisfiable
  across 57 tables and 98 were vacuous, because the predicate is LLM prose and the parser
  expected bare SQL. Replayed over 865 real production queries: 392 passed before, 712
  after.
- **IMPORTS edges were structurally impossible for PHP and Ruby** — 28 033 parsed imports,
  0 edges. Now 17 148, measured in production.
- **Code-symbol vectors were dropped in batches of 200**, silently, because three ids out
  of 25 538 exceeded a `varchar(512)` column and the batch write is one statement.
- **57 million tokens were burned and 0 were counted**, so no budget could ever fire.
  Fixing it surfaced a live block, recorded on the board rather than worked around.
- **A repo index enqueued directly had no run row**, so a 12 091-second rebuild was
  invisible to the reaper, the heartbeat, the history and the duplicate guard.
- **The progress bar went backwards and then sat at 100% for two and a half hours.**

Migrations: `1d72054cd637` (doc_embeddings/pgvector), `7a8925ee9104` (token backfill),
`451d6ca545f5` (id length). Head `451d6ca545f5`.
### Fixed — the progress bar went backwards, then sat at 100% for two and a half hours

Read from the journal of a live rebuild (run `3a0fdd16`, 2026-08-31), which is what an
operator watching it would have seen:

    graph_build          86%
    code_symbol_embed    86%   ← 26 minutes, no movement: the step was in no manifest
    analyze_files        36%   ← backwards, from 86
    cross_file_analysis  50%
    graph_db_bridge     100%   ← 100%, with 2.6 hours of `generate_docs` still to come

Two causes. `code_symbol_embed` — 2 300 s measured on the 9 981-file repository — appeared
in no manifest, and `RunCoordinator._record` journals an unknown step without touching
`current_step`. And the manifest's ORDER bore no relation to execution: flag-gated steps
were appended after the unconditional ones, while `progress_for` weighs the manifest
prefix up to the completed step's position.

`index_repo` is now one ordered list whose entries carry their own gate, in the order the
journal shows the pipeline running them. Progress is monotonic and ends at 100%:
3 → 10 → 13 → 17 → 20 → 27 → 33 → 43 → 53 → 60 → 63 → 90 → 93 → 97 → 100.

The order comes from the journal, not from the source file: several steps are emitted from
helpers defined far from where they are called, so reading line numbers gives a different
and wrong answer.

Separately, the frontend had a label for none of the flag-gated steps, so a run spent 12
minutes in `graph_build` and 26 in `code_symbol_embed` displaying the raw key — the
fallback is `|| task.currentStep`, which never looks broken enough to report.

Both are held by tests rather than by lists: every emitted step must be in a manifest or on
an explicit journal-only list with its reason, progress must never decrease and must end at
100, and every manifest step must have a label. The label scan's first regex was
`[a-z_]+`, which silently dropped `bm25_build` — a key scan that loses keys reports a pass
it never performed.
### Fixed — the caller list padded itself to the cap with matches from another application

After #247 the bridge attaches caller refs where it attached none, and the head of each
list is right — `Coupon` gets `ensureCusDevCouponAvailable` and `isCouponAlreadyApplied`
from `CouponRepository.php`. The tail was not: `handle` from
`sendmail/app/Services/Workspaces/AddWorkspaceMember.php` reached a `Coupon` entity living
under `api/app/…`, matched on a method name generic enough to appear in any codebase.

Every ref carries `confidence: 0.3` (`_CONF_NAME_ONLY`), so the sort key
`(confidence, -depth)` collapsed to depth alone and `_max_callers=10` filled the remainder
with whatever the name matched. Production: 377 refs across 54 entities, **29 of them at
exactly 10** — truncated, so the noise displaced nothing and nothing displaced the noise.

Proximity — leading path segments shared with the entity's own file — now joins the sort
key between confidence and depth. Confidence still leads: a resolver that proved an edge
outranks one that matched a name, however close it sits.

And a ref that is **both** name-only **and** in a different top-level directory is dropped
rather than demoted. Demotion does not help when the cap is the problem: with ten slots
and four genuine callers, a demoted ref still occupies slot five. In a repository holding
several applications the first path segment is what separates them, so a name-only match
across that boundary carries no evidence at all — while a *resolved* edge across it is a
real dependency and survives.

With no anchor files there is no proximity signal, and nothing is dropped: a missing input
must not become a missing answer.

### Fixed — code-symbol vectors were dropped in batches of 200, silently

Production, 2026-08-31, during the first full rebuild after the PHP extraction fix:

    code_symbol_chunker: failed to upsert 200 chunks for project 38856e63
    psycopg.errors.StringDataRightTruncation: value too long for character varying(512)

`doc_embeddings.id` was `String(512)`. The id is
`f"sym:{rel_path}:{symbol.uid}{suffix}:{chunk_idx}"`, and `symbol.uid` already opens with
that same path (`{lang}:{path}:{kind}:{scope.}{name}` since SYMBOL_UID_SCHEMA 2) — so the
path is counted twice.

Measured against the real repository: 25 538 symbols, of which exactly **three** produce
an id over 512, the longest 518. Three is not the damage. The flush is one
`INSERT … SELECT unnest(…)` per batch, so a single oversized id fails the whole statement
— which is what `failed to upsert 200 chunks` means, and 199 innocent vectors went with
each one. The chunker catches the failure and logs a WARNING, so `code_symbol_embed`
reported success throughout.

Widened to `Text` rather than de-duplicating the path: changing the id would leave the
old rows as unreachable duplicates until a clean rebuild, because an incremental run
merges by id — trading a loud failure for a quiet one. Text carries no storage or lookup
penalty over varchar in Postgres, and the only real bound is the btree entry limit
(~2 704 bytes), far above anything a path produces.

The batch remaining atomic is deliberate, not an oversight: a per-row write measured
167 ms of fixed cost each, which is why the write batch exists at all.
### Fixed — a repo index enqueued directly had no run row, so nothing could see it

`run_repo_index_task`, the ARQ entrypoint, called `tracker.begin()` and nothing else when
no `wf_id` was handed in. The manual HTTP route mints an `IndexingRun` through
`RunCoordinator` before enqueueing and the daily sync mints its own, so both are visible;
the direct enqueue path was not — and that is the path `reconcile_embeddings` uses, so
every deploy-triggered `force_full` rebuild ran with no row behind it.

Measured in production on 2026-08-31: a 12 091-second rebuild ran to completion —
`graph_build` alone took 799 s and produced 67 527 edges — while
`status IN ('running','queued')` returned zero rows throughout.

Four mechanisms need that row and all four were blind: `StaleRunReaper` scans it for
stalled work (and, as of this release, re-enqueues from it), `RunCoordinator.step` writes
`heartbeat_at` onto it, `/api/projects/{id}/sync-history` lists it, and
`RunAlreadyActiveError` deduplicates on it. The re-enqueue fix shipped in this same
release therefore did not cover the case that motivated it.

The path now mints the run with `trigger="queue"`, returns rather than starting a second
rebuild when one is already active, and — if the row cannot be written — falls back to the
bare workflow it used before, because the row is bookkeeping and the index is the work.

### Fixed — a reaped repo index was destroyed and never put back

`StaleRunReaper` flips a stalled `running` row to `failed` and catalogs it, and nothing
re-enqueued the work. For most kinds that survives — the nightly cron re-runs them within
24 hours. For `index_repo` it does not, because two mechanisms built separately meet at a
seam.

`reconcile_embeddings` advances the `embedding_fingerprint` marker **immediately after
enqueueing**, not after the rebuild finishes. So a deploy that restarts the worker twelve
minutes into a 3.5-hour `force_full` rebuild leaves a marker asserting the rebuild
happened. Nothing re-enqueues it afterwards: not the reconcile, whose fingerprint now
matches, and not the nightly cron, which runs `force_full=False` and therefore cannot
rebuild what only a clean run rebuilds. The loss is silent and permanent.

That seam became load-bearing in this same release, when `GRAPH_EXTRACTION_SCHEMA` joined
the fingerprint: an extractor fix now depends on exactly the rebuild a deploy can swallow.

The reaper now re-enqueues an `index_repo` it kills, inheriting `force_full` from the
run's own `meta_json` so a rebuild comes back as a rebuild rather than as an incremental
run that would look like recovery and fix nothing. Bounded by
`REAPER_REQUEUE_MAX_ATTEMPTS` (2) inside `REAPER_REQUEUE_WINDOW_HOURS` (6), counted from
runs actually carrying the reap marker — a run failing on its own merits is a different
fact and must not spend that budget. An unreadable count returns the bound rather than
zero, so a failure to count cannot uncap the retry.

Scope is deliberately narrow: `db_index` and `code_db_sync` are short and covered by the
nightly sync, and re-enqueueing everything would multiply LLM cost on the
memory-constrained worker. `REAPER_REQUEUE_ENABLED` switches off a real cost, not a
phantom one — `run_repo_index` runs `generate_docs` through an LLM.

The re-enqueue never raises. The reap IS the recovery, and one that aborted partway would
leave `running` rows unreaped and the UI spinning — the state the reaper exists to end.

### Added — an extractor change now rebuilds the graph by itself

`GRAPH_EXTRACTION_SCHEMA` (`app/knowledge/ast_parser.py`) joins the embedding
fingerprint beside `SYMBOL_UID_SCHEMA`, so a deploy that changes what the extractors
READ enqueues one idempotent, advisory-locked `force_full` rebuild at startup.

It is needed because `save_incremental` merges by FILE: an incremental run re-reads
only what changed, so an extractor that starts seeing PHP call sites or resolving a PHP
`use` statement reaches only the files somebody happens to edit. Everywhere else keeps
the previous extractor's result — which for those languages was nothing — and no signal
distinguishes an absent edge from an edge that was never possible.

Deliberately separate from `SYMBOL_UID_SCHEMA`: a symbol keeps its identity while every
edge around it changes, and bumping the UID constant to force a rebuild would leave the
next reader hunting a UID change that never happened. Both extractor fixes before this
were re-indexed by hand; that is the step it retires.

### Fixed — IMPORTS edges were structurally impossible for PHP and Ruby

Production recorded **28 033 imports and 0 IMPORTS edges**. The count came from a log
line, so nothing contradicted it: the parser was finding the imports and the resolver
could not turn one into a path. Two independent failures, either of which alone was
enough.

`_parse_import` dispatched on the language and had no branch for PHP or Ruby, so both
fell to the generic fallback, which stores **the whole statement** as the module —
`use App\Models\User;`, keyword and semicolon included — and leaves `imported_names`
empty. `_resolve_imports` only emitted an edge when a name was present, so the count
would have been zero even with perfect path resolution.

`_candidate_module_paths` knew a Python dotted module, a relative JS/TS path, and a
slash path tried against `.ts/.tsx/.js/.jsx/.py`. A PHP namespace carries neither a dot
nor a slash, so `App\Models\User` took the Python branch and produced the candidate
`App\Models\User.py` — a filename containing backslashes. Ruby's `require 'foo/bar'`
took the slash branch and was tried against every extension except `.rb`.

Now: PHP `use` (including `use A\B\{C, D}`, `as` aliases and `use function`) and Ruby
`require` / `require_relative` are parsed properly, and a module that no direct
candidate matches is resolved by **path suffix** against the repository's own file
list. Suffix rather than convention: "`App\` means `app/`" is PSR-4, which is a claim
about someone else's composer.json, and the repository already knows where its files
are — `Illuminate\Support\Facades\DB` resolves through
`vendor/laravel/framework/src/…`, which no convention predicts.

Two bounds, both paid for previously. Ambiguity resolves to **nothing** rather than
fanning out — a wrong edge is worse than a missing one because it is believed — with
the importing file's own extension as the tie-break, so a `use` statement in a `.php`
file does not reach `app/models/user.rb`. And a nameless import (Ruby's `require`)
contributes at most `_MAX_IMPORT_FANOUT` edges to the target's top-level symbols; an
unbounded fan-out is what turned `graph_build` into a forty-minute step once already.
### Fixed — the required-filter guard could not read the predicates the system writes

`code_db_sync.required_filters_json` is written by an LLM, and the tool description
asking for it gives this example verbatim:

    {"status": "= 1 (processed only)", "deleted_at": "IS NULL (exclude soft-deleted)"}

`_predicate_to_regex` took everything after `=` — the parenthetical commentary included
— and escaped it into the pattern, producing

    was_handled\s*=\s*1\ \(processed\ only\)\b

which no SQL can satisfy. Anything it failed to parse fell back to a bare `\bcol\b`
presence check, which a mention in the SELECT list satisfies. Measured against
production: **159 predicates configured, 1 enforced correctly** — 59 unsatisfiable
across 57 tables, 98 vacuous. After the fix: **141 enforced, 0 unsatisfiable**, 18
skipped because they are prose instructions ("filter by specific plan categories")
rather than conditions.

The cost, measured in two real requests. Trace `2e94da9c` (08-17, 358 s, timed out):
each of its eight queries hard-failed the guard twice, paid ~23 s of LLM repair that
could not possibly succeed, and was let through on the third attempt by the degrade
rule. Trace `ab858d0f` (08-27, 269 s, failed): the same loop consumed ~190 s of 269,
while the database work inside it totalled **1 second** — `execute_query` took 0.1 s
six times over.

Worse than the latency: on the third attempt the user was told the answer was returned
WITHOUT the required filters and that totals may include soft-deleted rows. The query
said `p.was_handled = 1 AND p.deleted_at IS NULL`. A false warning is not a small
error — it teaches the reader to discount every warning the system emits.

Three rules now hold:

- **Parse from the left.** Operator, then operand; a tail is accepted only when empty
  or wholly parenthesised. `= 'pending' or 'completed'` is a disjunction this cannot
  express, so it is not enforced rather than half-enforced.
- **A bound is satisfied by any narrowing of the column.** `created_at >= '2023-01-01'`
  states which rows are valid, so a six-month window satisfies it and `status = 2`
  satisfies `BETWEEN 1 AND 5`. Demanding the literal value would false-block nearly
  every question, since most ask about a recent period.
- **An unenforceable requirement is not claimed as checked.** It is skipped, counted in
  `required_filter_unenforceable_total`, and still reaches the model as prompt context.

Equality checks now tolerate what SQL actually writes: an alias (`o.was_handled`),
backticks, `TRUE` for `1`, and `'1'` for `1` — while `prev_was_handled` still does not
satisfy a requirement on `was_handled`.

Fixed at the source too: the analyzer's tool description asked for the broken shape and
now demands a bare SQL predicate, naming the operators that can be checked.

The existing suite passed throughout, because every predicate in it was already clean
(`= 1`, `IS NULL`) — a shape the writer does not produce. The new tests are built from
the prose shapes production actually stores.

### Fixed — an empty result was reported as missing columns, blaming the query

All seven `stage_validation` failures in production carry the same message, and it is
the largest single category of span failure in the system. At least two are provably
false. Paired with the query the agent produced in the same trace:

    plan wanted  ['data_revenue']
    agent ran    SELECT ROUND(SUM(p.amount) / 100, 2) AS data_revenue, …

    plan wanted  ['purchase_count', 'purchase_date', 'revenue_usd', 'virtual_number']
    agent ran    SELECT DATE(p.created_at) AS purchase_date,
                        pn.phone           AS virtual_number,
                        SUM(p.amount)/100  AS revenue_usd,
                        COUNT(*)           AS purchase_count  FROM …

Every alias is exactly what the plan asked for. **The plan was right and the agent was
right; the validator was wrong.**

`mysql.py` and `postgres.py` both derived their column list from `rows[0].keys()` and
returned `QueryResult(row_count=0)` — with no columns at all — when nothing matched.
`StageValidator` compared the expected names against an empty set and called all of
them missing. A correct query that legitimately matched zero rows failed after up to
ten LLM calls and four minutes, blaming columns it had in fact selected.

Three changes, two of them different in kind:

* Both connectors now report the columns the cursor knows regardless of rows — MySQL
  through `cur.description`, Postgres by preparing the statement before fetching so
  `get_attributes()` can answer. SQLite and ClickHouse never had the defect.
* `StageValidator` no longer treats "no metadata to check against" as "the check
  failed". Whether emptiness is acceptable is what `min_rows` decides, and it is
  evaluated separately. **Unverifiable is not violated.**

Verified against a real PostgreSQL rather than a double, because the Postgres change
broke eight existing tests and adjusting them first would have fitted the tests to
unverified code:

    EMPTY    -> columns: ['alpha', 'beta']  rows: 0
    NONEMPTY -> columns: ['alpha', 'beta']  rows: 1

Only then were the doubles updated: they modelled `conn.cursor` and had to learn
`prepare` → `get_attributes` → `cursor`. A double that models the older shape passes
where production cannot. The parameter-binding assertions were re-pointed, not
weakened — numbered placeholder in the SQL, value passed separately, never
interpolated.


### Fixed — 57 million tokens were burned and 0 were counted, so no limit could fire

Measured over the whole `token_usage` table on 2026-08-28:

    rows                    6 479
    sum(prompt_tokens)     53 089 902
    sum(completion_tokens)  4 315 660
    sum(total_tokens)               0

Three links, each innocent alone:

1. **No adapter reports `total_tokens`** — all three build `usage` from `prompt_tokens`
   and `completion_tokens` only (`openrouter_adapter.py:213`, `openai_adapter.py:209`,
   `anthropic_adapter.py:226`). Not an OpenRouter quirk; every provider.
2. **The router read the missing key with a `0` default**, passing a number rather than
   an absence.
3. **`record_usage` derives the total only from `None`** (`usage_service.py:40`), and
   `0` is not `None` — so the fallback never ran and a zero was stored.

`check_budget` sums exactly that column (`usage_service.py:78, :84`), so
`USER_DAILY_TOKEN_LIMIT`, `USER_MONTHLY_TOKEN_LIMIT` and every plan-derived entitlement
compared a real limit against a permanent zero — with `BILLING_ENABLED` on. The
post-call gate meant to stop a runaway agent run could not fire either.

Fixed in the **router**, not in the three adapters: it is the single funnel every
provider passes through, including the next one added. A provider that reports its own
total keeps it — prompt caching makes the billed total differ from the sum, and the
provider is the authority on what it charged. A test fails if any adapter stops
reporting the parts, since the derivation would silently return to zero.

**The history is restored rather than restarted.** The parts were never lost, only the
sum was never written. Verified against production inside a transaction and rolled
back:

    before  rows=6771  total=0           prompt=53 746 977  completion=4 467 961
    after   rows=6771  total=58 214 938   still zero=15
    a second run would touch 0 rows

The 15 that stay zero are genuinely empty usage rows — a failed call, an unsinked
stream — and are left alone rather than invented. Starting the count from deploy day
would have granted every user a silent amnesty for the current month.

`estimated_cost_usd` was `null` on all 6 479 rows: the sink passed `None` while the
estimator already existed, wired only into the four `chat.py` call sites that cover a
request but not the per-LLM-call sink, which fires far more often. Now wired, and
deliberately unguarded — `observe` already wraps its body in a broad handler and the
router wraps the `observe` call in another, so a third would be a suppression that
suppresses nothing. The silent-degradation ratchet caught that attempt and was right to.


### Fixed — nothing calls a class, so the code↔DB lineage walked an empty set

`graph_db_bridge` answers "who uses this model" by walking CALLS edges backwards from
the entity's symbol. It resolved that symbol by `(entity.name, entity.file_path)`,
which for `class CatalogPhoneNumber` finds the **class** — and a call resolves to the
METHOD being called, never to the class that owns it.

Measured in production on 2026-08-30, after call extraction was repaired:

    CALLS edges pointing at a class symbol       0
    CALLS edges pointing at a method/function   45 832
    model classes 26, with any inbound edge      0

    graph_db_bridge: "Attached 0 caller refs across 179 entities"

**The thin call graph was the obvious suspect, was fixed first, and was not the cause.**
`code_graph_edges` went 2 134 → 50 379, PHP coverage 4.4 % → 42.1 %, and `caller_refs`
stayed at exactly 0. That is what proved the two unrelated — the zero would have
survived a perfect call graph, and only a run could tell the difference.

The class's methods now join the anchor set, through the graph's own `members_of`
rather than a hand-rolled scan. Widening is by `parent_uid`, not by file: two classes
can share a file, and attributing one's callers to the other is a wrong answer rather
than a gap.

Also corrected here, plainly: the entity list was briefly read as garbage on the
strength of its first five rows — `b`, `l`, `n`, `o`, `r`, extracted from a minified
vendor bundle. Single-character names sort first. **161 of the 179 entities are real
Laravel models**; 18 come from vendored JavaScript and are a separate, smaller issue.


### Fixed — a name that matches everything resolved nothing, and said so 4 361 times

Making PHP calls extractable (previous entry) took `graph_build` from **22 seconds to
over 40 minutes without finishing**, writing no edges at all. The fix was correct; it
uncovered an unbounded fan-out underneath that had been harmless only because there
were almost no PHP calls to resolve.

`_resolve_call` fell back to a global name match and emitted **one edge per candidate**,
with no bound. The distribution explains the rest — measured on the one real customer
repository, 25 496 symbols across 12 433 distinct names:

    unique (1 symbol)   10 700   86 %
    2-8                  1 603   13 %
    9-50                   113
    >50                     17

    __construct x4361   execute x1117   up x513   down x506   handle x438

A single `new Foo()` emitted 4 361 edges at confidence 0.3, and a Laravel codebase has
thousands of such call sites.

`_MAX_AMBIGUOUS_TARGETS = 8`, applied at **both** fan-out sites — the local-scope branch
returns before the global one is reached, so capping only the global branch would have
left it open. Eight is taken from that table rather than chosen: it leaves 99 % of names
fully resolvable and cuts exactly the 130 that cannot be resolved by name at all.

Past the cap the resolver returns **nothing**. An edge is read downstream as a signal,
and 4 361 of them saying "it might be any of these" is worse than one honest silence —
`graph_db_bridge` walks these edges to attach callers to ORM entities, and would have
attached every constructor in the repository to every entity.

Worth recording plainly: had this shipped without the run that exposed it, the nightly
index would have stalled indefinitely while a "graph fix" sat deployed and green.


### Fixed — PHP calls were invisible to the code graph, and three bugs said so at once

Production, the one real customer repository (Laravel, 9 981 files):

    symbols                        25 496
    edges                           2 134   (EXTENDS 1 110, CALLS 1 024, IMPORTS 0)
    symbols with any outgoing edge  1 161  =  4.6 %

    php   25 244 symbols → 1 103 with an edge   (4.4 %)
    js       252 symbols →    58 with an edge   (23 %)

The language the resolver was written for got a graph five times denser, on a
repository that is 99 % PHP. A four-call sample file produced `call_sites: []`, and
that emptiness is indistinguishable from a file with no calls in it.

**Three defects, stacked, each sufficient on its own:**

1. `method_call_expression` was declared in the PHP grammar and **does not exist** in
   tree-sitter-php. A node name that matches nothing is silent — the parse succeeds,
   nothing errors, the graph is simply thinner. The real name is
   `member_call_expression`.
2. `scoped_call_expression` — `Model::method()`, which is most of a Laravel codebase —
   was **never declared**. An omission, which no spell-check of names can find.
3. Deeper than both: `_extract_call_site` looked for the callee under a `function`
   field. PHP has none — `scoped_call_expression` carries `scope` + `name`,
   `member_call_expression` carries `object` + `name`, and the name sits **directly on
   the call node**. So `fn` stayed `None` and the function returned before any
   resolution ran, even when handed the right node type.

The same check found `ruby` with an **empty** `call_nodes`, so a Ruby repository has
always produced symbols and an empty call graph.

`tests/unit/knowledge/test_grammar_table_matches_reality.py` validates every declared
node name against the installed grammar, and separately asserts the call forms each
language actually uses — because the wrong-name check cannot see an omission, and the
omission was the larger half.

### Known, measured, and deliberately not fixed here

28 033 parsed imports still produce **0** `IMPORTS` edges. A PHP `use App\Models\X;`
parses to `source_module='use App\Models\X;'` — the whole statement — with
`imported_names=()`, and `_resolve_imports` emits nothing for an empty name list; and
`_candidate_module_paths` knows Python dotted modules and relative JS paths only, so
PSR-4 maps to no candidate. Recorded as `CB-KNOW3`. Fixing it in this change would
have made neither repair attributable.


### Fixed — the write batch was tied to the embed batch, and they want opposite things

Moving the vector store to Postgres made `code_symbol_embed` go **38 min → 65 min** on
a full rebuild. One number governed both the embedding and the write, which cost
nothing while ChromaDB's write was a local file and cost a great deal once it was a
statement over a network.

The two constraints are opposed. Embedding is memory-bound: the ONNX model pads every
document to 256 tokens, so activations are sized by the batch — 967 MiB at 200 against
415 MiB at 8, and an unbounded batch is what SIGKILLed the worker. Writing is
round-trip-bound. Measured against the production database with the embedder stubbed
out, 800 rows:

    batch=  8   16.67 s   (100 round-trips, ~167 ms each)
    batch=100    2.31 s   (  8 round-trips)
    batch=400    1.92 s   (  2 round-trips)

A fixed ~167 ms per statement, paid **3 196 times** over a full rebuild. `PGVECTOR_WRITE_BATCH_SIZE`
now defaults to 100 and the embed batch stays at 8; measured end to end on the same
800 rows, 13.89 s → 2.96 s, with ranking unchanged to four decimal places
(0.2234 / 0.7867 / 1.0161).

**HNSW maintenance was the first suspect and is not the cause** — worth recording,
because it is the plausible answer. Measured server-side, 8 000 rows of 384 dimensions
cost 1 376 ms with no index against 12 348 ms with one: 9× per row, but only ~44 s
across the whole corpus, nowhere near the tens of minutes observed. Batching the write
would have been the wrong fix if the index had been the cause, and the right one only
because it was not.

`repo_index_job_timeout_seconds` follows the measurement to **21600**: the pgvector
rebuild measured 15 051 s end to end (15:52 → 20:02 on 2026-08-28, chained code↔DB
sync included), against 12 039 s on ChromaDB. The write fix should bring that down and
has not yet been re-measured end to end, so the ceiling is sized from the number that
was measured rather than the one expected.

### Verified — the store survives the event that used to empty it

    before restart   34 038 vectors, visible to a fresh one-off dyno
    restart both dynos
    after restart    34 038 vectors — handle.count() = 34 038, force_full would not fire

Both halves matter. Surviving the restart is the fix; being visible to a *different*
dyno is the half ChromaDB could never do, because `web` and `worker` hold separate
filesystems. The full rebuild reached `pipeline_end`, the checkpoint was deleted (which
only happens on success), and the chained sync ran on its own — `code_db_sync`
20:01:51 → 20:02:51. Map after: 136 matched / 97 db_only / 23 code_only / **0 mismatch**.


### Fixed — the vector store lived on a disk that is wiped on every restart

`CHROMA_PERSIST_DIR` is `/app/data/chroma`: the Heroku container filesystem. It does
not survive a dyno restart, and `web` and `worker` are separate process types with
separate copies of it. Production, 2026-08-27, five hours after a deploy:

    22:00:44  repair_embeddings  "Vector store empty but 758 docs in DB.
                                  Forcing a full re-index."
    22:01:21  code_symbol_embed  started   (all 8 646 files — force_full)
    22:39:09  code_symbol_embed  completed (38 min)
    23:59:50  heartbeat stops — the 7 200 s ceiling, at 380 of 758 documents
    00:04     stale run reaped

A full rebuild costs 12 039 s and the nightly budget is 7 200 s, so the store was
empty again the next night, and the night after. **`index_repo` has completed 16
times in 94 runs; `daily_sync` 13 in 91.** The self-repair (C3, v1.13.0) was not
wrong — the repair cost more than the budget allowed, which no ceiling could fix.

`PgVectorStore` puts the vectors in Postgres instead: one store, shared by every
dyno, untouched by a restart. It is a drop-in — same six methods, same shapes, same
cosine distance, and the collection handle still answers `count()`, because that is
what `pipeline_runner.py:415` reads to decide whether a full re-index is owed.

**Embeddings do not change.** ChromaDB computed them internally with its bundled ONNX
`all-MiniLM-L6-v2`; this calls the same class directly. Identical vectors, identical
384 dimensions, and `vector_cosine_ops` because the collections it replaces were
created with `{"hnsw:space": "cosine"}` — so a query returns the neighbours it
returned before. Verified end to end against the production database: the same four
documents, the same ranking, distances 0.2234 / 0.7867 / 1.0161.

HNSW rather than IVFFlat: it needs no training pass, so it is correct from an empty
table — IVFFlat built on an empty table returns nothing until rebuilt, which is the
exact failure this change exists to remove. Measured on the schema with 30 000 rows
of 384 dimensions: build 20 s, and a top-5 filtered by `project_id` goes from
4 738 ms with no vector index to 0.92 ms with one. `hnsw.iterative_scan` was measured
too and makes no difference at this selectivity — the 65 ms it appeared to save was a
cold cache.

`VECTOR_STORE_BACKEND` selects the backend and still defaults to `chroma`, so the
flip is a decision taken on a verified deployment rather than a side effect of this
merge. psycopg sits beside asyncpg deliberately: the interface is called
synchronously from ten sites including the agent's hot path, and converting those to
async is a larger, riskier change than carrying a second driver.

pgvector is available on **both** deployments — 0.8.1 on Heroku Postgres, 0.8.2 on
Supabase — so this fix does not have to wait for a database move.

### Added — a migration graph that says when it is broken

`b1c2d3e4f5a6` was already taken. Alembic does not say so: it reports
`CycleDetected` naming four unrelated revisions, and only when something walks the
graph — so a migration with a duplicate id can be committed and merged first. Revision
ids here are hand-picked rather than generated, which is what puts that within reach.
Three checks now read the graph with `ast` (a first attempt used a regex and reported
seven heads where alembic reports one, because merge migrations name their parents as
a tuple), plus a fourth that fails if the tuple form ever stops being understood.


### Fixed — a full re-index could not finish, and the ceiling was the symptom

Three ceilings cut three runs off on 2026-08-27 — 1800.02 s inside `code_symbol_embed`,
3600.00 s inside `generate_docs` at document 80 of 758, and a deploy — before the real
obstacle was found. `_run_steps` reads the completed-step set once
(`pipeline_runner.py:168`) and gated four steps on it. **`code_symbol_embed` wrote
`complete_step` and nothing read it**, so every resume ran it again:

    11:37:23 → 12:15:43   code_symbol_embed   2300 s
    12:44:57 → 13:20:33   code_symbol_embed   2136 s   ← the same work, redone

Attempt N+1 therefore reached no further than attempt N, and no ceiling could have
fixed that. With the gate in place, measured live: enqueue → `generate_docs` in **96 s**
against ~36 minutes before. `ast_parse` and `graph_build` stay ungated deliberately —
the first rebuilds in-memory state nothing else supplies, the second merges into the
stored graph — and a test fails if either joins the gated set. The pattern was already
one step later in the same file: `generate_docs` resumes per document
(`processed_doc_paths`), confirmed live at 80 → 300 → 758.

**Two corrections to this release's own earlier entry.** It claimed the cron and the
button run "the same work under two ceilings". They do not:
`daily_knowledge_sync_service._run_repo_index` passes `force_full=False,
chain_sync=False`, so the cron's 42.4-minute `completed` run was an *incremental*
index with the chain off — never a full rebuild. And a test asserting `repo < daily`
on the strength of that reading actively capped the manual path below what it needs;
it is replaced by checks that each ceiling is sized against the work it actually
carries, plus a guard that fails if the cron stops being incremental.

A full rebuild of that repository — 9 981 files, 758 documents — measures **12 039 s
(3.34 h)**, summed from the segments of the run that reached `pipeline_end` at
15:51:39: `generate_docs` ~9 375 s at ~4.8 docs/min, `code_symbol_embed` ~2 300 s,
everything else ~364 s. `repo_index_job_timeout_seconds` now defaults to **16200**,
35 % over the measurement, and the number is argued in
`tests/unit/services/test_repo_index_ceiling.py` rather than chosen.

The chained code↔DB sync ran on its own at the end — `code_db_sync` 15:50:26 →
15:51:39 — which is the first live confirmation of `auto_sync_after_index` defaulting
on.

### Fixed — the nightly cron could rebuild a repository the "Re-index repository" button never could

`run_repo_index_task` is the repo-index pipeline, and two ARQ jobs call it with two
different ceilings:

| Entry | ARQ job | Ceiling |
|---|---|---|
| nightly cron | `run_daily_project_knowledge_sync` | 7200 s |
| "Re-index repository", `POST /api/projects/{id}/index` | `run_repo_index` | **1800 s** |

Both numbers measured against the same repository, from `indexing_runs`:

    08-25 22:00   completed      42.4 min    nightly
    08-27 09:30   TimeoutError   30.0 min    manual

    1800.02s ! run_repo_index failed, TimeoutError
      pipeline_runner.py:1468 in _run_code_symbol_embed

2 544 s of work fits under one ceiling and can never fit under the other. The repository
rebuilt itself unattended at 3 a.m. and failed every time a person asked — which is the
worse half, because the button is what an operator presses after shipping a fix.

**It had been diagnosed once already.** AUD-0819-20 gave the job its own knob on
2026-08-19 for exactly this failure, then left the default at 1800 — the value just
measured as too small — with a note that a repository needing longer could "say so
without a code edit". Nothing in production said so. A knob whose default is the
known-bad value moves the defect, it does not close it.

The same day's memory fix had made it worse and the connection was never drawn:
`EMBEDDING_UPSERT_BATCH_SIZE` went 200 → 8, buying ~552 MiB with ~17 % more wall clock,
spent inside the step the ceiling was cutting off. The old caution — that raising the
ceiling helps only a worker that is not swapping — was correct and its precondition is
now met and measured: Standard-2X, a full rebuild with zero R14 and zero R15 (CB-OPS1).

`repo_index_job_timeout_seconds` now defaults to **3600**, and the invariant is a test
rather than a comment: it must clear the measured rebuild with 25 % headroom, and it must
stay below the daily sync's ceiling, which contains it plus a DB index plus a code↔DB
sync. A third test fails if any long job is ever registered without its own knob again —
the shape that produced AUD-0819-20.

Not affected, checked rather than assumed: the checkpoint recorded all five completed
steps for the killed run (`indexing_checkpoint_step`), so a resume skips them. The empty
`completed_steps` column on the row is legacy and no longer written
(`checkpoint_service.py:10-15`).


### Fixed — `matched` was an opinion, and eleven tables that do not exist got it

`sync_status` is the word a customer reads on the code↔DB screen. `matched` says *your
code and your database agree about this table*. Measured in production on 2026-08-27:

    db_index rows for  bs  ls  os  zes  active  unlimit  esim
                       clones  interfaces  price  contract      →  0
    code_db_sync status for those same eleven                   →  matched, all of them

**Eleven tables that are not in the database were reported as agreeing with it.**

The mechanism, not a guess. `_match_tables` builds the code-only tail with
`_make_matched(nm, "", …)` — `db_context` empty, because there is no DB side. That struct
goes to the LLM, which returns a `sync_status`. The deterministic SYNC-L5 override only
fires when **both** column sets are non-empty, which a table with no DB side can never
satisfy — so `effective_status = analysis.sync_status` stood and the model's answer became
the customer's fact.

`resolve_sync_status()` now decides in this order:

1. **Structure.** No DB side → `code_only`. No code side → `db_only`. A missing side is a
   fact; no model can overturn it and none should be asked to.
2. **SYNC-L5**, where the column sets settle `matched` versus `mismatch`.
3. **The model**, in the one case left — both sides present, columns unknown on one of
   them. That is where its reading is the only reading available.

The fix removes judgement from where it does not belong and leaves it where it does: a
genuine pair with a code-only column still resolves to `mismatch`, and a clean pair still
resolves to `matched`, both without asking.

23 tests, the eleven names among them verbatim. It never raises — it runs inside the sync
pipeline, and losing a table's row to an exception is worse than an uncertain status.

### Fixed — the table-name guard did not apply on the way in, so the store never cleaned

Deploying the guard was not enough, and measuring after the deploy is how that was found.
A full re-index ran in production **with the guard live** — 9 981 files detected, 8 644
parsed, graph rebuilt to 25 491 symbols — and `project_cache.knowledge_json`, written at
01:00:16, still held **48** implausible names:

    CASCADE  CURRENT_TIMESTAMP  GET  IF  Our  SI  0  200  1328  ases  bs  …

The casing and the bare integers gave it away: the guard rejects all of those on write, so
they were not produced. They were **loaded**. `ProjectKnowledge.from_json` restored
`table_usage` with no filter, and `_incremental_update` carried the cache forward the same
way — so a name recorded before the guard existed came back on every run, was re-saved,
and outlived any number of clean extractions. Clearing it would have needed a manual purge
nobody schedules.

The guard now applies on both boundaries. One run cleans the store. Verified: loading 13
names — 10 noise, 3 real — yields exactly the three real ones, and a real name survives a
full round trip with its readers intact.

### Changed — the code↔DB map is part of a repo index, not an ingestion automation

`auto_sync_after_index` **defaults ON** and has left the ingestion-automation family.

The family's rule is *nothing calls out on a schedule unasked*, and the flag never
qualified. Measured against `code_db_sync_pipeline.py`: zero references to `adapter`,
`connector`, `execute_query`, `introspect`, `httpx` or `aiohttp`. The sync opens no
connection to anything — its inputs are the stored `DbIndex` and the code knowledge, both
already local, and its output is the code↔DB map, which is what a repo index *produces*.

The mis-grouping had a consequence, and it appeared the moment it was tested: unset in
production on 2026-08-25 alongside eight genuine ingestion flags, it meant the full
re-index above rebuilt the graph while the map kept the previous night's `updated_at`.
"The index ran and the map did not" is the wrong default for a product whose value is that
map's freshness.

**The flag stays, for the reason the old grouping never named.** The sync runs an LLM
(`CodeDbSyncAnalyzer`), so it costs tokens per run. Turning it off now switches off a cost
rather than a phantom outward call — and one of the new tests fails if the sync ever grows
an outward call, because that would make the classification wrong again.

Production has the flag unset, so the new default applies there without a config change,
and `make config-drift` stays clean. The `config_drift` fixture that listed it among the
ten 2026-08-23 divergences now records *why* it left rather than being edited silently.

### Fixed — the code↔DB map invented 33 of the 39 tables it named

This is the product's core promise for a repository added to a dashboard: the agent goes
to the code and knows how it uses the data. Measured against the one real customer project
in production on 2026-08-26 — a Laravel repository against a 213-table MySQL database —
the map named **39** tables, of which **six** exist.

    real   catalog_phone_numbers  purchases  unlimit_wallets  sentry_samplers
           coverage_rule_import_exceptions  partner_phone_number_tests
    noise  the to if an a get one ever every group its ends cascade
           current_timestamp 31 any ases whatever
           bs ls ns os pts res rs ses sts us xts zes

All three rows surfaced as `sync_status='mismatch'` — the headline signal, *your code says
one thing and your database says another* — were noise: tables `any`, `ases`, `whatever`,
columns `e` and `now`. A customer opening that screen was told their code used a table
called `whatever`.

**Two mechanisms, compounding.** `TABLE_REF_SQL` matches `FROM|JOIN|INTO|UPDATE|TABLE`
followed by a word, and prose does that — "update **to** the latest", "insert **into if**
needed", "from **every** angle" — as do keywords that legitimately follow those tokens
(`ON DELETE CASCADE`). Six SQL keywords were the only filter. Then
`_model_name_to_table` pluralised whatever it was handed: `z` → `zes`, `s` → `ses`,
`pt` → `pts`, `re` → `res`. Every one of the twelve suffix fragments is that function
applied to a one- or two-character token, and it was handed those because
`_extract_model_names` takes **every** `class \w+` in a non-Python file while
`ORM_PATTERNS["sqlalchemy"]` matches the bare word `Column` anywhere — so generated PHP
reached the ORM branch and each of its classes became a "model".

- `is_plausible_table_name()` now guards every site that records a table name. Four shape
  rules: length ≥ 3, starts with a letter, not a keyword or common word, and not a bare
  plural suffix on a fragment or keyword — `ases` is `as` pluralised, `ends` is `end`.
  **Every reading is checked, not the first that matches**: `ends` parses as `en`+`ds` and
  as `end`+`s`, and taking whichever ending matched first let it through.
- Deliberately shape, not a blocklist. A list of the 33 words that appeared would pass
  that repository and fail the next one.
- `_model_name_to_table` returns **`""`** rather than a guess it cannot stand behind, and
  the caller records the class without recording a table.
- Measured on the production shapes: the SQL path keeps 4 of 10 candidates and they are
  exactly the four real ones; the pluraliser invents **0** of the 14 it used to.

### Added — a migration states its table, so stop guessing it

`Schema::create('x')`, `create_table :x`, `op.create_table("x")`, `CREATE TABLE x`,
`CreateModel(name="X")`, and Eloquent's `protected $table` are readings, not inferences.
`tables_declared_in_migration()` reads all of them.

- **The previous migration parser found nothing in a Laravel repository.** It was
  `(?:create_table|CreateTable|CREATE TABLE)\s+['\"`]?(\w+)` — whitespace required before
  the name — so it missed `Schema::create(` entirely, missed `op.create_table("x")` because
  a paren is not whitespace, and missed `create_table :x` because `:` is not `\w`. The
  code↔DB map fell back to inference for every table the app has.
- **`eloquent` was absent from `ORM_PATTERNS`.** Laravel reached the ORM branch only by
  accident, via the `sqlalchemy` pattern matching the word `Column`. It is a first-class
  entry now, and `protected $table = '…'` outranks the pluralised class name for the same
  reason `__tablename__` does.
- A declaration carries more authority than a guess, which makes a false declaration
  worse — so migration output passes the same shape test.
- 36 tests across the two files, every fixture a real name from that repository rather
  than an invented one.

### Added — the frontend reports to Sentry, and the DSN goes where it can reach the browser

- `NEXT_PUBLIC_SENTRY_DSN` is a **build** argument, not a runtime config variable. Next.js
  inlines every `NEXT_PUBLIC_*` value into the bundle at build time, so one set on the
  Heroku dyno would leave the browser reporting nothing **while looking configured** —
  the same failure shape as `RERANKER_ENABLED` advertising a capability the image did not
  carry. It follows the path `NEXT_PUBLIC_API_URL` already takes: repo variable →
  `--build-arg` → `ARG`/`ENV` in `Dockerfile.frontend`.
- Proved end to end rather than assumed: after a real build, the `checkmydata-web`
  project id appears in **two browser chunks**. The id also confirms it is the web
  project and not the API one — the two DSNs differ only in a trailing number, which is
  exactly the kind of mistake nothing would report.
- **A repo variable, not a secret, and that is the honest home.** A DSN is a write-only
  ingest address that ships inside JavaScript anyone can read; storing it as a secret
  would mask it in CI logs while it sits in the page source, which is assurance that
  is not there.
- **`SENTRY_AUTH_TOKEN` is deliberately not wired.** It is the opposite kind of value —
  full API access — and `withSentryConfig` already degrades correctly without it
  (`sourcemaps.disable: !SENTRY_AUTH_TOKEN`), so today source maps are simply not
  uploaded. Turning that on is a decision about a real credential, and it belongs to the
  operator rather than to this change.
### Fixed — the Sentry release was going to be blank on the container stack

- `HEROKU_SLUG_COMMIT` is the value every Sentry guide names, and it is populated only
  for **slug (buildpack)** deploys. This app runs on the **container** stack, where the
  variable exists and is **always empty** — measured on release v271 after
  `runtime-dyno-metadata` was enabled:

  ```
  HEROKU_APP_NAME = checkmydata-api
  HEROKU_RELEASE_VERSION = v271
  HEROKU_SLUG_COMMIT =            ← present, empty
  ```

- A release built from that is blank: issues attach to a release with no commits and
  suspect-commit attribution silently does nothing, which reads as "Sentry is not very
  good" rather than as a wiring bug. Enabling the labs feature was necessary and not
  sufficient, and nothing would have said so.
- The build already knows the commit — `deploy.yml` checks out
  `workflow_run.head_sha`. It is now passed as `--build-arg GIT_SHA` to both the backend
  and worker images and baked in as `ENV RELEASE`. An image-baked value cannot drift
  from the code inside the image the way a separately-set config variable can.
- **The empty string is the trap worth naming.** `os.getenv` returns `""` there, not
  `None`, so an `if … is None` check would have accepted it and produced a blank
  release. `or` is doing real work in that chain, and a test now says so: planting the
  `is None` form turns it red with `assert '' == 'bakedsha123'`.

### Security — Sentry was reachable by two secrets neither scrubbing layer could see (N3)

`SENTRY_DSN` was set in production on 2026-08-25, which made this urgent rather than
theoretical: from that moment an exception carrying a connection string would forward
the password to a third party.

- Sentry's built-in `EventScrubber` matches **key names**; `before_send` exists to catch
  what it cannot — a credential embedded inside a string value. This project had layer 2
  since T-OBS-1, but it walked only `exception.values`, `logentry` and `breadcrumbs`. It
  never walked **`extra`** or **`contexts`** — and the default denylist carries neither
  `dsn` nor `database_url`. A key of either name, in either place, was caught by
  **neither layer**.
- Measured on `sentry-sdk` 2.64.0 before the fix: `DEFAULT_DENYLIST` holds 33 keys,
  `dsn` / `database_url` / `auth_key` absent; `scrub_event` left `SUPERSECRET` intact in
  both `extra` and `contexts`. After: both clean, **and the host survives** — a redaction
  that eats `db.internal` tells an operator nothing about what failed.
- Layer 1 is now wired too, with the denylist **extended** (33 → 39) rather than
  replaced: naming only the additions would have dropped `password`, `token`, `api_key`
  and `authorization`.
- `release` is taken from `HEROKU_SLUG_COMMIT`, and `None` when the platform does not
  supply it. Inventing a release — a version string, a timestamp — produces one nothing
  ever attached commits to, which is worse than none because it looks configured.
  `runtime-dyno-metadata` enabled on the app so the variable exists at all.
- Fifteen tests. One asserts **layer 1 alone still leaks values** — an assertion about
  Sentry rather than about this code, so if the SDK ever starts scrubbing values the
  redundancy question re-opens from a red test rather than from memory.

### Changed — the coverage gate meets reality: 72% → 80%

- The gate had not moved while the tracing bug above kept its input systematically low.
  With coverage following the greenlet, the combined unit+integration run measures
  **82%** (41 023 statements, 7 383 missing — CI on #228); the same run without the
  setting measured **79%** (8 448 missing — CI on #227). **1 065 statements** across the
  project were executing and counted as untested.
- A gate ten points below reality cannot fail for any regression anybody would plausibly
  ship, which makes it decoration. Two points of headroom are deliberate: a gate set at
  the current number turns red on noise, and a gate that fires without a cause is one
  people learn to route around.
- **The number lived in four places** — `pyproject.toml`, `ci.yml`, and twice in
  `CLAUDE.md`. That is the shape this repository spent the day finding elsewhere, so it
  is now checked: `test_coverage_gate_is_stated_once.py` fails when the declared value,
  the enforced value, and the documented value disagree. It caught the `CLAUDE.md` copy
  on its first run, and a planted drift between the two config files on its second.
- `CLAUDE.md`'s test and coverage figures re-measured with it: **7 528 tests** (6 819
  backend collected + 709 frontend across 94 files), full backend run `6815 passed,
  4 skipped, 1 xfailed`.

### Fixed — coverage stopped tracing at the first database `await`

- `[tool.coverage.run]` carried no `concurrency` setting, so coverage used its default,
  `thread`. SQLAlchemy's async layer switches through a **greenlet**
  (`greenlet_spawn`), and coverage does not follow a greenlet switch unless told to — so
  every statement after the first `await` against the database, **inside the same
  frame**, executed and was reported as uncovered. That is most of the body of most
  routes.
- Measured on `tests/integration`, 673 tests, the identical run twice:

  | | `app/api/routes/chat.py` |
  |---|---|
  | without `concurrency` | **35%** — 493 statements missing |
  | with `["greenlet", "thread"]` | **46%** — 405 missing |

  Eighty-eight statements on one file, running the whole time, counted as untested.
- **Two things had already been acted on before the cause was known.** An audit reported
  "chat.py 35%" as a finding, and it was partly an artefact of the measurement rather
  than a property of the tests. And `fail_under` compares against a number that was
  systematically low, so the gate has been looser than its value suggests — a gate can
  only be as honest as its input.
- The proof that the code *ran* while coverage said otherwise: a test asserted `429`
  from the token-budget gate at `chat.py:247`, planting a defect there turned it red,
  and coverage still listed `247-598` as missing. With `greenlet` the same list starts
  at `251`.
- `thread` is kept alongside it: `concurrency` **replaces** the default rather than
  adding to it, and this codebase runs work in threads (`asyncio.to_thread` in the
  pipeline runner and at boot). Naming greenlet alone would trade one blind spot for
  another.
- Four tests guard the setting, including that `greenlet` is actually installed —
  inert configuration reads as working configuration.

### Added — implemented is not verified (N10)

- `docs/ux/scenarios.md` said `implemented` for all **127** scenarios and `PASS` for 125.
  Both were read as current, and neither was: **110 of the 127 carried an audit date of
  2026-07-19** while 152 commits had landed on `main` since, including changes to
  user-facing behaviour. Only **22 of 127** were referenced anywhere in code or tests, so
  for the other 105 there was no anchor a machine could check an implementation by.
  "100% implemented, 98% PASS" in that state is an assertion, not a measurement.
- A derived block now sits above the index, regenerated by `make ux-status`: scenario
  count, status and verdict distributions, the audit-date histogram, how many are stale
  and by how much, and how many carry an anchor. Every number is counted from the table.
- **Ages are measured against the block's own stamp, not the clock.** A block that aged
  on its own would turn CI red on a day nobody changed anything, and a gate that fires
  without a cause is one people learn to ignore. It goes stale when the *table* changes.
- Three ratchets. The block must agree with the table; every index row must carry both a
  date and a verdict, so a row saying only `implemented` cannot pass as verified; and the
  count of stale verifications is a ceiling that may fall but not rise — lowering it is
  what a batch of `/ux-audit` produces, raising it is a decision that costs a sentence in
  a diff.
- Proved by planting two: a row stripped of its audit date, and a row added without
  regenerating the block. Both turned the suite red, and it went green again on restore.
- **First batch re-audited, chosen by the tool rather than by taste.**
  `ux_verification_status.py --backlog 2026-07-19` orders stale scenarios by how many of
  their own Coverage files have changed since the audit; **107 of the 110 had at least
  one**. The top five were all access scenarios whose backend had moved: SCN-011 (session
  expiry, 8 files), SCN-013 (password reset, 7), SCN-012 (email verification, 4), SCN-015
  (decline invite, 4), SCN-008 (log out, 3).
- All five hold behaviourally, verified against the code: the reset token is a SHA-256
  hash with an expiry, cleared on use, and bumps `token_version` to revoke prior sessions
  (`auth_service.py:180-215`); `/forgot-password` always returns a generic `{"ok": True}`
  so account existence is never revealed (`auth.py:200-225`); verification auto-accepts
  pending email invites (`auth.py:155-169`); decline **deletes** the row rather than
  flipping a status, because `uq_invite_project_email_status` would otherwise block a
  re-invite; logout clears storage unconditionally and warns only on a non-401 failure.
- **One defect, and it is the kind only a re-audit finds.** SCN-015 cited
  `invites.py:212-227` and `invite_service.py:122-158`; the decline route now lives at
  `253-270` and `decline_invite` at `159-196`. The existing board-evidence ratchet checks
  that a cited *file* exists, not that the lines still contain what the citation claims —
  so a citation can point confidently at unrelated code and pass. Corrected.
- The anchor count fell 22 → **21** while this was written, and the reason is worth
  keeping: `git grep` had been counting scenario ids mentioned in the tooling *about* the
  scenarios. A prose mention is not an anchor, and counting it would let the figure rise
  by writing about it — the exact failure the figure exists to expose. Those two files are
  excluded now, which also means the original 22 was already one too many.
- Stale ceiling lowered 110 → **105**.

### Added — three numbers that recompute themselves (N9, N13)

Every discrepancy the 2026-08-23 audit turned up was a number nobody recalculates. Two
more are now derived rather than remembered.

**`API.md` names every route the application serves (N9).** It served 173 paths across
210 operations while the document named 130; **27 were not mentioned at all** — not by
path, not by last segment, not in prose. Whole groups: the five per-connection learnings
endpoints, the three run controls, the query-failure log, `/api/chat/search`,
`/api/chat/explain-sql`, `/api/projects/access-requests`. All of them are documented now,
plus 21 more the strict comparison surfaced that a looser one had let through — with two
new sections, **Connection Learnings** and **Runs**, and **Billing** given a home of its
own. The ratchet's exemption list is **empty**: `/docs`, `/redoc` and `/openapi.json`
never reach it, because FastAPI mounts them outside the schema. The check is deliberately
shallow — it asserts the path is present, not that the prose is true — because what
actually happened was a route the document had never heard of.

**Suppression debt is counted (N13).** The board's `CB-M5` and `CB-L1` rows quoted
figures that had all drifted, the largest by 18%: `except Exception` 516 → **611**,
`except …: pass` 51 → **53**, `# type: ignore` 47 → **49**, `# noqa` 104 → **128**. The
audit that raised this had itself drifted — it reported 54 `except …: pass` two days ago
and there are 53. A ratchet now holds today's counts: down is free, up fails, and raising
a ceiling has to happen in the same commit as the suppression it admits, so the increase
is reviewed instead of discovered. The board rows point at the counter rather than
carrying numbers. **Proved by planting one**: a probe file with an `except Exception` and
a `# noqa` turned the suite red on both metrics, and green again when removed.

A companion test guards the guard: a ceiling drifting more than 15 above the real count
fails too, because a ratchet that never tightens stops being one.

**It caught one on its way in.** CI went red at `except Exception` 612 against a ceiling
of 611 — the extra arriving from another branch, `StaleRunReaper._catalog` (N3), whose
swallow is deliberate: a diagnostic that can abort the recovery it describes would leave
`running` rows unreaped. The ceiling was raised **with that reason recorded beside it**,
which is the whole procedure this ratchet exists to force.
### Removed — a dead encrypted column (F-REPO-04)

- `ProjectRepository.auth_token_encrypted` was declared on the model and accepted as a
  keyword by `RepositoryService.create`, but **no caller passed it**, it was absent from
  `ALLOWED_UPDATE_FIELDS`, and nothing read it. Repositories authenticate through
  `ssh_key_id`.
- Measured before dropping: production held **0 rows** in `project_repositories`
  (`SELECT count(*), count(auth_token_encrypted)` → `0 | 0`), so no ciphertext is lost.
- A column shaped to hold secrets, with no writer and no reader, is not neutral — it is
  the place the next feature stores a token without anyone reviewing how it got there.
  Bringing it back is one migration, on the day HTTPS token auth is actually built.
- Migration `6287a47828ca`, **hand-written and that is load-bearing**: `alembic revision
  --autogenerate` against the SQLite dev database produced **194 DDL operations** for this
  one-column change, including `op.drop_table('audit_logs')` — the durable auth audit
  table from F-AUTH-15. SQLite's introspection disagrees with the model metadata about
  NOT NULL defaults and index naming, and autogenerate reads the difference as intent.
  Verified up → down → up on a rebuilt database.
- **Two tests were pinned to facts that had to change**, and both are now derived:
  - `test_credential_rotation.py` asserted `== 7` encrypted columns in four places. The
    count now comes from the sweep's own map, so adding or removing a column moves it.
    Editing four 7s into 6s is the same shape as the board tally that claimed four
    different numbers at once.
  - `test_alembic.py` ran `upgrade head` then `downgrade -1` to exercise
    `d3e4f5a6b7c8`. Those are synonyms for that revision only until another lands on top:
    the new migration made `downgrade -1` revert the wrong one, and the failure pointed
    at demo connections rather than at the coupling. Both ends now name their revision.
### Security — seven high-severity npm advisories cleared, without a framework major

- `npm audit` reported **7 high** on the frontend: `brace-expansion`, `fast-uri`,
  `js-yaml`, `nanoid`, `postcss`, `sharp`, `next`. npm's own remedy for the last three
  was `next@16.3.3` — a **semver-major** framework upgrade.
- It was not needed. `next` carried no vulnerability of its own: its advisory entry read
  `via: ['postcss', 'sharp']` with `effects: []`, so it was flagged purely as a consumer
  of two vulnerable transitives. Fix those and the entry clears.
- `npm audit fix` — **no `--force`** — cleared five, `sharp` (0.34.5 → 0.35.3) among them.
  The sixth, `postcss`, sits at `node_modules/next/node_modules/postcss` because next 15.5
  pins it to exactly `8.4.31`; a **scoped override** (`overrides.next.postcss`) lifts that
  nested copy to `^8.5.26` and leaves every other postcss in the tree alone. Three highs
  go with it: XSS via an unescaped `</style>` in stringify output, and two arbitrary-file
  reads through an attacker-controlled `sourceMappingURL`.
- **`npm audit` now reports 0 across every severity**, including the `next` moderate that
  came with them.
- `sharp` crossed next's declared `^0.34.3` optional range, so the result is proved rather
  than assumed: `tsc` clean, `eslint --max-warnings=0` clean, **709/709 tests**, and a
  real production build of all 15 routes.
- Worth recording about `sharp` specifically: its libvips CVEs need image bytes to flow
  through it, and **`next/image` is imported in zero files** with no `images` block in
  `next.config.ts`. The optimiser was never reached. That is a reason not to break a
  framework over it — not a reason to leave it unpatched, which is why it is patched.
- **New CI gate**: `npm audit --audit-level=high` in `frontend-build`. Nothing had been
  comparing the tree against the advisory database, so the count only ever moved upward.
  The gate is blocking on purpose — when an unfixable advisory lands, the answer is to
  record the decision, the way `scripts/config_drift.py` records a deliberate divergence,
  not to soften the gate.
### Fixed — a stacked pull request ran no checks at all

- `ci.yml` triggered on `pull_request: branches: [main]` — pull requests whose **base**
  is `main`. PR #218 was stacked on #217, so its base was `proj/role-domain`, and
  `gh run list --branch proj/leave-and-caps` returned nothing. Over its entire life that
  PR ran **zero** checks.
- That is how three raw git conflict markers reached a branch and survived review. They
  were not missed by a check that looked; **nothing looked**. And it is the worst shape
  of failure to spot, because the PR page shows no red — an unmeasured branch and a
  passing one are visually identical.
- The base branch of a pull request says nothing about whether its diff deserves testing,
  so the filter is gone. `push` stays scoped to `main`: the pull-request trigger already
  covers branch work.
- **`deploy.yml` tightened in the same change, because widening CI widened what can
  reach it.** Its `workflow_run` filter matches the *head* branch of the CI run, so a PR
  opened **from** `main` would now produce a run that satisfies it. The deploy job
  additionally requires `workflow_run.event == 'push'` — deploy follows a merge, never a
  proposal.
- Six tests over both workflow files, two verified red first. They also handle YAML 1.1
  parsing an unquoted `on:` key as the boolean `True`, so the assertion does not depend
  on how the file happens to quote it.
### Added — a boot check that says which configured capabilities the image does not carry (N4, N8)

- `RERANKER_ENABLED=true` ran in production against an image carrying neither
  `sentence_transformers` nor `torch`. Nothing broke — the reranker degrades honestly to
  a no-op — and that is the problem: an operator reading `heroku config` saw an enabled
  feature that does not exist. The only signal was **one** WARNING, emitted lazily on
  first use of the vector store, hours into a dyno's life and long past the boot log
  anyone reads after a deploy. A warning that can be missed by scrolling is one that will
  be.
- `app/ops/capability_report.py` runs in the FastAPI `lifespan` on **every** boot and
  logs one line per unmet claim, naming the consequence and the remedy. It also logs when
  everything is satisfied, because silence is indistinguishable from the check not
  running. It cannot raise: a boot-time diagnostic that stops a boot is a worse bug than
  the one it reports.
- Three claims today. `reranker_enabled` without the extra. `chroma_embedding_model`
  without it, which is the worse one — the config names a 768-d model, Chroma silently
  embeds at 384-d with its bundled MiniLM, and the two are **not comparable**, so it is a
  wrong answer rather than a slow one. Production has the variable unset, but the
  *default* is the 768-d model, so production has been running that mismatch all along.
- **`chroma_server_url` is the third, and it defends a transition rather than a state
  (N8).** The installed `chromadb` carries GHSA-f4j7-r4q5-qw2c / PYSEC-2026-311 —
  pre-authentication code injection, CRITICAL, **no fixed version exists**. The embedded
  `PersistentClient` has no HTTP listener, so today there is no pre-auth surface at all.
  Setting one environment variable creates one. That claim logs at CRITICAL.
- Ten tests, including one that the check must survive its own introspection failing.

### Changed — production ran ten flags the code called off, one of them an invariant (N2, N4)

- Measured against `backend/app/config.py`: `CLUSTERING_ENABLED`, `GIT_POLL_ENABLED`,
  `GIT_WEBHOOK_ENABLED`, `AUTO_SYNC_AFTER_INDEX`, `FRESHNESS_RECONCILER_ENABLED`,
  `SCHEMA_CHANGE_ALERTS_ENABLED`, `ANALYTICS_COLLECT_ENABLED`, `DATA_GATE_LLM_SEMANTICS`,
  `RERANKER_ENABLED` and **`CROSS_CONNECTION_LEARNINGS_ENABLED`** were all `true` in
  production against a `False` default. All ten unset (Heroku v262, one restart).
- `CROSS_CONNECTION_LEARNINGS_ENABLED` is the sharp one: `vision.md` §7 states that
  knowledge of one database never leaks into queries against another, and
  `CLAUDE.md` calls it an invariant. The flag gates **reading only** —
  `agent_learning_service.py:1077` decides whether other connections' lessons and global
  patterns are injected into the prompt — so nothing had been written that has to be
  undone, and the data was still clean. What was switched off was the protection, not
  the compliance.
- Two side effects worth naming. `graph_clustering` leaves the index manifest, and it is
  the step that SIGKILLed the worker at 04:36 on 2026-08-25. `DATA_GATE_LLM_SEMANTICS`
  off removes one LLM call per gate.
- What is genuinely lost: re-index on git push and auto-sync after index stop.
  `DAILY_KNOWLEDGE_SYNC_ENABLED` stays on, so the 03:00 refresh continues.
  `ANALYTICS_COLLECT_ENABLED` cost nothing to unset — production holds two connections,
  both `source_type='database'`, so the collector had nothing to collect.
- **Five divergences remain and are now recorded rather than re-discovered**:
  `BILLING_ENABLED`, `DAILY_KNOWLEDGE_SYNC_ENABLED`, `GIT_AGENT_AUTO_PULL`,
  `MCP_ENABLED`, `MCP_MOUNT_ENABLED`. An undocumented deliberate divergence is
  indistinguishable from drift, so every audit re-raises it until someone silences the
  finding instead of the cause.
- The record is a command, not a paragraph: `make config-drift` compares the deployment
  against the code and exits non-zero on anything not in the `DELIBERATE` map with a
  reason. Verified both ways — exit 0 against production as it stands, exit 1 against
  the 2026-08-23 snapshot, listing all ten.
- Nine tests on the checker itself, because a checker that parses nothing reports no
  drift. One caught a real hole while being written: the pattern anchored on
  end-of-line and so could not see the three settings declared with a trailing comment —
  `code_graph_enabled`, `lineage_enabled`, `auth_cookie_secure`. Two of those three are
  the flags most worth watching. The count is now asserted against `config.py` itself
  rather than against a number typed into the test.

### Fixed — the error catalog never heard about the failure it existed for (N3)

- `error_log` is the product's own record of what is going wrong — what `/api/logs`
  shows an operator. On 2026-08-23 it held **three rows**, newest 2026-08-17, while
  `indexing_runs` held **143** at `status='failed'`. The single most frequent production
  failure this system has was absent from the one place built to display it.
- The cause is structural, not an oversight. `RunCoordinator` catalogs failures in three
  places (`run_coordinator.py:317`, `:450`, `:485`) and every one sits on a *terminal
  event* path — `finish`, or a pipeline reporting its own end. The reaper does neither:
  it issues a bulk `UPDATE ... SET status='failed'` against rows whose process is gone,
  so no terminal event is emitted and **no writer is ever reached**.
- The reaper now reads the rows it is about to kill, then catalogs each one. The message
  carries the **step**: `stale run reaped` alone collapses every reaped run of a kind
  onto one line, and it was the step that made the cause findable — 64 of 70 failures
  were `graph_build` specifically. The product can now state that concentration itself
  instead of waiting for someone to run the SQL by hand.
- The run's own `error` column is left exactly `REAP_ERROR`. `run_coordinator.py:393`
  compares it verbatim to recognise a reaped run and reconcile it when the pipeline
  turns out to be alive; enriching that column instead of the catalog message would have
  broken reconciliation silently.
- Cataloguing is best-effort and cannot abort the sweep: a diagnostic that stops the
  recovery it describes would leave `running` rows unreaped and the UI spinning, which
  is the state the reaper exists to end.
- Six tests. Two are guards rather than features — the `error` column stays verbatim,
  and a **cancelled** run is not catalogued as an error, because `cancelling` →
  `cancelled` is somebody's decision.
### Fixed — a step longer than five minutes was killed for being slow (N1)

- `RunCoordinator.step` wrote `heartbeat_at` on entry and again on success, and nothing
  in between. `IndexingRun` is the row `StaleRunReaper` reaps, so **any single step
  running longer than the 300 s timeout was declared dead while it was still working**
  and flipped to `failed` with `error='stale run reaped'`.
- Production had been failing this way every day since 2026-08-07: **64 of 70**
  repo-index failures, all on `current_step='graph_build'` — the step that walks 25 421
  symbols. Runs made of many short steps completed fine at 417 s and 2 568 s, which is
  the signature of a per-*step* limit rather than a per-run one.
- **It hid for thirteen days because a heartbeat already existed, on the wrong row.**
  `_run_index_background` (`repos.py:556-563`) ticks `IndexingCheckpoint`; the checkpoint
  therefore stayed alive beside a run that was being reaped, so nothing about the failure
  looked like a missing heartbeat.
- The beat now wraps the step body. It lives in `step` rather than in any caller because
  all four entry points into a repo index — the ARQ task, the manual route, the retry
  route and the daily sync — reach the pipeline through this contextmanager; the fix
  first considered (wrapping `worker.py`'s `run_repo_index`) would have covered one of
  the four and added a second heartbeat beside the existing one.
- The writer opens **its own session**: the step's `db` driven from two tasks
  concurrently is a race, not a heartbeat. It issues a targeted `UPDATE` rather than
  loading the ORM object, so it cannot carry a stale `version` into a column the step
  boundaries bump deliberately, nor win on columns it does not own via a second identity
  map.
- Three tests, and the third is the point: the beat must **stop** when the step does, or
  a genuinely crashed run stays immortal — the failure the reaper exists to catch,
  reintroduced by its own fix.

### Fixed — a green gate that could not see a duplicate (N5)

- `docs/qa-audit/issues.md` carried **three unresolved git conflict markers** (lines 91,
  97, 100) and four copies of its tally paragraph, each claiming a different count:
  34/75, 37/72, 39/70, 35/74. The whole suite stayed green through it.
- The reason it stayed green is the interesting half. `test_the_tally_matches_the_rows_it_summarises`
  used `re.search`, which returns the **first** match and stops. The first copy happened
  to be the correct one, so the check passed and the three contradicting copies — and the
  raw markers beside them — were invisible to the only test that reads this file. A check
  that catches an absence but not a duplication is the case where a green gate is worse
  than no gate.
- The tally is now asserted to occur **exactly once** before its values are compared, and
  the pattern accepts both phrasings in circulation (`34 open rows` and ``34 open `F-` rows``)
  — a duplicate written in the other phrasing is precisely the one a narrow pattern lets
  through, and `main` carries such a pair today.
- New repository-wide ratchet: **no tracked file may contain a conflict marker.** It scans
  `git ls-files`, not `docs/` — the board is where it happened this time; the next one
  lands in a migration or a fixture, where the numbers look plausible and nobody re-reads
  them. Only `<<<<<<< ` and `>>>>>>> ` count as evidence: a bare `=======` is also a legal
  Markdown setext underline, and git never writes it without the other two, so excluding
  it costs no detection and removes the one possible false positive.
- The board's numbers are re-derived from the rows: **34 open `F-` rows, 75 struck, 3 open
  `CB-` rows**, matching the severity table's 37.

### Fixed — re-derivation weighed the same as a person's vote (F-LEARN-03)

- Two paths added exactly `+0.1` to a learning's confidence, carrying very different
  evidence. A **user upvote** is deduplicated per user by the `LearningVote` table — a
  second identical vote is a no-op — and vision §7 makes user feedback the highest
  authority there is. **Re-deriving the same lesson** was deduplicated *not at all*, so
  four `create_learning` calls in one agent run took 0.6 to 1.0, and the number then read
  as certainty earned from one lesson submitted four times.
- Re-derivation now has diminishing returns — the Nth adds `0.1/N` — and a ceiling of
  0.95. **Pumping is impossible by construction rather than by rule.** The first
  re-derivation still moves the number, because an independently re-derived lesson *is*
  evidence; forty of them cannot reach certainty.
- The vote path is deliberately untouched, and a test says so: dampening a person saying
  "this helped" would be the wrong lesson to take from this row. `times_confirmed` keeps
  counting honestly — only the weight changed.
- **Both mechanisms are load-bearing, and a plant proved it.** Raising the ceiling to 1.0
  passed a 40-iteration test, because the harmonic steps need roughly 55 repetitions to
  reach 1.0 unaided. The test now runs to 400 so the ceiling is what is actually left.
- **Two existing tests pinned the flat `+0.1`** and were re-pointed. They asserted the
  increment, which is the thing that made pumping possible — the same shape as the
  freshness test that pinned the word "pull".
### Added — leave a project; bounded member and invite lists (F-PROJ-12, F-PROJ-13)

- **F-PROJ-12** — `DELETE /api/invites/{project_id}/members/me` removes the caller's own
  membership. It is coherent only because F-PROJ-10 shipped first: an owner is **refused**,
  because walking out would leave the workspace with nobody able to manage it — the exact
  stranded state that row was raised about — so the refusal names the transfer route that
  unblocks it. Ownership is read from the member row *or* `Project.owner_id`, since
  checking one would let an owner whose row disagrees with the column slip out.
- The path is `/members/me` rather than `/members/{id}` deliberately: no request can even
  express "remove someone else", so there is no guard that could be forgotten.
- **F-PROJ-13** — both lists were bare `SELECT` by project, with `selectinload(user)` on
  top for members. Invites are the worse case: pending and expired rows are never pruned,
  so that list grows with time rather than with the team. Now bounded (default 500, hard
  maximum 1000).
- **The cap was the easy half.** A page shorter than the total is marked
  `X-Result-Capped: true` with the real number in `X-Total-Count`, and the service logs at
  warning when the cap bites. A capped page returned with no marker is a partial answer
  presented as a whole one. Headers rather than a wrapper object, because the response
  shape is what every existing client is generated against.
- `limit<=0` raises rather than meaning "unlimited" — that reading is how a cap becomes
  decorative — and an absurd limit is clamped, so a caller cannot lift the ceiling by
  asking for more.

### Fixed — a role is a value with a domain (F-PROJ-07, F-PROJ-08, F-PROJ-11)

- **F-PROJ-07 failed *open*, which the row does not say.**
  `ROLE_HIERARCHY.get(min_role, 0)` gave an unknown *required* role a rank of 0 — below
  every real role — so a typo in the required role did not deny access, it granted it to
  everyone including viewers. Measured before changing anything: **143 literal
  `require_role` call sites, all three literals valid** (`viewer` 76, `owner` 46,
  `editor` 21). Latent, and what made it latent was 143 bare strings happening to be
  right with nothing checking them.
- An unknown `min_role` now raises `UnknownRoleError`. The mirror case — a *stored* role
  outside the domain — still fails closed but no longer silently: a member locked out of
  everything by a corrupt row left no trace of why. `VALID_ROLES` and `ASSIGNABLE_ROLES`
  are declared once, and `add_member` checks its argument so the corrupt state cannot be
  created in the first place.
- **F-PROJ-08 — the schema promised a rejection.** The route already answered 400 for
  `owner`, so nothing was reachable; but the schema is what a client generates against.
  `AssignableRole` is declared once and shared with `RoleUpdate`, because ownership has
  one entrance — the transfer route that enforces the receiving owner's plan quota — and
  two schemas offering it independently is how that stops being true.
- **F-PROJ-11 — the losing writer surfaced a 500.** Read-then-insert against the
  `(project_id, user_id)` UNIQUE constraint now rolls back, re-reads, and applies the
  requested role to the winner's row. When the constraint fires and no row appears it
  re-raises: that is not the race, and without the re-raise the code reaches `None.role`
  and blames this function instead of the constraint that fired.
- Two plants were invisible until the tests asked a sharper question. Direct indexing
  into `ROLE_HIERARCHY` already raises `KeyError`, so the explicit check earns its place
  on the **message** — `KeyError: 'Owner'` is loud and useless — and the race branch
  decides **which** error surfaces rather than whether one does.

### Fixed — three DataGate checks that concluded from the wrong thing (F-DG-05, F-DG-06, F-DG-08)

- **F-DG-05 — the bounded-percent interval was tightened on one side only.** `200.0` no
  longer bounds a percentage at all: it is the *warn-only* magnitude threshold for
  **rate** columns, which legitimately exceed 100%. Bounded percents got their own
  hard-fail ceiling of `100.5` — a rounding tolerance — while the floor stayed at `-1.0`,
  so a `conversion_pct` of `-0.9` passed a check whose entire premise is that the column
  is a 0..100 share. A negative share is exactly as impossible as 150%. Now symmetric,
  and a test asserts the **defaults** stay symmetric, because the asymmetry was the
  defect.
- **F-DG-06 — the type-consistency check was wrong in both directions.** It counted
  distinct type *names* and warned above two: `{int, str}` is two and passed — precisely
  the pairing the module's own docstring blames for `"150"` bypassing every value-range
  hard check — while `{int, float, Decimal}` is three and warned, which is what any SQL
  numeric column looks like. A count cannot answer whether types are *related*, so the
  comparison is now by **family**, and a within-family mix is not a mix. `bool` is its own
  family despite being an `int` subclass: a column holding `True` and `3` is not
  consistent, and folding it into numeric is how that goes unnoticed.
- **F-DG-08 — the truncation half was already sound; the cross-stage half was not.**
  `_check_truncation` reads the authoritative `truncated` flag first and treats the
  common-LIMIT heuristic as a labelled fallback. The cartesian check divides one stage's
  `row_count` by its dependency's — and `row_count` is rows **returned**, with `truncated`
  the separate flag saying more existed. Two capped counts give a ratio near 1, so the
  check reported nothing wrong: **a reassuring verdict that was never earned.** It now
  says it could not judge, names which side was capped, and suggests what would make the
  check meaningful. A genuine blow-up on untruncated inputs is still reported.

### Changed — the release scan is proportional to the request (F-GIT-02, F-GIT-03, F-GIT-05)

- **F-GIT-05** was accurate and about *work*, not correctness. `list_releases` resolved
  `tag.commit` for every tag in the repository, built a dict per tag, sorted the lot and
  only then sliced to `max_count` — on a repository that tags each CI build, returning
  100 releases meant thousands of GitPython object resolutions and a full sort, on the
  answer path. Object resolution is the expensive part and is now proportional to the
  request: one `for-each-ref` yields name + date as text, the top `count` are chosen from
  that, and only those are resolved. Reading the ref list stays proportional to the
  repository, inherently — you cannot know which tags are newest without looking at all
  of them.
- Both date forms are asked for (`committerdate` and `*committerdate`) because one is
  always empty: a lightweight tag's ref points at the commit, an annotated tag's at a tag
  object, and a single sort key is undefined for half the tag kinds. **Ordering is
  unchanged** — a test proved the existing commit-date order correct *before* the change,
  which is why the sort key was left alone.
- That test surfaced something else worth keeping: twelve commits made within one second
  have no defined "newest", so the fixture now sets dates a minute apart. An ordering
  assertion over same-second tags tests the tie-break, not the sort.
- **F-GIT-02 does not reproduce.** The inherited risk is `repo_url` transport injection,
  and `RepoAnalyzer.clone_or_pull` validates the URL and branch and pins
  `GIT_ALLOW_PROTOCOL` **itself** — so `_maybe_auto_pull`, which passes both through
  unchecked, inherits the protection rather than having to remember it. That is the shape
  F-GIT-04 lacked, which is why that one was real and this is not. A test now asserts the
  validation lives *inside* the callee, so hoisting it to callers fails instead of
  silently unguarding this path.
- What is real about the flag, and now written where it is defined: it **moves the
  working tree mid-conversation**, so two answers in one session can come from different
  trees and a follow-up can contradict the answer it follows up on.
- **F-GIT-03 was already fixed** by AUD-0819-13, and the handler carries the reasoning:
  `except (TimeoutError, Exception)` read as a narrowing and was not one, since
  `TimeoutError` has been an `Exception` subclass since 3.11. The breadth is deliberate,
  and the pinned invariant is that widening to `BaseException` would start swallowing
  cancellation.

### Fixed — the freshness warnings named the wrong subject (F-GIT-04)

- **F-GIT-04 as written:** W5 built `classify_freshness` (exact AHEAD/BEHIND/DIVERGED
  with counts) and wired it into `KnowledgeFreshnessService`, leaving
  `GitAgent._freshness_warning` on `count_commits_ahead`. One signal, two producers, one
  fixed. The two invisible states matter most there because GitAgent answers from the
  **working tree**: BEHIND means blame and diffs come from a tree the index has already
  moved past; DIVERGED means the two sources can contradict outright. It said nothing.
- All four states now go through the same classifier. Only AHEAD keeps a threshold — a
  clone a commit or two ahead is the normal state of an active repository, and warning on
  it is the noise that trains people to ignore warnings. BEHIND and DIVERGED have none:
  losing history the index still describes is never benign.
- **The worse defect was in the producer W5 did fix.** `classify_freshness` defines
  `ahead` as commits on HEAD the index cannot reach, and `behind` as commits the index has
  that HEAD lacks. The warnings took the knowledge base as their subject without flipping
  the terms:
  - BEHIND read "Knowledge base is N commit(s) BEHIND current HEAD; **pull** before
    trusting answers about recent code." It is the *clone* that lost commits, and a pull
    cannot restore rewritten history.
  - AHEAD promised re-indexing would "capture removed code" when `ahead` means code
    *added*.
  - DIVERGED attributed both counts to the wrong side.
- **A warning that prescribes an action which cannot help is worse than silence** — it
  spends the reader's trust and their time, and the discrepancy is still there afterwards.
- It survived because a test pinned it: `test_behind_emits_pull_warning` asserted
  `"pull" in warning`. Asserting a word is not asserting a meaning. Renamed to
  `test_behind_names_the_clone_as_the_one_missing_commits` and re-pointed, along with two
  other W5 assertions.

### Fixed — a reconnect re-ran the command it had just lost (F-SSH-07)

- `_run_command` caught a lost SSH connection, reconnected, and re-sent the **same**
  command. `asyncssh.ConnectionLost` cannot say whether the command reached the server
  first, so an unconditional retry can apply an `UPDATE` twice — and this path serves
  note execution, batch `/execute` and the agent's `execute_query`, on connections that
  are not always read-only.
- The retry decision is not the connector's to guess. `idempotent` is now a keyword
  argument defaulting to **False**; a command nobody declared repeatable surfaces an
  honest "it may already have run on the server, it was NOT re-sent" instead of being
  applied again on a hunch.
- **The query path computes the answer rather than asserting it.** A read-only
  *connection* makes anything repeatable, because the DB session itself refuses writes;
  otherwise the statement must classify as read-only. That classification reuses
  `SafetyGuard` through a new `core/safety.is_read_only_statement` — comment stripping,
  the multi-statement refusal and the leading-keyword allow-list are already there, and a
  second definition of "read-only" is the kind that drifts from the first. So
  `/* SELECT */ DELETE FROM t` and `SELECT 1; DROP TABLE t` are both refused a retry.
- The other twelve call sites — introspection for all four engines, plus the connection
  and SSH probes — declare `idempotent=True` with a reason, and an AST test holds them
  to it.
- **My tests were wrong first**, and instructively: they counted `run` calls, but the
  reconnect path sends a liveness probe of its own, so the count answered a different
  question. They now record every send by text and assert the *original command* was not
  sent twice.

### Fixed — per-key lock lifecycle on the SSH seam (F-SSH-05, F-SSH-09)

- **F-SSH-09 was accurate.** `close_for_config`, `cleanup_idle` and `close_all` each
  popped `_tunnels` and `_refs` and none touched `_locks` — one `asyncio.Lock` per
  distinct cache key, forever. The key carries a credential discriminator, so rotating a
  password mints a new key and a new lock, and deleting a connection leaves its lock.
- **The obvious fix is a trap.** Popping a *held* lock is worse than the leak: the next
  caller builds a fresh one and two coroutines end up inside the critical section
  together. `_release_lock` checks `locked()` and pops in the same synchronous step —
  nothing interleaves on one event loop, and an `asyncio.Lock` queues waiters only while
  held, so `not locked()` means nobody is queued. A held lock is skipped and
  `cleanup_idle` sweeps what was skipped; best-effort without a later sweep would leave
  the leak in exactly the cases that cause it.
- `_MEMORY_PINS` is deliberately **not** treated as the same bug: a pin is meant to last
  the process lifetime, which is the point of a memory pin.
- **F-SSH-05 does not reproduce.** `_connect_with_memory_pin` runs read-key → compare →
  pin with zero `await`s, and `_host_key_blob` is a plain `def`, so two concurrent
  first-connects cannot both see "unpinned". The evidence is that both concurrency tests
  written to fail **passed against unmodified code**. A lock would be complexity for a
  race that cannot happen; an AST test now asserts no `await` appears between reading the
  pin and writing it. Planting `await asyncio.sleep(0)` there fails two tests — the guard
  and the race test — which shows the described mechanism is real and merely absent.

### Security — the SSH pre-command hatch was five switches in one (F-SSH-03, F-SSH-04)

- **F-SSH-03.** `SSH_PRE_COMMAND_ALLOWLIST_ENABLED=false` returned the input untouched,
  disabling five protections at once: the 20-command cap, the 512-character limit, the
  non-empty-string check, the shell-metacharacter screen and the command-shape allowlist.
  Only the last is allowlist *policy*. The flag is documented as an emergency hatch for
  an unusual bastion command — and an unusual *shape* is a different request from command
  substitution. The hatch now relaxes exactly one check; `;`, `|`, backticks, `$(`,
  newlines and both caps hold either way.
- Opening it logs **once per process**. On every call it would be the noise that teaches
  people to ignore warnings; never, and a disabled screen stays invisible for as long as
  the setting survives.
- Rating kept at Low deliberately: the flag defaults to `True` and nothing sets it, so
  this was a foot-gun rather than a live hole. But a hatch that silently opens the
  injection surface is one nobody can safely use, which made the documented escape route
  unusable in practice.
- **F-SSH-04** is accurate about the code and was **not exploitable**, and both halves
  are worth stating. `db_port` was the one placeholder excluded from `format_template`'s
  escape list, and it had no path in: the request schema bounds it to 1..65535, the column
  is `Integer`, and both `ConnectionConfig` construction sites build from the model.
  Fixed by escaping **every** value rather than adding one more name to the list — an
  allowlist of *which values are dangerous* goes stale the moment a template gains a
  placeholder, and `shlex.quote` of digits returns the digits.

### Security — the BM25 snapshot is no longer a pickle (F-KNOW-06)

- **The row named its own ordering — "swap to safe format *before* F-KNOW-07" — and I
  broke it.** F-KNOW-07 and F-KNOW-12 both shipped first, and F-KNOW-12 *widened* the
  exposure in between: the start-up reconcile it added reads a snapshot in both the web
  and the worker process, on every boot.
- `pickle.load` executes whatever its payload says. The stored form is now data, not
  opcodes: the **tokenized corpus** is persisted as gzip JSON (`{id}.json.gz`) and
  `BM25Okapi` is reconstructed on load, so nothing on disk is a class instance — and the
  file is inspectable with `zcat`.
- **`pickle` is not imported by the module at all**, asserted on the import graph.
  *Unused* is not *absent*: a module that still imports it invites the next person to
  reach for it, and a grep for the primitive keeps finding a hit.
- **A leftover `.pkl` is never read** — not once, not to migrate. Reading it "just for
  the upgrade" keeps the primitive alive for exactly the window that matters. It is
  deleted on build and on delete, and the F-KNOW-12 reconcile rebuilds the snapshot from
  Postgres for free — which is what makes the schema-version bump safe.
- **Cleaning up after the bump:** it also invalidates the per-connection *schema*
  snapshots, which the DB-index pipeline builds rather than the repo index. Leaving those
  to rot until someone re-indexes a database would be a gap this change introduced, so
  `bm25_local_reconcile` gained a schema pass under its own `schema_retrieval_enabled`
  flag.
- Twelve stale `.pkl` references in code comments, `CLAUDE.md` and `docs/ROLLOUT_M1_M6.md`
  corrected in the same change.

### Fixed — the BM25 snapshot was written on one dyno and read on another (F-KNOW-12)

- **The row I wrote said "dense-only after every restart". The measurement is sharper.**
  `Procfile` declares `web` and `worker` as separate Heroku process types, so they have
  separate ephemeral filesystems, and `bm25_data_dir` is a local path with no shared
  volume. The repo index **writes** the `.pkl` in the worker; every reader on the chat
  path runs in the web dyno. The file was written on one machine and read on another, so
  the BM25 leg had **no snapshot to read at all** — while `hybrid_retrieval_enabled` read
  as on the whole time.
- **Shared storage was the wrong fix.** The snapshot is derived data: it is built from
  `KnowledgeDoc` rows in Postgres, with no clone, no network and no LLM. Each process now
  rebuilds what it is about to read — `app/ops/bm25_local_reconcile.py`, wired into the
  web lifespan (off the boot path, so tokenizing does not delay accepting requests) and
  the ARQ worker's `on_startup`.
- **Deliberately not advisory-locked**, unlike the other two reconciles beside it. They
  coordinate a single shared outcome in the database; this produces a file on *each*
  process's own disk, so a lock would let one dyno satisfy the check while the other still
  reads nothing.
- **Only missing snapshots are rebuilt, never stale ones.** At boot there is no clone, so
  the true head SHA is unknowable; stamping the last *indexed* commit and presenting it as
  current is a claim this process cannot support. Staleness stays with
  `_repair_bm25_if_stale`, which has a clone.
- A project with no docs is skipped rather than given an empty snapshot — that would turn
  `no_snapshot` (a real gap, reported since F-KNOW-07) into a silent `no_match`. The guard
  is asserted where it lives, because the caller's own filter makes the branch unreachable
  and a plant removing it left every behavioural test green.
- Confirming measurement in production: `retrieval_degraded_total{leg="bm25",reason="no_snapshot"}`
  should fall to zero after a boot.

### Added — encryption key rotation (F-CONN-05)

- **There was one key and no way off it.** Swapping `MASTER_ENCRYPTION_KEY` made every
  stored credential permanently unreadable, so the only path was a hand-written
  re-encryption script — which meant the key was never rotated. `MASTER_ENCRYPTION_KEY`
  is now the only key that **writes**; `MASTER_ENCRYPTION_KEYS_OLD` is a comma-separated
  list of retired keys kept for **reading**. Rotation is two config values and a deploy,
  with nothing unreadable at any point.
- Two variables rather than one ordered list, on purpose: the primary is the one thing
  that must never be ambiguous, and a stray comma in a single list would silently change
  which key writes. **A malformed retired key raises at first use** — a silently-skipped
  entry is how a rotation appears to succeed while leaving rows nobody can read.
- **Retirement is made reachable, and countable.** `app.ops.encryption_reconcile` detects
  the primary key's fingerprint changing at boot and sweeps every stored secret onto it —
  advisory-locked, idempotent, never blocks boot, mirroring `embedding_reconcile`. The
  marker advances **only on a clean sweep**: a row readable by no configured key leaves
  the status `partial`, names the row, and tells the operator to keep the old key.
  `pending_rotation_count` is the retirement gate; zero is the green light.
- The deploy marker is a SHA-256 prefix of the key, never the key — it is written to the
  database and appears in logs.
- **The column set is derived, not remembered.** A test compares the sweep's map against
  every mapped column whose name ends in `_encrypted`, and it immediately found a seventh
  that an AST sweep over `encrypt(` calls could not see, because nothing writes it:
  `ProjectRepository.auth_token_encrypted` (now swept anyway, and tracked as F-REPO-04).
- Runbook: `SECURITY.md` → *Rotating the encryption key*, including the table of boot-log
  outcomes and the one irreversible mistake available (clearing the retired key on a
  `partial`).

### Added — transfer project ownership (F-PROJ-10)

- **The owner was permanent.** `update_member_role` refuses to touch an owner and the
  role route's schema accepts only `editor`/`viewer`, so no request could appoint a
  successor or resign — an owner leaving took the workspace with them and there was no
  in-product fix. New `POST /api/invites/{project_id}/transfer-ownership` and a "Make
  owner" row action visible only to the owner.
- **Both records move together.** Ownership is readable from `Project.owner_id` *and*
  from a member row, so changing one leaves two owners. The plant that moved only the
  column was invisible to every role assertion — `get_role` falls back to the column —
  and what actually breaks is the members list, which would print the project's owner as
  a viewer. That is the assertion the test now makes.
- **The receiving owner's plan quota is enforced**, before any write. Quotas count
  projects by `owner_id`, so a transfer that skips the check is a plan-limit bypass
  wearing a feature's name.
- **The target must already be a member** (transfer is not a covert access grant), and
  the old owner is **demoted to editor, not removed** — losing access is a different
  decision from losing ownership, and only the second was asked for.
- **The stranded case is what the finding is really about.** `owner_id` is
  `ondelete="SET NULL"`, so a deleted account leaves a project with no owner and no
  member who may appoint one. The route therefore does **not** gate on
  `require_role(..., "owner")`: that check would 403 everyone on exactly the project the
  feature exists to rescue. An admin can transfer it; a member claiming it for themselves
  gets 403, because self-appointment is the escalation that guard is for.
- The confirm names the demotion and that it cannot be undone by the actor. A confirm
  that omits the consequence asks someone to agree to something they were not told.

### Fixed — a run nobody could tell was stuck (F-SCHED-03)

- **The race the row named does not reproduce; the hole is its mirror image.**
  `_stale_run`'s NULL-heartbeat branch demands `started_at < cutoff`, and `heartbeat()`
  writes a beat before its first interval, so a just-started run is never reaped early —
  two tests written for this assertion were green against the unmodified code. What no
  branch matched was a `running` row with **neither** reference. `IndexingRun.started_at`
  is nullable, so such a row lived forever: the spinning-UI failure the reaper exists to
  end.
- "Age unknown" is now stale. Reaping is the safe direction, because `REAP_ERROR` lets
  `RunCoordinator` reconcile a run that turns out to still be alive — whereas nothing ever
  reconciles a row nobody can see is stuck. The state is unreachable through today's code
  (`run_coordinator.py:189` sets both columns), which is exactly why nothing else would
  ever report that it had stopped being unreachable.
- **Reaping it silently would swap one invisible state for another** — a run flipped to
  `failed` with no account of why. The count is taken before the update and logged at
  warning naming the invariant that broke, and deliberately **not** on an ordinary timeout
  reap, which keeps its own info line.
- `_stale` gets no equivalent branch on purpose: `updated_at` is NOT NULL on all three
  models it serves, so it would be defensive code no test could reach.
- Checked and **not** the defect: a long stage starving the heartbeat. `code_symbol_embed`
  runs 23+ minutes in production, but it goes through `asyncio.to_thread`, so the beacon
  task keeps getting scheduled.

### Fixed — one request, one wall clock (F-SQL-03)

- **Two of this finding's three multiplications were already closed; the third was
  invisible to both fixes.** `sql_agent_deadline_enabled` (2026-08-08) bounded the SQL
  tool loop and Path A threads the remaining wall clock down; ORCH-V02 bounded the
  per-stage × validation × data-gate retries inside `StageExecutor` and checks the
  deadline inside every retry loop. But `StageExecutor.execute` computed
  `deadline = monotonic() + budget` **on entry**, and `_run_pipeline_replans` re-enters it
  once per replan — so Path B's worst case was `(1 + max_pipeline_replans)` times the
  budget: **540 s against a documented 180 s limit**, plus a planner LLM call before each
  replan and the final synthesis, all outside any of it. ORCH-V02 had bounded the retries
  *inside* one plan and left the plan count multiplying that bound.
- `_new_pipeline_deadline()` establishes it once per request. It is passed to all three
  `executor.execute()` entries and into the replan loop, which refuses to start another
  plan once it is spent — the check sits **before** the replan, because a replan is an LLM
  call plus a whole fresh execution, the most expensive thing that loop can do.
  `execute()` still computes a budget when handed none, so the eval harness and
  standalone callers are unaffected.
- **Two of six plants walked past every behavioural test.** They enter at the replan loop,
  so dropping the deadline at the *initial* executor entry was invisible to all of them.
  Caught by AST tests that ask the wiring question directly: within one method, the initial
  `executor.execute` and the `_run_pipeline_replans` that follows must be handed the same
  deadline name, and no `executor.execute` may omit it.
- A test that **hung** under one plant was rewritten. Its stub never recorded a stage
  result, so whenever the deadline check did not fire the stage loop spun forever — and a
  test that hangs under a defect reports a CI timeout, which is indistinguishable from an
  infra flake. The stub now records a result the way the real collaborator does, so the
  same plant produces a clean assertion failure.

### Fixed — the degradation metric fired on the healthy path (F-KNOW-07)

- **`retrieval_degraded_total` existed since W0, and that was the problem.** `BM25Index.query`
  returned `[]` for five distinct causes and `_run_bm25` added two more; the caller labelled
  every one of them `reason="empty_result"`. One of those causes is healthy — a working index
  whose query had no lexical overlap — so the counter fired on the normal path and a non-zero
  value proved nothing in either direction. Nobody could tell from production whether the BM25
  snapshot had survived the last restart, which is the fact the row was raised about.
- `query_with_reason` / `load_with_reason` now carry the cause: `no_snapshot`, `corrupt`,
  `schema_mismatch`, `no_query_tokens`, `no_match`, `score_error`, plus `timeout` / `error` from
  the leg runner. **`no_match` and `no_query_tokens` are not counted at all** — the index worked.
  `query()` keeps its list-only contract, so no other caller changed.
- **The same class backs `schema_{connection_id}.pkl`**, and that miss was a `logger.debug` —
  invisible in production, while `schema_retrieval_enabled` still read as on. Now counted as
  `leg="schema"` and logged at info, with **no** reader-facing line: that path has a working
  relevance safety net, and a warning on every query after a restart is the noise that teaches
  people to ignore warnings.
- **The reader's sentence follows the cause.** "Returned nothing for this question", said of a
  missing index, sends someone to rewrite a question that was never the problem while half the
  search was never consulted. A missing/corrupt/stale index now reads "keyword search is
  unavailable for this project … re-indexing the repository restores it"; a timeout reads "did
  not respond in time".
- The dense leg has no cause channel — a missing collection and a genuine no-match both surface
  as `[]` — so its label is `empty_cause_unknown` rather than borrowing precision it does not
  have (tracked as F-KNOW-11).
- **Shared storage is not done and is not claimed.** BM25 snapshots still live on the dyno's
  ephemeral disk; hybrid retrieval really is dense-only after every restart until a reindex. This
  change makes that loss *measurable*, which was the row's own prescribed first step (F-KNOW-12).

### Fixed — dashboard card freshness (F-VIZ-01)

- **A dashboard card said how old its data was; it could not say whether that was a
  fault.** The finding read "no freshness signal", and a signal existed
  (`frontend/src/app/dashboard/[id]/page.tsx:320`). Four things it could not express are
  now expressed: the age is labelled ("Data from 3d ago" / "Never run") because the page
  header already prints "Updated …" about the dashboard itself; a card that declared a
  `refresh_interval` and exceeds twice it says the schedule is not being kept, while a
  card that declared none carries no marker (age alone cannot tell a stale number from a
  broken promise); past-due interval cards run once on open instead of waiting a full
  period, since `setInterval` fires first only after one and the load path merely read
  stored snapshots; and a failed refresh lands on the card rather than in
  `catch { /* */ }`. All three refresh paths — open, tick, Refresh All — share one
  function. Cards with no declared interval are still never executed by opening the page.
- **The board's own evidence checker truncated `.tsx` to `.ts`** — a lazy quantifier with
  `ts` ahead of `tsx` in the alternation. It surfaced as a missing file here; with a
  `page.ts` beside the `page.tsx` it would have passed while verifying the wrong file.
  Alternation is longest-first and followed by a `(?!\w)` guard, with a test on the
  extractor itself.

### Fixed — a failed email returned 200 and said nothing (2026-08-21)

F-PROJ-06 was recorded as *"commit-then-await-email → partial-success 500s"*. Measured, the
opposite happens. `EmailService._send` caught everything, called `logger.exception` and
returned `None`, so a failed send never reached the route: it answered **200 with an
invitation the recipient will never hear about**. Retrying then returned 409 *"Invite already
pending"*, which reads as *already done* and confirms the sender's wrong belief.

A 200 hiding a failure, not a 500 hiding a success — and `vision.md` §7 either way.

One mechanism, a decision per call site, because the consequences differ:

- `_send` and all six senders return `bool`. Still no raise: the row is already committed,
  and turning a notification failure into a 500 would say the whole operation failed.
- **Invite create and resend report `email_sent`.** Resending is what somebody does
  *because* they suspect the first never arrived, so `{"ok": True}` from a resend that did
  not send is the worse of the two lies.
- **Registration reports `verification_email_sent`.** Without that mail the account cannot
  verify and the user waits for a link that will never arrive.
- **The duplicate 409 now names the resend route** instead of reading as *done*.
- **`forgot_password` deliberately stays silent.** It answers a uniform `{"ok": True}` so the
  response cannot be used to probe which addresses exist, and a field that appears only when
  a reset was actually issued rebuilds that oracle. The reason is written at the call site so
  the next reader does not "fix" the silence.

`None` and `False` are kept distinct throughout: *not attempted on this response* is not the
same claim as *we tried and it did not go*.

Five planted defects, and **four walked past the first version of the tests** — asserting that
a response field *exists* says nothing about whether the route populates it. The replacements
drive the route with a real minimal `Request` (it carries `@limiter.limit`, and faking that
would mean patching machinery the test has no business touching) and check the registration
hand-off as a **call argument in the AST**, because a name appearing somewhere in a function
says nothing about where it goes.


### Security — a plan change through the Customer Portal did not change the plan (2026-08-21)

`_resolve_plan_id` read `metadata.plan_id` off the Stripe subscription and returned it
immediately, consulting the price only when metadata was absent.

Stripe's `metadata` is written once, when our Checkout session creates the subscription, and
**does not change when the price on that subscription changes**. So a customer moving plans
through the Customer Portal kept the plan they originally bought (F-BILL-01):

- **downgrade Team → Pro** — they pay Pro and keep Team's limits;
- **upgrade Pro → Team** — they pay Team and keep Pro's.

Both directions are wrong and both are money.

The price is what Stripe actually charges, so the price is now the authority. Metadata is
consulted for exactly one situation — the price is real and no catalog row matches it, which
means the catalog is behind Stripe. Falling back there beats returning `None`, because the
caller leaves `sub.plan_id` untouched on `None` and a paying customer would silently keep
whatever they had. That fallback logs at warning naming both the price and the metadata plan,
since a stale catalog otherwise surfaces only as somebody's wrong entitlement.


### Fixed — the result label said "Total rows" and the number was rows returned (2026-08-21)

`QueryResult.row_count` is set by every connector to `len(data)` **after** the row cap and
the byte cap. It means rows *returned*. The formatter the model reads said `Total rows: N`,
so a query matching fifty thousand rows against a thousand-row cap produced
`Total rows: 1000` (F-SQL-02).

Where truncation was detected, the banner above it already said "capped at 1000 rows (the
database has more)" — a prompt contradicting itself, with the mislabelled line reading like
the fact. **The two consumers already disagreed**, and that is what located it:
`answer_validator.py` wrote "rows returned" while the formatter wrote "Total rows".

An agent told it has the total states a total, and the user cannot see that it counted a
page. `vision.md` §7, not wording.

The line now reads `Rows returned: N`, with a partial marker when the result was truncated,
so the count and the banner agree.

**Three producers wrote that claim, not one.** An AST sweep ran before the finding was
closed — because fixing the site you found and asserting completeness is a mistake this
audit had already made twice — and turned up `viz_agent._summarize_results`, which is what
the chart layer reasons over, and `tool_dispatcher`'s enrichment summary, where a model may
compute a share from the number. A caption carrying a total it does not have is a wrong
number in a picture, and nobody re-checks a picture. Also closed: F-KNOW-08's board
row, which had stayed open for two iterations after the clone cleanup shipped in #194.

### Added — the board's own citations have to resolve (2026-08-21)

`docs/qa-audit/issues.md` records what was found and what was done, and nothing checked that
its evidence existed. Two kinds of drift, both real:

- **F-KNOW-08 was left open after the work shipped**, noticed by accident while reading the
  list for something else.
- **F-EXP-01 cited `tests/unit/test_demo_seed.py`** — a file renamed in the same iteration
  that wrote the citation. The row read as verified and pointed at nothing.

`test_board_evidence_resolves.py` asserts every cited path exists, that the stated tally
equals the rows it summarises, and that there are closed rows to check at all — a regex
matching nothing passes everything downstream by vacuity and looks green doing it.


### Fixed — the rules budget existed at two call sites of five, and CLAUDE.md said otherwise (2026-08-21)

Rule text goes straight into an LLM prompt, and nothing in the code bounds its size: files
an operator drops in `rules/` plus rows a user adds through `manage_custom_rules`.
CLAUDE.md described this as injected "with budget-aware truncation". Measured, that held at
two of five callers:

| site | cap |
|---|---|
| `orchestrator.py:605` | 2000 chars |
| `sql_agent.py:1991` | 3000 chars |
| `sql_agent.py:710` — the `get_custom_rules` tool | none |
| `sql_agent.py:1974` — repair | none |
| `code_db_sync_pipeline.py:509` | none |

Both existing caps sliced the joined string, cutting the last rule mid-sentence and
reporting `"... (truncated)"` — which tells the model something was removed and not what,
so it cannot tell the user its answer may ignore rules they wrote (`vision.md` §7).

The budget now lives in `rules_to_context` (`RULES_CONTEXT_MAX_CHARS`, default 3000):

- **Whole rules are dropped, never half of one.** A truncated instruction is one the model
  may still follow.
- **The notice carries a count** — "N of M rules omitted" — so the degradation is
  reportable rather than merely present.
- **A single rule larger than the whole budget is cut and named**, pointing at the setting
  to raise. Of the three bad options for that case — keep it whole and blow the prompt,
  drop it silently and lose the user's business logic, or cut it — only the third can be
  reported. It was found by a pre-existing test, not by the new ones.

CLAUDE.md's sentence is corrected in place rather than quietly brought into line, because
the way it was wrong is the useful part.


### Security — two concurrent creates both passed the same quota check (2026-08-21)

`enforce_connection_quota` ran `SELECT COUNT(…)`, compared, and returned; the insert
happened afterwards in the route. Two concurrent requests both counted `N-1`, both passed,
and both inserted — a plan allowing one connection ended up with two (F-BILL-02). Creation
is rate-limited to 10/minute, which bounds how far it goes and does not stop it.

A row lock on the owner (`SELECT … FOR UPDATE` on `users`), taken **before** the count,
serialises quota decisions for that user and leaves different users uncontended. No counter
is introduced that could drift out of step with the rows it counts.

**Honest about scope.** `FOR UPDATE` is a Postgres guarantee; SQLite's driver accepts the
clause and ignores it. Production is Postgres, and SQLite dev is a single-writer database
where the interleaving this race needs cannot happen — so the guard is real where the race
is real and inert where it cannot occur. The tests assert the lock is *requested*, because
asserting that it *serialises* is something SQLite cannot be made to demonstrate.

- A lock failure logs at warning and lets the check proceed. Refusing the write would trade
  a rare over-count for a hard outage.
- An unlimited plan returns before the lock: serialising a decision already made is
  contention bought for nothing.
- `_db_returning` in the billing tests keyed on call order and broke the moment a query was
  added ahead of the count, failing with `StopAsyncIteration` — which says nothing about
  quotas. It now answers the lock and leaves the ordered sequence for the lookups that
  genuinely rely on it.


### Fixed — a done-callback is not a lifetime, and my own previous fix missed half its sites (2026-08-21)

**F-PROJ-05.** The named route already used `spawn_tracked`, so the *silent* half was
closed before the row was read. The retention half was open in three places the row does
not mention — `batch.py`, `data_investigations.py`, `chat_feedback.py` — each assigning a
task to a local, attaching a done-callback and returning. asyncio keeps only a **weak**
reference, so the handler returning is what makes the task collectable mid-flight; `chat.py`
documents the same hazard in its own words. All three use `spawn_tracked` now.

**F-SCHED-04, again.** That fix declared `allow_in_process=False` at three heavy `enqueue`
sites and its test asserted exactly those three by name. An AST sweep found three more:
manual sync-now, a repo-index retry, and the daily-sync cron loop — which runs **inside the
web dyno**, so a broken Redis put the entire daily sync in the process serving requests.

> A test written from the list of things you changed cannot tell you what you missed.

Both checks are now sweeps derived from the code rather than enumerations:

- Every `enqueue` of a heavy task must pass the guard — plus an assertion that the sweep
  finds call sites at all, because a sweep matching nothing passes everything downstream by
  vacuity and looks green doing it.
- No route may assign a task, attach a callback and return. Asked as an AST question —
  *is the name used for anything besides `add_done_callback` inside its function?* — after a
  25-line text window produced two false positives on tasks that are awaited and cancelled
  further down.

`main.py`'s `coro_factory` still runs where no Redis exists; the guard only applies when
Redis is configured and the enqueue throws, and the comment says so at the call site.


### Fixed — a malformed `cards_json` rendered a shared dashboard as empty (2026-08-21)

F-VIZ-02 was filed as a stored-XSS vector and correctly downgraded — React escapes its
children, so nothing executes. The residual was quieter than "unvalidated storage" sounds.

`parseCards` is `try { JSON.parse(json) } catch { return [] }`, so a malformed string — or
valid JSON of the wrong shape — renders as an **empty dashboard**. Dashboards are shared by
default, so one bad write shows everyone else a page with nothing on it and no sign that
anything is wrong.

`cards_json` is now validated at the write boundary against the contract the consumer
declares (`frontend/src/lib/api/types.ts:502`): a JSON array of objects, `note_id` a
non-empty string, `viz_config` an optional object, `refresh_interval` an optional number,
and at most 200 cards.

- **The card cap bounds work, not bytes.** The viewer issues one note fetch per card, and
  the existing 500 KB payload cap allows roughly thirty thousand `{"note_id":"x"}` entries.
- **`viz_config`'s interior is deliberately not inspected.** The viewer treats it as opaque
  and hands it to the chart layer; validating it here would invent a contract nobody wrote.
- **Create and PATCH share one `_DashboardCardRules` base**, so the rule cannot be added to
  one and forgotten on the other.
- **Writes only.** A row stored before this change reads exactly as it did: making a legacy
  row fail to *load* would turn a cosmetic problem into an outage.


### Fixed — a session could expire and leave the app holding the profile (2026-08-21)

`handleSessionExpired` fired `void import("@/stores/auth-store").then(({ useAuthStore }) =>
useAuthStore.getState().logout())` and set `window.location.href = "/login"` on the **next
synchronous line**. The browser begins unloading the document immediately, so the `.then`
may never run — and the only part of `logout()` that outlives a navigation is
`storage.removeItem("auth_user")`, the profile kept for instant UI paint.

So a session expires, the user lands on `/login`, and the app still holds their profile
against a cookie the server has already rejected. Whether they see it depended on a race
nobody chose (F-AUTH-16).

The teardown is synchronous now and the dynamic import is gone. The in-memory store dies
with the document either way, so importing it to mutate memory before leaving was work that
could only fail to happen; what has to happen before the redirect is clearing the persisted
copy. Each `removeItem` is individually guarded, because Safari private browsing can throw
on storage access and a session that cannot be cleared must still redirect rather than trap
somebody on a page that no longer works.

**Found through a CI failure that reported every test passing.** The floating import landed
after vitest tore the environment down:
`EnvironmentTeardownError: Cannot load '/src/lib/api/index.ts' … after the environment was
torn down` — 683 tests green, runner exiting 1. The test file had already grown an
`afterEach` waiting one macrotask to paper over it, which is enough on a laptop and not on
a CI runner. That workaround is removed rather than left in place: it was the visible half
of a real bug, and keeping it would hide the regression if the floating import came back.
Frontend suite is 688 passed, exit 0.


### Changed — the silent-degradation ratchet now measures silence, not breadth (2026-08-20)

`test_broad_handlers_returning_a_degraded_value_do_not_grow` counted every broad `except`
returning a literal. It was raised four times in one day, and every justification was the
same: *this one logs at `error` with a traceback*. Measured at the fourth: of 81 such
handlers, **37 log at warning or above and 44 do not**.

The ratchet was flagging code that complies with its own failure message. It now counts
only handlers that degrade **without** announcing it — baseline 44, and lower is better.

That is stricter per instance, not looser: the old rule forbade a shape 37 compliant
handlers shared, and the new one forbids exactly the shape behind the 2026-08-09 incident,
where a `TypeError` became `""` under a `debug` log. Planting a silent handler goes red;
planting the same handler with an `error` line stays green — the old version could not tell
those apart, which is why it had stopped measuring anything.

### Fixed — an ARQ enqueue failure ran the repo index inside the web dyno (2026-08-20)

`enqueue()` had two situations and one warning for both. With no `REDIS_URL`, the
in-process `asyncio.create_task` path **is** the intended mode — that is how dev runs.
With Redis configured, an `enqueue_job` that throws means something is wrong with Redis,
and the code logged a warning and ran the job here anyway (F-SCHED-04).

For `run_repo_index` that is the pipeline measured at ~1 GB peak, executing inside the
dyno that serves user requests. It either OOMs the API or badly degrades latency, and the
only trace is one line at a level nothing alerts on.

- **No Redis** → in-process, `INFO`, unchanged.
- **Redis configured and failing** → `ERROR`, naming the task, because a warning is where
  a broken Redis goes to die.
- **`allow_in_process=False`** lets a call site say that running here is not a substitute.
  It returns `None`, so the caller surfaces a retryable failure instead of a gigabyte
  quietly relocating into the web process. Declared at `run_repo_index`, `run_db_index`
  and `run_code_db_sync` — all three already gate on `is_arq_active()`, so they reach the
  fallback only on this exact fault.

The fallback itself is kept. For light work a Redis blip should not lose the job, and
removing it would trade a rare incident for a common one.

### Fixed — demo connections created before the fix pointed at `:memory:` (2026-08-20)

Found by the post-deploy check for the demo work, not by a test. Production held one
connection with `db_type='sqlite'` and `db_name=':memory:'`, created 2026-06-05:

```
 db_type | db_name  | n |   first    |    last
---------+----------+---+------------+------------
 sqlite  | :memory: | 1 | 2026-06-05 | 2026-06-05
```

Before the demo work it failed with `Unsupported adapter: sqlite`; after it, the new
connector **refuses** `:memory:` at connect — a better error for the same empty screen. So
F-EXP-01's promise held for connections created after the fix and not for the ones created
before it, which is the half of a fix a test suite cannot see (F-EXP-06).

Migration `d3e4f5a6b7c8` rewrites `db_name` to `./data/demo/demo_<owner>.db` and flips
`is_read_only`. Nothing else is needed: once the path is inside `DEMO_DB_DIR`, the
already-shipped `repair_demo_db_if_missing` in `ConnectionService.to_config` seeds the file
on the next config build — self-completing, no operator step and no user action, the same
shape as the embedding reconcile.

`downgrade` restores the path and deliberately does **not** hand back write access:
reverting a path rewrite is not a reason to change a privilege, and the asymmetry is the
safe direction. Verified up and down on a fresh database with two control rows — a
postgres connection and a mysql one named `:memory:`, the second because the first did not
earn the migration's `db_type == "sqlite"` clause.


### Security — a failed provider silently sent the request to a different vendor (2026-08-20)

`LLMRouter` walks a fallback chain, and the messages it retries with are the user's
question, their database schema and their query results. When the chosen provider failed,
that content went to the next vendor with nothing saying where — the existing log line
reports that a provider *failed*, not where the request was sent next — and no deployment
could make its choice binding (F-LLM-01).

That is a data-processing question, not only a reliability one: a deployment that chose
one vendor because that is who its customers were told about had no mechanism to hold the
line and no record afterwards that it was crossed.

- **Crossing a provider boundary now logs at WARNING**, naming the vendor that failed, the
  vendor that received the request, and what was in it. On **both** fallback loops — the
  streaming path walks its own copy and would otherwise have kept the old behaviour, which
  is how one of two loops keeps an old rule.
- **`LLM_ALLOW_PROVIDER_FALLBACK=false` makes the choice binding.** A refusal ends the
  chain, so the caller still raises `LLMAllProvidersFailedError` carrying the real outage —
  the reason the request could not be served is the provider being down, not the setting,
  and the setting's own line sits beside it in the log.
- **The default stays on.** Turning fallback off for everyone would trade every
  deployment's resilience for a guarantee most never asked for — the same argument as the
  connection-host guard, and the same conclusion: a control that breaks the normal case
  gets switched off, and then it protects nobody. The disclosure is not opt-in.
### Fixed — `accept_invite` runs in one transaction, and the finding it closes was wrong (2026-08-20)

F-PROJ-03 read *"commits inside `begin_nested()` → 500 on idempotent re-accept."* Measured
on SQLAlchemy 2.0.51 before anything was changed: **it does not 500.**
`test_does_not_duplicate_if_already_member` has always passed, and a direct reproduction
raised nothing and persisted the row — a `commit()` inside an open SAVEPOINT deactivates
the savepoint transaction, which then exits quietly. That bookkeeping lives in
`SessionTransaction`, shared across dialects, so Postgres does not differ.

The smell was real even though the symptom was not:

- **The savepoint bought nothing.** The early return committed inside it and the normal
  path committed after it, so no rollback path existed for it to provide. A savepoint that
  never rolls back reads as a guarantee and is decoration.
- **It worked by accident of the library version.** A SQLAlchemy that tightens
  commit-inside-savepoint would have produced exactly the 500 the board already believed
  in.

Now one transaction, committed once, with the `IntegrityError` retry that was always the
real concurrency guard. Four tests pin the behaviour the block is meant to have — accepting
twice settles the same way, an existing member is not silently upgraded, an expired invite
leaves no membership and stays `pending` — because removing a transaction boundary is the
kind of change whose damage shows up somewhere else.

### Fixed — the WebSocket relay stopped giving up on quiet, and stopped a session per connect (2026-08-20)

Both on `/api/chat/ws/{project}/{connection}`, documented public API (`API.md:206`) that
the product's own UI does not use — it speaks SSE. Both were filed with a user-facing
impact this code cannot produce (a tab reload opens no WebSocket; the reasoning panel is
fed by SSE); the findings survive for third-party clients with the severity re-argued.

**F-CHAT-03.** The relay was `asyncio.wait_for(queue.get(), timeout=60)` with
`except TimeoutError: logger.debug(...)`, so sixty seconds of quiet ended the event stream
while the run continued — the client got nothing more and no reason, and the line saying
so was at debug, invisible at production level. An unnamed number, five times tighter than
the `ws_idle_timeout_seconds` beside it.

A gap in events is not the end of a run, and the SSE relay in the same file has always
known that. The WS relay now has its shape: poll on `ws_event_relay_poll_seconds` (0.5),
continue on a gap, and stop at `ws_event_relay_timeout_seconds` (900) if a run never
reaches `pipeline_end`. Extracted to `relay_workflow_events` so both halves — *survives a
quiet period* and *still ends at the deadline* — are testable without a WebSocket
handshake; neither was reachable through the endpoint in a unit test.

**F-CHAT-02.** Every connect wrote a session row, before the receive loop and
unconditionally, so a client that connects and sends nothing leaves one behind — and they
reach the session list a user reads, not only the table. Lazy creation is ruled out by the
protocol: `session_created` is sent immediately after the connect, so the client is
promised an id before any message exists.

`ChatService.get_or_create_empty_session` reuses this `(project, connection, user)`'s
**empty** session instead, bounding the orphans to one per triple with the contract
unchanged. A session someone has spoken in is never handed back — resuming a stranger's
conversation because it shares a triple would be far worse than the row it saves.


### Security — where a connection is allowed to point, and why the obvious guard was wrong (2026-08-20)

`db_host`, `ssh_host` and a DSN's host are user-supplied and reach a socket, so an
authenticated user could aim one at the cloud metadata endpoint or at the app's own Redis
and read the connection-test error as an oracle for what answered (F-CONN-04).

**The existing SSRF guard's default could not be copied.** `validate_repo_url` refuses
every non-public address, which is right for a git remote — a public git host is the
normal case. A database is the opposite: most deployments reach theirs at `10.x`,
`192.168.x` or `127.0.0.1`. The same default would break the product for the majority in
order to protect the minority running it multi-tenant, and a guard that breaks the normal
case gets turned off, after which it protects nobody.

So the default is narrow and absolute, and the broad rule is opt-in:

- **Always refused: cloud metadata endpoints** — `169.254.169.254`, `169.254.170.2`,
  `fd00:ec2::254`, and the names that resolve to them, checked **by name and by resolved
  address** so a split-horizon resolver cannot answer differently for us than for whoever
  checked. No database has ever lived there, and what does hands out credentials for the
  whole cloud account, so refusing it costs no deployment anything.
- **Optionally refused: every private/loopback/link-local address** —
  `CONNECTION_ALLOW_PRIVATE_HOSTS`, default `true`. Set it `false` when running
  multi-tenant, where a tenant reaching `127.0.0.1` reaches *your* infrastructure.

Every address a name resolves to is checked, so one public record cannot launder the
private one beside it; a host that cannot be resolved is **accepted with a log line by
default and refused only in the strict mode** — a database name that does not resolve from
the API process is ordinary (VPN not up, internal-only DNS, resolvable only through the
tunnel), while an operator who asked for public hosts only is entitled to have
"unverifiable" count as "no"; a literal address costs no DNS lookup; and the whole check runs off the event loop, unlike the repo guard's synchronous
call inside a Pydantic validator. Applied on **create and PATCH** — the
guarded-on-create/free-on-PATCH shape has surfaced four times in two days.

DSN host extraction is deliberately best-effort: the common
`scheme://user:pass@host:port/db` shape is parsed, anything else is left to the driver.
The guard's job is to remove the easy path, not to claim a completeness it does not have.
### Security — `tofu` turned itself off when it could not write, and logged about it (2026-08-20)

`connect_with_policy` answered an unwritable `known_hosts` file by setting
`known_hosts=None` and connecting anyway — for that connection and every one after it. A
warning went to the log and the connection proceeded unverified, indefinitely. The
module's own closing branch reads *"an unrecognised policy must never silently disable
verification"*; two branches above it, that is exactly what happened.

Fail-closed is not the fix either: it would break every SSH connection on a read-only
filesystem to protect a promise the operator never made. The pin moves into process
memory instead.

- **First connect to a host is unverified** — which is what trust-on-first-use *is* —
  and its key is remembered.
- **Every later connect is checked against it.** A mismatch aborts the connection and
  raises `HostKeyChangedError` naming the host, where before it was accepted without
  comment.
- **A host presenting no readable key is not recorded**: remembering it would assert a
  check that cannot happen. The connection is logged as unverified and unpinnable.
- Where the file is writable but the disk does not survive a restart
  (AUD-0819-06 — Heroku), that was already the guarantee, so nothing is downgraded. The
  warning now says the pin is process-local and points at `SSH_KNOWN_HOSTS_PATH`.
- The writable path, `strict`, and the explicit `disabled` opt-out are unchanged.


### Security — the database password rode in the remote command line, on all three engines (2026-08-20)

`asyncssh.run(command)` sends an SSH *exec* request and sshd runs it through the login
shell as `sh -c "<command>"`, so everything in that string sits in a process's argv —
readable by **any** user on the remote host through `ps` or `/proc/<pid>/cmdline` for as
long as the query takes. Every exec template interpolated the password there:
`PGPASSWORD="…"`, `MYSQL_PWD="…"`, `CLICKHOUSE_PASSWORD="…"`. The finding recorded this
as a ClickHouse problem; it was all three.

**And the ClickHouse template never authenticated.** A command-prefix assignment sets the
variable for that command's environment only, so `"$VAR"` on the same line is expanded by
the *calling* shell from whatever value it already had — measured:

```
$ sh -c 'FOO="secret" printf "argv:[%s]\n" "$FOO"'
argv:[]
$ FOO=leaked sh -c 'FOO="secret" printf "argv:[%s]\n" "$FOO"'
argv:[leaked]
```

So `--password "$CLICKHOUSE_PASSWORD"` passed an empty string — or, if the login shell
exported that name, somebody else's value.

- The password now travels on the channel's **stdin**. The command opens with
  `IFS= read -r DBPASS` and the templates set the client's variable from `"$DBPASS"` as
  an environment assignment, so it is neither in the command string nor in the client's
  arguments.
- `--password` is gone from the ClickHouse templates; the client reads
  `CLICKHOUSE_PASSWORD` from its environment, which is what setting it was for.
- **A password containing a newline is refused** rather than silently truncated: `read -r`
  stops at the first one, and half a password authenticates as a server-side error that
  points nowhere near here.
- The **nine introspection call sites** that built commands by hand — template plus
  pre-commands, bypassing `_build_command` — now route through it. They would otherwise
  have emitted a `$DBPASS` with nothing to read it.
- A custom `ssh_command_template` that still interpolates `{db_password}` keeps working,
  with a warning naming the exposure. Breaking someone's connection to improve its
  hygiene is not an improvement they asked for.


### Fixed — a field guarded on create and free on PATCH, as a class rather than a fourth instance (2026-08-20)

Three of these landed in two days, each found while fixing something else:
`ConnectionUpdate.db_type` and `.db_name` (a demo connection repointed at the
application's own database), and `UpdateRepoRequest.branch` (F-GIT-08 — `validate_git_ref`
on create, nothing on PATCH, and the branch reaches `repo.git.checkout()` as argv). An
AST sweep of every `Create`/`Update` model pair under `app/api/routes/` found three more,
all on `ConnectionUpdate`:

- **`mcp_env` was unbounded on PATCH.** Create caps it at 50 entries with 255-char keys
  and 4096-char values; `ConnectionService.update` encrypts and stores whatever dict
  arrives, into a Text column, and hands it to a spawned MCP subprocess.
- **`connection_string` was not stripped on PATCH.** `_sanitize_strings` covers `name`
  downstream but not the DSN, so a trailing newline survived into `encrypt()` and failed
  to connect later in a way that pointed nowhere.
- `name` was covered downstream, and is now covered in both places for the same reason
  the other two are.

The fix is structural, not another copy: `_ConnectionFieldRules` is a base both models
inherit, so a rule added to it cannot be added to one and forgotten on the other.
`tests/unit/test_create_update_validator_parity.py` is the ratchet for every pair not yet
shaped that way — it compares by AST, and an accepted asymmetry needs a written reason
rather than an entry.


### Security — a git revision starting with a dash is an option, and git obeyed it (2026-08-20)

`GitInspector.diff()` and `.show()` passed caller-supplied revisions as **leading argv**
to the git binary with no validation and no `--`, so `--output=<path>` was never a
revision: it is git's diff-output option. Measured against a scratch repository, not
inferred:

```
before: 'IMPORTANT ORIGINAL CONTENT\n'
after : 'diff --git a/f.txt b/f.txt\nindex f719efd..6e5aa7c 100644\n…'
show also writes: 216 bytes
```

Any file the process can write, truncated and replaced — on a dyno that includes the
application's own source, which makes it remote code execution at the next boot. It was
reachable from chat: `git_agent.py:373/375/382/408` take `args["sha"]`, `args["a_sha"]`,
`args["b_sha"]` and `args["commit_sha"]` straight out of the model's tool call, and the
model is driven by a user's message and by repository content.

- `GitInspector._safe_rev` — no leading dash (the vector), plus a character allow-list
  covering git's real revision syntax (`HEAD~1`, `HEAD^`, `feat/some-thing`, `v1.0.0`,
  `a..b`, `@{upstream}`, a hex sha). Not a hex-sha regex: a guard that refuses the refs
  people use gets removed, and then neither rule is left.
- Applied at **all five** rev entry points — `show`, both revisions of `diff`, `blame`,
  `log(rev=…)`, `review_signals` — because a guard on the two the proof-of-concept
  happened to use would move the hole rather than close it.
- New `UnsafeRevError`, distinct from `InvalidRefError`: *refused before git ran* and
  *git ran and disagreed* deserve different answers, and only the first is worth
  refusing outright.
- **`UpdateRepoRequest.branch` had no validator** while `AddRepoRequest.branch` called
  `validate_git_ref`, and the branch reaches `repo.git.checkout()` and
  `Repo.clone_from(branch=…)` as argv. Same class, same create-guarded/PATCH-free shape
  as the connection routes. Both models validate now.

The original proof-of-concept now raises and the file is intact.


### Fixed — the demo path delivers the sample data it promised (2026-08-20)

`POST /api/demo/setup` was 65 lines carrying four board findings, and the largest was a
promise. SCN-003's expected result says the demo path "sets up sample data" and the
button offers to load it; the route seeded nothing and pointed at `:memory:`, which is
empty on every fresh connection regardless. **A first-run user clicking "Try demo
instead" saw an empty database.**

- **It seeds now.** A per-user SQLite file under `DEMO_DB_DIR` (new setting, default
  `./data/demo`) with `customers` (5 rows) and `orders` (8), joined by a real foreign
  key — small enough to check the agent's answer by eye, which is what a demo of a query
  product is for. Re-seeded whenever the file is missing: the dyno filesystem does not
  survive a restart and the project row does, so "seeded once" would have meant an empty
  database on the second visit.
- **Read-only** (`is_read_only=True`), like every other connection by default —
  `vision.md` §7 #1. The demo is the last place to make an exception to the product's own
  invariant.
- **Quota-metered.** `enforce_project_quota` and `enforce_connection_quota` run before
  either row exists, and a breach answers 402 with the same payload every other route
  sends. Rate-limited to 3/minute with no gate, the route minted three projects and three
  connections a minute against a plan the user was never charged for.
- **Reused, not multiplied.** A second call returns the first demo project and
  connection.
- SCN-003 was `implemented` with a PASS from the 2026-07-19 audit, which verified the
  button and the toasts. A scenario can pass on its affordances while its promise goes
  undelivered; the scenario now states the row counts, the read-only flag and the reuse,
  so the next audit has an expected result it can measure.
- The success toast is "Demo project ready" rather than "created" — "created" stopped
  being true on the second click.

### Added — a SQLite connector, because the demo's connection could never be opened (2026-08-20)

Found while fixing the demo, and larger than the four findings that led there:

```
>>> get_adapter("database", "sqlite")
ValueError: Unsupported adapter: sqlite. Available: ['postgres', 'postgresql',
'mysql', 'mongodb', 'mongo', 'clickhouse', 'mcp']
```

The demo route has created `db_type="sqlite"` connections since the demo path existed and
`ADAPTER_REGISTRY` never had an entry for it, so the first question a new user asked the
demo failed on dispatch. Seeding sample data behind that connection closes nothing on its
own — a database nobody can connect to is the same empty screen with more work behind it.

- `app/connectors/sqlite.py`: file-backed, no pool (SQLite has no server to pool against
  and a long-lived handle in an async web process is a lock waiting to happen).
- **Read-only enforced by the driver**, not by a regex: `mode=ro` in the URI makes SQLite
  itself refuse writes, matching how the other four connectors push the guarantee into
  the engine (`vision.md` §7 #1). `SafetyGuard`'s allow-list still runs above it.
- Introspection via `PRAGMA` — columns with types, nullability and primary keys, foreign
  keys, indexes with uniqueness, views marked as views and not row-counted, and SQLite's
  internal `sqlite_*` tables kept out of the LLM's schema context.
- **`:memory:` is refused at connect**, with the reason: each connection opens its own
  empty database, so it reads as configured and behaves as empty. That was the demo's
  configured target. A **missing file is refused rather than created** — `sqlite3` creates
  it silently, so a typo'd path would otherwise look exactly like a working connection
  over a database with no tables.
- `app/services/demo_data.py` owns the sample data, and
  `ConnectionService.to_config` repairs a demo file that has gone missing. Heroku's
  filesystem is ephemeral and per-dyno: a restart takes the file while the `Connection`
  row survives. Scoped by directory containment — a user's own SQLite database is never
  written to — and best-effort, so a failed repair never blocks an unrelated connection.

### Security — a SQLite connection is a filename, so it is confined to the demo directory (2026-08-20)

Registering the connector above turns "which database" into "which file may this process
read", and two free-string fields made that reachable: `ConnectionUpdate.db_type` and
`ConnectionUpdate.db_name` are plain `str` while `ConnectionCreate.db_type` is a `Literal`
that excludes `sqlite`. A user who clicked the demo could therefore `PATCH` their own
connection to `./data/agent.db` — the application's own database, holding every tenant's
rows and encrypted credentials — and ask a question about it. Closed in the same change,
at both layers:

- **The connector** resolves the path and requires it inside `DEMO_DB_DIR`, so `..` and
  symlinks are covered rather than pattern-matched.
- **The route** refuses `db_type: "sqlite"` on any PATCH, and refuses changing `db_name`
  on a connection that already is one.
- Fixed alongside: a PATCH to a SQLite connection was answered
  `"Provide either a connection string or db_host + db_name"` — a file has no host and
  never will, so that refused even a rename with advice the user could not act on.


### Fixed — Query timeouts stop being treated as broken SQL (2026-08-08)

Found by reading production trace `2026-08-06 11:39:24` (84 spans, `status=failed`).
Every `execute_query` timed out at exactly 30 000 ms while `explain_check` completed in
72–466 ms — the database planned instantly and executed never — and the system spent
**120 280 ms across ten `query_repair` calls** rewriting a query that was never wrong,
277 831 ms inside the SQL tool, until the route's 360 s ceiling killed the request.

- **A timeout now reaches the classifier as a type, not as prose.** `asyncio.wait_for`
  raises a builtin `TimeoutError` carrying *no message*, so each connector hand-wrote
  `"Query timed out after Ns"`; `ErrorClassifier`'s TIMEOUT patterns only ever matched
  vendor wording, so that self-written sentence fell through to `UNKNOWN`/retryable.
  `QueryErrorType` moved to the leaf module `app/core/error_types.py` (importable by
  both layers without a cycle), `QueryResult` gained `error_type`, and all four
  connectors set it. **No regex was added for the app's own string** — the point is to
  stop reading it.
- **One narrowing repair, then transient.** `_MAX_TIMEOUT_REPAIRS = 1`, counted from the
  attempt log so post-validation, EXPLAIN and execution share one allowance. The repair
  hint spends it on volume, not logic. `TIMEOUT` stays out of `_TRANSIENT_RETRY_ERRORS`:
  re-running the same query after a sub-second backoff cannot beat a 30 s timeout.
- **The SQL tool loop can stop.** Consecutive-timeout breaker
  (`SQL_TIMEOUT_BREAKER_THRESHOLD`, default 2, reset by any successful query) and a
  wall-clock deadline (`SQL_AGENT_DEADLINE_ENABLED`). Both are call-frame locals: one
  `SQLAgent` serves every request in the process, so instance state would leak across
  tenants. Non-positive threshold raises at boot.
- **Fixed an existing cross-request leak** uncovered by that constraint:
  `SQLAgent._wall_clock_remaining` was written by `run()` and read back off `self`, so
  concurrent requests overwrote each other's query timeout. It is now a parameter.
- **`finalize_trace` stopped erasing what the run measured.** Its UPDATE listed every
  column unconditionally, so its own parameter defaults clobbered the buffer flush's
  real values — `total_duration_ms` to NULL, steps to 0/0, route/complexity to
  `"unknown"`. The UPDATE is now additive, and it finally accepts `failure_kind`, which
  it had no parameter for at all.

`docs/ux/scenarios.md` gains **SCN-120**. Suite: 6043 passed / 5 skipped / 1 xfailed,
coverage **79%** (gate 72%). Deployed as Heroku release **v202** from commit `278b043`.
Behaviour in production is **not** yet observed — see the run's carry-over ledger, K14.


### Fixed — Audit remediation (2026-07-24)

Remediation of the 2026-07-24 full repository audit (`docs/qa-audit/full-audit-2026-07-24/` — 144 findings; per-finding status and commit mapping in `11-findings-registry.md`). Branch `fix/audit-remediation-2026-07-24`, 8 commits. Post-remediation run: backend 5580 passed / 5 skipped / 1 xfailed / 0 failed, coverage **78.03%** (gate 72%); frontend 546 passed (79 files); ruff check/format + mypy clean.

**Security**

- **FA-004 — git-SSRF guard** — `validate_repo_url` DNS-resolves the repo host and rejects loopback/private/link-local/reserved targets (incl. cloud metadata `169.254.169.254`) on both add-repo and `check-access`; opt-out `REPO_ALLOW_PRIVATE_HOSTS` for trusted internal git servers (commit `97616b7`).
- **FA-033 — fail-closed `ENVIRONMENT`** — now defaults to `production`, so unset/empty/unknown values keep the strict secret guards (non-default `JWT_SECRET` ≥32 chars, `DEBUG=false`, no CORS `*`) instead of silently passing as development (commit `97616b7`).
- **Missing rate limits (FA-017/054/055/056)** — `/api/billing/checkout` + `/api/billing/portal` (10/min), `/api/chat/ws-ticket` (30/min), `confirm-fix` and `PATCH /api/schedules/{id}` (10/min) (commit `97616b7`).
- **Dependency CVEs (FA-034/FA-005)** — `gitpython>=3.1.51`, `mcp==1.28.1`, `pyasn1>=0.6.4` (commits `97616b7`, `fee7b49`); `next` 15.5.12→15.5.21 closes the request-smuggling GHSA-ggv3-7p47-pfv8 (commit `f3aff7d`). Residual (deferred): `chromadb` and `ecdsa` have no upstream fix (ecdsa not exploitable under the HS256 whitelist); `postcss`/`sharp` remain transitive inside next 15.x — clearing them needs a next major.

**Fixed**

- **FA-001 (Critical) — MongoDB connector** — `if not self._db` → `is None` ×5: motor forbids truthiness, so every operation against a real MongoDB raised `NotImplementedError` (commit `0567e21`).
- **Connector correctness** — ClickHouse client recovery after a client-side timeout (session-lock wedge, FA-011); CH `EXPLAIN indexes = 1` ends false "full MergeTree scan" warnings (FA-026); SafetyGuard `validate_mongo` parity with the connector guard — `$out`/`$merge`/server-side JS blocked (FA-081); note-decay `func.greatest` now works on SQLite (FA-025) (commit `0567e21`).
- **Learnings & feedback** — idempotent downvote (AQ-1/FA-002, closes F-LEARN-08); per-user vote dedup via a new `LearningVote` table + migration `f8a9b0c1d2e3` (AQ-7/FA-031, closes F-LEARN-03); prompt-injection guards — untrusted framing on tool results + validation on `record_learning` (AQ-2/FA-003); DataGate `datetime` and string-number coercion for hard checks (AQ-4/5, FA-028/029); AnswerValidator verdict parsing (AQ-9/FA-084); reconcile float tolerance (AQ-10/FA-085 — un-xfails DATA-15) (commit `2c1a835`).
- **Resilience** — reaped runs reconcile on a late `pipeline_end` instead of staying phantom-`failed` (FA-007); intra-step heartbeats on long pipeline stages (FA-008); post-index heartbeat closes the duplicate-dispatch window (FA-009/RES-3); `update_connection` business validation 422→400 (FA-061) (commit `453df6f`).
- **Frontend** — session-expired flash survives the `/login` redirect (FA-010); one-shot 401 guard re-arms on re-authentication (FA-020); single shared session-expired message (FA-021); inline list errors + Retry for connections/schedules/learnings and all LogsScreen tabs (FA-024, FA-069); SCN-041 auto-growing textarea, SCN-054 per-step elapsed, SCN-077 Cancel in the create-rule modal (FA-064/065/066); lazy `remark-gfm` import (FA-042); dead `msw` devDependency removed (FA-103) (commit `f3aff7d`).
- **Daily knowledge sync on ARQ** — `task_queue.enqueue` no longer forwards `_job_timeout` to `arq.enqueue_job` (unknown kwargs reach the coroutine → every ARQ-dispatched daily sync crashed with `TypeError: ... unexpected keyword argument '_job_timeout'`; found in production worker logs post-deploy). The 2 h timeout now lives on the `arq.worker.func(timeout=...)` registration in `WorkerSettings` (hotfix, post-remediation).

**Performance**

- **Hot-path indexes** — migration `eff7aad70326`: `chat_messages(session_id, created_at)`, `agent_learnings(connection_id, is_active, confidence)`, `notifications(user_id, is_read, created_at)`, `request_traces(session_id)` and `(message_id)` (FA-046/047/048/107/109, commit `3db2c72`).
- **Pagination bounds + logs 404** — `limit`/`offset` caps on notes, dashboards, data-graph metrics/relationships, and repo docs (FA-062, partial); `logs.py update_error` returns 404 for unknown error ids and 400 for invalid status (FA-060) (commit `3db2c72`).

Deferred per the registry (marked «deferred» in `11-findings-registry.md`): the AQ-3/AQ-6/AQ-8 DataGate enforcement cluster (→ R12), gsap+lenis→motion consolidation (FA-012), API.md regeneration (FA-014–016), multi-dyno/Redis rate-limit parity (FA-036), and the remaining UX Low items.

### Added — UX audit remediation (2026-07-19)

Remediation of the findings from the UX scenario audit (`docs/ux/`, super-ux scenario base installed in `5011885`). Closes the last open High finding (F-PROJ-01) outside the R3 release. Verified by the 2026-07-24 full audit: 112/112 UX scenarios verified against code (109 PASS / 3 PARTIAL — SCN-041, SCN-054, SCN-077).

- **Email verification (F-PROJ-01)** — registration now issues a verification email; unverified accounts can no longer be auto-accepted into projects via email-based invite matching, closing the invite/access-harvesting vector. Backend token flow (single-use, SHA-256 hash at rest) + verification UI; the login `next` param is honored post-verify (commit `1701b46`). Covered by `backend/tests/integration/test_auth_email_verification.py`.
- **Forgot / reset password (SCN-012/013, F-AUTH-13)** — full self-service password-reset flow: `POST /api/auth/forgot-password` + `POST /api/auth/reset-password` (single-use token, 1 h expiry, `token_version` bump revokes all sessions) plus the frontend reset pages (commit `5ead515`). Forgotten password is no longer a permanent lockout.
- **Decline invite (SCN-015)** — invitees can decline a pending invite (`POST /api/invites/decline/{id}`) instead of only ignoring it (commit `b100e44`).
- **Dashboard delete + batch results view** — dashboards can be deleted from the UI, and batch executions got a proper results view instead of a dead end (commit `27104ef`).
- **Honesty sweep** — silent failures and dishonest success states surfaced across the app (empty states, error toasts, partial-result caveats) per the UX-audit honesty findings (commit `68f47e4`).
- **Logout confirmation toast (SCN-008)** — logout now confirms with a toast, closing out the UX audit (commit `e695caa`).

### Security — R3 cross-tenant isolation & IDOR (2026-06-25, commit `fbf8112`)

Release R3 of the QA/security audit roadmap (`docs/qa-audit/issues.md`). All "resource loaded/mutated by bare id (or shared cache key) without tenant scoping" findings closed in one ownership-scoping sweep. **0 open High findings remain.**

- **F-SSH-08** — SSH tunnel cache key now includes a credential discriminator (key fingerprint hash); cross-tenant tunnel sharing is no longer possible.
- **F-SSH-06** — `SshKeyService` no longer treats `user_id IS NULL` keys as shared across tenants.
- **F-RULE-01** — global (`project_id=null`) rule creation requires admin; non-admin rules are gated by project membership. Cross-tenant prompt injection via global rules closed.
- **F-RULE-05** — agent `manage_rules` update/delete scopes the rule lookup by project; IDOR on arbitrary `rule_id` closed.
- **F-DG-07 / F-DG-09** — `/investigate` validates that the referenced chat message, connection, and session belong to the URL project before reading/executing; cross-tenant leak + exec closed.
- **F-GRAPH-01** — `DELETE /api/data-graph/{project_id}/metrics/{metric_id}` scopes the metric load to the project; cross-tenant destructive IDOR closed.
- **F-LEARN-07** — global-pattern learnings are tenant-isolated (fail closed); `cross_connection_learnings_enabled` can no longer leak patterns across tenants.

## [1.16.0] - 2026-08-02 - Analytics sources (m0): Google Analytics 4 as a first-class source

**Release summary.** Adds a second, non-SQL ingestion path: external analytics report APIs become first-class connections, collected on a schedule into typed fact tables behind an import journal, and answered in chat by a dedicated sub-agent with the honesty gates wired explicitly. Module m0 of three (spine + GA4); App Store Connect (m1) and Google Play (m2) follow. Branch `feat/analytics-m0-ga4`; single new migration `a7b8c9d0e1f2` (head `eff7aad70326` → `a7b8c9d0e1f2`). Collection ships **off** (`ANALYTICS_COLLECT_ENABLED=false`), so a project that does not add a GA4 connection sees no behavioural change. Operator runbook: [`docs/ANALYTICS_SOURCES.md`](docs/ANALYTICS_SOURCES.md). Spec: `docs/superpowers/specs/2026-08-01-m0-ga4-spine-design.md`.

### Added

- **GA4 as a first-class data source.** `Connection.source_type` accepts `ga4` (plus `appstore` / `googleplay`, reserved — see *Changed*). `GA4Adapter` (`backend/app/analytics/ga4/`) speaks the Data API v1beta through an injectable client, so no test touches the network. It pages on `offset` — a single un-paginated `runReport` silently truncates at 10 000 rows — and when a cap is still hit after paging the report is marked `truncated`, so a lower bound never reads as a total. `keep_empty_rows` is requested on every report, so a day with no traffic arrives as a **zero, not a gap** a chart would interpolate over. `PropertyQuota` is read from every response and a spent bucket raises a typed `QuotaExhaustedError` rather than being inferred from a 429 alone. Five reports land in five natural-keyed fact tables — `ga4_overview_daily`, `ga4_geo_daily`, `ga4_platform_daily`, `ga4_trend_daily`, `ga4_event_daily` — with `ON CONFLICT DO UPDATE`, counts as `BigInteger` and revenue as `Numeric(18,4)`. `db_type` / `db_port` / `db_name` become nullable (batch-mode migration, so the dev SQLite path works): a GA4 connection has no engine, and persisting `127.0.0.1:5432` would make every downstream "is this a database?" guard answer yes.
- **Vendor-credential store** (`vendor_credentials`; `GET`/`POST /api/vendor-credentials`, `DELETE /api/vendor-credentials/{id}`). Owner-scoped and reusable across connections, deliberately shaped like `ssh_key_service`: Fernet-encrypted at rest, owner-strict lookups that **never** union NULL-owner rows (F-SSH-06 verbatim), and **no response ever contains the secret** or its ciphertext — a `fingerprint` (sha256 prefix) answers "is this the same key?" instead. A malformed GA4 service-account paste is refused with a 422 naming the missing field, before anything is persisted. `connections.vendor_credential_id` is `ON DELETE RESTRICT`, so deleting an in-use credential fails loudly with **409** rather than orphaning a connection; the refusal comes from the database, not a pre-check a concurrent create could slip past.
- **Scheduled collection with an import journal.** `run_analytics_collect` (ARQ, per-function timeout `analytics_collect_job_timeout_seconds`) plus `_analytics_collect_cron_loop` in `app/main.py` — an hourly wall-clock wave mirroring the daily-knowledge-sync loop, with an hour-scoped Redis lock so exactly one dyno dispatches and a day-scoped `task_id` so a connection cannot be collected twice in one day. The in-process `coro_factory` fallback keeps the no-Redis path working. The journal (`analytics_imports`, UNIQUE `(connection_id, report, period)`) computes pending as **`expected − done`**, never `max(period)`: a day that failed *below* the high-water mark refills instead of being skipped forever, an `empty` period counts as complete rather than being retried, and the most recent 2 periods are always refetched because vendors revise. The exit contract is three-valued and never collapses: errors with rows written is `partial`, errors with none is `failed`, and no errors with zero rows is `ok` (nothing was due). `POST /api/connections/{id}/collect` (202) and `GET /api/connections/{id}/collection-status` expose it; `collect` ignores `collection_enabled` on purpose, since that flag pauses only the *schedule* and pulling on demand is how a credential fix gets verified.
- **`AnalyticsAgent` with the honesty gates wired** (`backend/app/agents/analytics_agent.py`; orchestrator tool `query_analytics_source`, gated by `ContextLoader.has_analytics_sources`). It reads the **local fact tables**, never the vendor, through three parameterised tools (`list_reports`, `query_report`, `coverage`) — **no free-form SQL, and no user string reaches a query**: the group-by name is resolved against a fixed column set, and a comma-separated list is refused as exactly the shape an injection attempt takes. Gates run in spec order: DataGate hard checks (impossible values withhold the rows and discard the model's prose rather than caveating it) → truncation/partial caveat → freshness → `AnswerQualityGate`. Because answers are composed from local rows, *"we have no data for July"* and *"July collected as zero"* are different sentences, and `coverage()` exists so the agent can tell them apart. Budget exhaustion returns `no_result` rather than presenting half a gather as a conclusion, and an answer produced without a single tool call behind it is re-prompted once and then **refused outright**.
- **Analytics results chart like any other answer.** Tabular sub-agent results route through the existing `VizAgent` path. An empty result produces **no** chart (an empty chart reads as "the answer is zero"), and a result carrying pending periods is flagged partial so the chart inherits the same caveat as the text.
- **`vision.md` §8 carve-out + [`docs/adr/0001-external-report-cache.md`](docs/adr/0001-external-report-cache.md).** The "not a data warehouse or ETL pipeline" bullet is **amended, not quietly reinterpreted**: external report APIs are quota-limited, lag by days, and expose no query language, so their reports are cached per connection with provenance and a TTL. The production-database rule is unchanged and absolute — the carve-out applies only to vendor-credentialed report APIs, never to data in a user's own database. ADR-0001 records the context, the retention rules, and the two rejected alternatives (live proxy, MCP-only).
- **UI** — a `Vendor Credentials` panel under sidebar *Setup*; a GA4 branch in the connection form (credential picker with an inline "new credential" affordance, property id, backfill days, collection hour, auto-collect toggle); and a collection row on analytics connections showing the outcome badge, last run, next scheduled hour, per-report coverage, pending periods and **Collect now**. The row keeps the caveat/error split visible: a caveat is amber and prefixed, an error is red with `role="alert"`, never swapped.
- **Config** — six settings, all validated at boot so a misconfiguration fails loudly instead of silently idling the collector: `analytics_collect_enabled` (**false**), `analytics_backfill_days` (30), `analytics_refetch_tail_periods` (2), `analytics_collect_job_timeout_seconds` (1800), `analytics_http_attempts` (3), `analytics_journal_retention_days` (400). Per connection: `collection_enabled` (**true**) and `collection_hour` (3, local to `daily_knowledge_sync_timezone`). New dependency: `google-analytics-data`.

### Security

Four fixes found by review on this branch. The last two matter beyond analytics — one predates it entirely.

- **Cross-tenant vendor-credential attach (blocker).** A two-step `PATCH` let any tenant attach and then use another tenant's vendor credential. The ownership check was nested inside the analytics branch **and** keyed on `vendor_credential_id` being present in that payload, so two requests walked straight past it: attach the victim's credential while the row is still a database (non-analytics branch — no check at all), then flip `source_type` to `ga4` without naming the credential (analytics branch, key absent, check skipped). `POST /collect` then returned 202, and the collect path — which resolves the secret with `user_id=None`, trusting exactly the ownership this route was supposed to have settled — decrypted the victim's service-account key and collected their GA4 property into the attacker's project. The check is now a **single assertion on the merged row**: after any PATCH, if the connection carries a `vendor_credential_id`, that credential belongs to the requester. Keying on the merged id also refuses vendor key material on a database connection (provider mismatch → 422). Both `require_role` guards on `/collect` and `/collection-status` are now pinned by tests — deleting them previously left 29 analytics tests green.
- **Account-deletion deadlock.** `DELETE /api/auth/account` returned 500 for any user holding a GA4 connection in a co-owned project: `vendor_credentials.user_id` is FK CASCADE while `connections.vendor_credential_id` is FK RESTRICT, and `delete_account` only deletes projects the user *owns* — so an invite-granted co-owner could leave behind a connection still referencing the departing user's credential. The user CASCADE then fired into the RESTRICT and the entire delete aborted: a data-subject deletion request that hard-failed, forever. Deletion now detaches every connection referencing the user's credentials **and sets `collection_enabled = False`** (an analytics source whose credential was just destroyed would otherwise be dispatched nightly to journal an auth failure) before destroying the credentials and the user. The detaching UPDATE is keyed on a subquery rather than a previously-read id list, so a connection created between the two statements is still detached.
- **Secrets reaching Sentry through frame locals** (pre-existing exposure, wider than analytics). `sentry_sdk.init` left `include_local_variables` at its default `True`, which attaches `repr()`-ed frame locals under `exception.values[].stacktrace.frames[].vars` — the one payload the `before_send` scrubber never walks. `ConnectionConfig` was a plain dataclass, so **any** exception raised in a frame holding one (a connector's `connect`, `to_config`, the analytics collect loop) shipped `db_password`, `ssh_key_content` and — on the analytics path — the plaintext service-account JSON in `extra` to a third party. Both halves are fixed: `include_local_variables=False`, plus a hand-written `ConnectionConfig.__repr__` (and `__str__`) that renders every secret as a presence marker and `extra` as redacted keys, while keeping host/port/database/user/mode/connection-id readable for debugging. The repr is the transport-independent half — it also covers log lines and error messages. `GA4Credentials` redacts for the same reason.
- **Reserved source types were creatable.** `appstore` / `googleplay` connections could be created and scheduled but have no fact tables, so the cron would have journalled a failure for them every day until m1/m2 land. Creation and PATCH now refuse them with a **422** derived from the registered fact-table map, so the gate lifts itself when those modules ship rather than needing a second hand-maintained list.

### Changed

- **`is_queryable_database()` is now the predicate for "is there a database to query".** An analytics connection carries the vendor id where a database carries its engine, so the old `connection_config is not None` test advertised `query_database` for a GA4 source and `get_connector("ga4")` raised mid-chat. Schedules, batch execution and the schema/code routes (`index-db`, `refresh-schema`, `sync`) now refuse an analytics connection with the same honest message instead of crashing — the scheduler loop records the run `failed` with that reason rather than dying on "Unsupported adapter".
- **`QUERY_MCP_SOURCE_TOOL` no longer claims Google Analytics.** Its description used GA as its example; it now points at `query_analytics_source` for the three vendors with first-class connectors, and keeps MCP for sources with no native support.
- **Journal pruning joins the 24 h maintenance cron**, alongside learning/insight decay. Best-effort: failing to prune never fails the maintenance pass, because the journal is what distinguishes "collected as zero" from "never collected".

### Retention

Fact rows are **kept** for the life of the connection — expiring them would silently turn answered history into "not collected". Raw vendor payloads are **never** written to disk or to a blob column: `fetch()` returns parsed rows and the response body goes out of scope. The journal is pruned at 400 days. `analytics_imports` and all five `ga4_*` tables cascade on `connections.id`, so deleting a connection removes every cached row for it, and deleting a project cascades through its connections.

### Deploy notes

- **No operator action required for existing installs.** The migration only adds tables/columns and drops three `NOT NULL` constraints; existing rows are untouched. Collection stays dormant until `ANALYTICS_COLLECT_ENABLED=true`.
- **To enable collection:** set `ANALYTICS_COLLECT_ENABLED=true` and **restart the API process**. The hourly wave lives in the web process (`app/main.py` lifespan) and reads the flag once at start-up, so a config change without a restart leaves the loop dormant. The worker does not gate on the flag — it only executes the jobs the wave (or a manual "Collect now") enqueues. The wave dispatches each connection at its own `collection_hour`, in `DAILY_KNOWLEDGE_SYNC_TIMEZONE`.
- **GA4 access is a human step.** A service account, the Google Analytics Data API enabled in the same GCP project, a JSON key, and — the step most often missed — **Viewer on each GA4 property** in Admin → Property Access Management. The Property ID is the number in Admin → Property details, **not** the `G-XXXXXXX` Measurement ID. Full walkthrough in [`docs/ANALYTICS_SOURCES.md`](docs/ANALYTICS_SOURCES.md).
- **App Store Connect and Google Play are not usable yet** — their credentials can be stored, but connection creation returns 422 until m1/m2 register their fact tables.

### Verification

Backend suite collects **6,028** tests; frontend Vitest **606 passed across 86 files**. Backend combined-coverage gate unchanged at 72%. UX scenarios **SCN-113…116** added to `docs/ux/scenarios.md` (add a GA4 connection · add/delete a vendor credential · collection status incl. partial and pending periods · credential delete blocked while in use), enforced by `backend/tests/unit/docs/test_ux_scenarios.py`.

## [1.15.1] - 2026-07-09 - Embedding-loader log hygiene + infra guidance

Post-release hardening from a production log review of the 1.15.0 deploy (v194).

### Fixed

- **Embedding-loader startup noise (observability).** When the configured `chroma_embedding_model` (default `BAAI/bge-base-en-v1.5`) cannot be loaded because the optional `sentence-transformers` package is absent, `app/knowledge/vector_store._get_embedding_function` now logs a **single concise WARNING** and degrades to ChromaDB's built-in default ONNX model (`all-MiniLM-L6-v2`, 384-dim). Previously this known, handled condition dumped a full exception **traceback twice at every boot**, which read like a crash in the logs. A new `_sentence_transformers_available()` helper (cheap `importlib.util.find_spec`, never raises) pre-empts the failing instantiation; genuine unexpected load failures still retain their diagnostic traceback. No behavioural change to retrieval — index and query both use the same effective model, so dense retrieval stays self-consistent.

### Deploy notes

- **bge embeddings + reranker require ≥1GB-RAM dynos (infra decision).** Production currently runs on Heroku **Standard-1X** (512 MB) web+worker dynos. `BAAI/bge-base-en-v1.5` (768-dim) and the cross-encoder reranker both need `sentence-transformers` + `torch`, which will not fit in 512 MB (OOM at model load). Until the dynos are upgraded to ≥1 GB (Standard-2X / Performance-M) **and** `sentence-transformers` is added to `Dockerfile.backend` / `Dockerfile.worker`, the system runs on the ONNX `all-MiniLM-L6-v2` default (fully functional, lower retrieval ceiling) and the reranker is a no-op. **To enable bge + reranker:** (1) scale web+worker to ≥1 GB, (2) add `sentence-transformers` to the images, (3) run a full reindex (`queue_embedding_reindex`) so the 768-dim vectors replace the 384-dim ones — the embedding fingerprint marker must then be advanced (or the reconcile re-run) so index and query dimensions match.

## [1.15.0] - 2026-07-09 - Intelligence remediation (W0–W6), self-completing embedding reconcile, sync & orchestrator hardening

**Release summary.** This release cuts the full intelligence-remediation program (Waves 0–6) plus the June sync/orchestrator audit remediation and the self-completing embedding reconcile. All code was merged and auto-deployed to production incrementally between 2026-06-25 and 2026-07-06; this entry formalises the version boundary (1.14.0 → 1.15.0). Highlights: data-quality honesty (truncation/partial-data caveats, DataGate on both paths), hybrid retrieval + ContextPack with provenance and reranking, orchestrator live step-budget termination + single-loop/pipeline path unification, DB schema-capture depth across all four connectors, code↔DB trust signals with exact git-freshness states, code-graph correctness, and a zero-touch embedding reindex on deploy. Default-on flag flips (benchmark-gated): `code_graph_enabled`, `lineage_enabled`, `reranker_enabled`, `context_planner_enabled`. See the per-wave sections below and the **Deploy notes** block for operator prerequisites.

### Fixed — W5 intelligence-remediation: code↔DB trust signals (2026-07-06, branch `worktree-intelligence-remediation`)

Wave 5 wave-closer (T11). All 10 prior W5 tasks committed; ruff/mypy clean; unit+integration suite green at 78% coverage (≥72% gate); retrieval-eval gate green (18/18); single alembic head `c9b8a7f6e5d4`.

- **SYNC-L3 (git freshness states AHEAD/BEHIND/DIVERGED)** — `classify_freshness()` in `git_tracker.py` uses `iter_commits` to compute exact ahead/behind counts and returns `GitFreshness(FRESH|AHEAD|BEHIND|DIVERGED)`. `KnowledgeFreshnessService.evaluate()` maps each state to a distinct warning with the commit count; DIVERGED is severity `critical`. `git_freshness_fetch_origin` flag (default `false`) gates a remote fetch for cross-machine accuracy. Env key: `GIT_FRESHNESS_FETCH_ORIGIN`.
- **SYNC-L2 (table-ref attribution)** — `EntityExtractor` tracks which SQL statement each column reference appears in; phantom cross-table attributions eliminated. Noise-only SQL tokens (literals, parameters, operators) are stripped before attribution. Confidence on attributed refs defaults to L2 rather than the weaker L1.
- **SYNC-L5 (deterministic drift set-diff)** — `CodeDbSyncPipeline._compute_column_drift()` produces a stable sorted `{code_only, db_only, matched}` diff (case-normalised). When both sides are non-empty and drift exists, `sync_status` is set to `"mismatch"` deterministically, overriding any LLM opinion. Diff persisted to `CodeDbSync.column_mismatch_json` (migration `c9b8a7f6e5d4`).
- **SYNC-L6 (schema-qualified ORM matching)** — sync loaders and `get_table_sync` now match on `(schema, table)` pair when the ORM model carries a qualified table name (e.g. `public.orders`); unqualified model names still work against the default schema.
- **SYNC-L7 (bare-suffix keying)** — all sync loaders and `get_table_sync` normalise keys to bare table name (no schema prefix) before cache lookup; eliminates duplicate and missed cache hits when some code paths pass qualified names.
- **SYNC-L8 (code-graph warning gate)** — the "code graph is empty" freshness warning is gated on `lineage_enabled OR clustering_enabled` (the actual graph consumers) rather than `code_graph_enabled` (the indexing flag); operators who index the graph but don't enable lineage/clustering no longer receive spurious empty-graph warnings.
- **SYNC-L9 (op-kind word-boundary)** — HTTP operation-kind extraction in `graph_db_bridge.py` uses word-boundary regex (`\bget\b`, `\bpost\b`, etc.) to prevent false matches (e.g. `forget` → `get`). Low-confidence name-inference now emits a debug log rather than a noisy warning.
- **Low-batch L11–L14** — `_coerce_confidence` rounds float strings before clamping (`"4.5"→4`, `"4.7"→5`) instead of silently defaulting to 3; `CallerRef.depth_estimated=True` sentinel replaces fabricated depth integers; enum-table link matching uses token word-boundary (not raw substring) so `reorder_reason` no longer spuriously links to table `order`; DB-index TTL is read from `settings.db_index_ttl_hours` (default 24, env key `DB_INDEX_TTL_HOURS`).

**Note:** SYNC-L1 was delivered in W1; SYNC-L4 (table-name inflector) was delivered in W6; the W5 set covers L2/L3/L5/L6/L7/L8/L9 + low-batch L11–L14.

### Fixed — W3 intelligence-remediation: orchestrator termination + path unification (2026-07-06, branch `worktree-intelligence-remediation`)

Wave 3 wave-closer (T14). All 13 prior W3 tasks committed; ruff/mypy clean; unit+integration suite green at 78% coverage (≥72% gate); retrieval-eval gate green (18/18).

- **ORCH-T01 (live step budget)** — `max_orchestrator_iterations` is now a live termination signal: the wrap-up phase is entered as soon as the counter is reached, not only after a post-loop check; no extra LLM call is wasted on an already-budget-exceeded loop body.
- **ORCH-T02 (wrap-up gate)** — the synthesis/wrap-up phase is only entered when at least one data retrieval has been attempted; static-prompt-only turns no longer trigger a premature "composing answer" emission.
- **ORCH-T03 (no-tool re-prompt)** — on a data route, if the model emits a planning/thinking turn with no tool calls and no data yet, the orchestrator re-prompts once to keep the loop alive; bounded to one shot (`reprompted_no_data` flag) — no infinite loop.
- **ORCH-A03 (routing metrics)** — `route`, `complexity`, and `estimated_queries` from the unified router are now recorded into `MetricsCollector` on every turn; `complexity` is no longer `"unknown"` in metrics/Prometheus.
- **ORCH-PR01 (prompt de-dup)** — duplicate reconciliation guidance removed from the orchestrator system prompt; stale self-description updated; net ~200-token reduction per request.
- **ORCH-CP01 (cue precision)** — `ContextPlanner` cue matching upgraded to word-boundary regex; over-broad single-letter cues removed; false-positive cue matches on unrelated words eliminated.
- **ORCH-P01 (validation scope)** — `StageValidator` now scopes data-quality criteria to data stages only; text/knowledge stages require a non-empty summary instead; prevents false failures on non-SQL stages.
- **ORCH-P02/P03 (planner/replan fixes)** — trivial single-step plans are bounced back for replanning; `degraded` flag is propagated across replan so downstream stages know quality was compromised; the failed tool name is stored in learnings for root-cause analysis.
- **ORCH-RP01/RP02 (cohort_window params)** — `cohort_window` params are unified across the planner and executor; both use the same type/default; no more implicit coercion mismatch.
- **ORCH-R01 / ORCH-P04 (non-DB pipeline)** — complex non-DB questions (knowledge, git, MCP) are now routed through the full multi-stage pipeline when complexity warrants it (`use_complex_pipeline`), not silently dropped to the single-loop path. Source-aware quick-plan fallback avoids a DB-specific stage appearing in a knowledge-only plan.
- **ORCH-A01 (path unification — ResultValidation on both paths)** — `ResultValidation` (DataGate + result gate + reconcile) is now wired into the pipeline SQL stage as well as the single-query path; impossible values are caught on both code paths.
- **ORCH-A02 (path unification — AnswerQualityGate on pipeline)** — `AnswerQualityGate.evaluate` is now called on the pipeline final answer, matching the single-loop path; answer quality is enforced regardless of which execution path produced the result. Pipeline answers may now surface `response_type: "step_limit_reached"` when the pipeline exhausts its budget (see API.md).
- **ORCH-P04 / pipeline reconciliation** — SQL reconciliation note injected into pipeline synthesis prompt so the LLM is aware of all prior SQL results when composing the final pipeline answer (parity with the single-loop path).
- **Low-batch fixes (A05/V02/PR03/R03/R04)** — orchestrator low-batch edge cases resolved: empty-result SQL no longer silently swallows the answer; viz-stage failure degrades gracefully; prompt refs cleaned up; router/replan boundary conditions tightened.

### Changed — W6 intelligence-remediation: code-graph correctness + flag flips (2026-07-06, branch `worktree-intelligence-remediation`)

Wave 6 wave-closer (T11). All code-graph correctness fixes (T1–T10) landed; graph-quality benchmark PASS; `code_graph_enabled` and `lineage_enabled` flipped to default-on.

- **CODEIDX-C4 (cross-file CALLS re-resolve)** — incremental re-index correctly re-resolves cross-file CALLS edges after any file in the reverse-dependency set changes; callers are no longer orphaned after incremental updates.
- **CODEIDX-C7 (UID line-drop)** — symbol UIDs use `{lang}:{file}:{kind}:{name}` format (no trailing line number); UIDs are stable across reformats and incremental rebuilds.
- **CODEIDX-C6 (EXTENDS heritage)** — multi-base Python EXTENDS edges are emitted for all explicit base classes; `Worker(Base)` produces a `Worker → Base` edge even when Base is defined in another file.
- **CODEIDX-C5 (JS/TS symbols)** — TypeScript/JavaScript arrow-function components are extracted as `kind=function`; module-level `const` exports are extracted as `kind=variable`; both produce stable UIDs.
- **CODEIDX-C8 (ORM Mapped)** — SQLAlchemy `Mapped[T]` and `mapped_column` annotations are treated as typed columns rather than class-body CALLS; no phantom call edges from ORM model definitions.
- **CODEIDX-C17 (checkpoint gate)** — pipeline stage `graph_build` is skipped (checkpoint-resume) when the graph has already been written to DB; avoids redundant CPU-heavy re-parse on resume.
- **CODEIDX-C9 (shared ignore + prune-by-degree)** — `shared_ignore.py` provides a single `is_ignored_path()` function consumed by both the pipeline and the benchmark; zero-degree symbols (no edges, private-prefixed) are pruned to reduce graph noise.
- **CODEIDX-C15 (enum-via-annotation)** — Python `StrEnum`/`IntEnum` subclass bodies are extracted as `kind=enum`; members are not emitted as spurious `variable` symbols.
- **CODEIDX-C16 (table-name inflector / SYNC-L4)** — ORM `__tablename__` or `declared_attr` is resolved first; falls back to the pluralized snake-case class name only when absent; lineage `code→DB` mapping is no longer wrong for non-default table names.
- **Graph-quality benchmark** — `app/eval/graph_benchmark.py` (`run_graph_benchmark() → GraphBenchmarkResult`) runs the fixture repo through the full AST→graph pipeline and asserts ≥7 symbols, ≥1 CALLS, ≥1 EXTENDS, ≥1 IMPORTS. Gate command: `python -m app.eval.graph_benchmark` (exit 0 = PASS). Benchmark PASS result: `symbols=7 CALLS=2 EXTENDS=1 IMPORTS=1`.
- **Flag flips (benchmark-gated)** — `code_graph_enabled` and `lineage_enabled` flipped to `True` (default-on) after the benchmark passed (spec §9, F-ARCH-6). **Deploy note:** `code_graph_enabled=true` enables CPU-heavy tree-sitter AST parsing during repo indexing; allocate ≥2 CPU cores and expect indexing time to increase on large repos (≥50k LOC).

### Added — Self-completing embedding reconcile (2026-07-06, branch `feat/embedding-self-reconcile`)

- **Automatic post-deploy reindex.** On startup, `app/ops/embedding_reconcile.reconcile_embeddings` (wired into the FastAPI `lifespan`) compares the current embedding fingerprint (`chroma_embedding_model` + `embedder_max_tokens`) against a new single-row `deploy_state` marker table and enqueues a one-shot full reindex of all projects when it changed. Idempotent (marker advanced only after a successful enqueue), multi-dyno-safe (Postgres `pg_try_advisory_xact_lock`), and graceful (never raises, never blocks boot; SQLite dev skips the lock). Migration `d5e6f7a8b9c0` seeds the OLD fingerprint on databases that already have projects so the feature's own deploy closes the existing stale-embedding backlog. **Removes the previous manual post-deploy reindex step.**

### Added — W2 intelligence-remediation: retrieval + ContextPack wave-closer flag flips (2026-07-06, branch `worktree-intelligence-remediation`)

Wave 2 wave-closer (T15). All retrieval + ContextPack fixes (T1–T14) landed; eval gate green; flags flipped to default-on.

- **C1/C2 (tokenizer/chunk-window)** — knowledge indexer tokenizer aligned to the actual embedding model; chunk window sized correctly so oversized chunks no longer exceed the model's context window silently.
- **C3 (raw-code embedding)** — raw source code is embedded with a dedicated code-embedding path rather than being passed through the prose tokenizer; code retrieval quality improved.
- **R1/R2/R3/R8 (ContextPack hybrid+budget+provenance)** — `ContextPack` assembles a single traceable knowledge context with hybrid retrieval (BM25 + dense RRF), a token-budget cap, and per-chunk provenance metadata surfaced to the orchestrator.
- **R4 (retrieval_degraded signal)** — a `retrieval_degraded` flag is set on `ContextPack` when any retrieval stage falls back; the orchestrator prompt carries the caveat so the LLM knows context may be incomplete.
- **R5 (relevance floor)** — results above `rag_relevance_threshold` (distance > 0.45) are filtered out before entering the ContextPack; tail-noise chunks no longer dilute context.
- **R9/D7 (FK-aware schema retrieval)** — `SchemaRetriever` expands FK neighbours up to one hop so tables joined by a foreign key are co-retrieved even when only one side matches the query.
- **R10 (safety-net floor)** — `sql_agent_safety_net_min_relevance` (default 3) filters low-signal safety-net tables so retrieved + FK-expanded entries are not crowded out.
- **R14 (reranker `.rank`)** — `CrossEncoderReranker` calls `.rank()` when available (sentence-transformers ≥ 3.x) and falls back to `.predict()` for older model versions; both paths produce a sorted `List[Candidate]`.
- **Low batch** — BM25 retrieval batch size tuned to avoid memory spikes on large corpora.
- **Flag flips (gated)** — `reranker_enabled` and `context_planner_enabled` flipped to `True` (default-on) after the retrieval-eval + reranker gate passed (18/18 tests, including `test_harness_oracle_passes_thresholds` at `hit_at_k==1.0` and `test_cross_encoder_uses_rank_when_available`). Wave-gate assertion test `test_w2_flag_flips.py` added.

> ⚠️ **Deploy notes (intelligence remediation — all three apply to this release)**
>
> **1. ChromaDB reindex — now AUTOMATIC (self-completing deploy)**
> The default embedding model changed from `all-MiniLM-L6-v2` (384-dim) to `BAAI/bge-base-en-v1.5` (768-dim, 512-token window) and code chunks now use a dedicated `sym:` prefix path. This reindex is now handled automatically at startup by `app/ops/embedding_reconcile` (see the **Added** entry below) — **no operator action required.** Migration `d5e6f7a8b9c0` seeds the OLD fingerprint on databases that already have projects, so the first deploy carrying this feature reindexes the existing backlog once. Until the enqueued reindex completes, hybrid retrieval falls back to BM25-only (functional, lower quality). Manual override remains: `from app.services.embedding_reindex import queue_embedding_reindex`, or "Re-index repository" per project in the UI.
>
> **2. `code_graph_enabled` + `lineage_enabled` now default-on (CPU-heavy)**
> Both flags flip to `True` in this release (W6). Code-graph indexing is CPU-intensive; recommend ≥2 cores on the worker dyno. Operators who want to defer the CPU cost can set `CODE_GRAPH_ENABLED=false` and `LINEAGE_ENABLED=false` in env until ready.
>
> **3. `reranker_enabled` now default-on — requires image update**
> `reranker_enabled=true` requires `sentence-transformers` + a cross-encoder model (e.g. `cross-encoder/ms-marco-MiniLM-L-6-v2`) in the production image. The flag degrades gracefully to a no-op when the library or model is absent — retrieval still works, just without reranking.

### Fixed — W1 intelligence-remediation: data-quality hardening (2026-07-05, branch `worktree-intelligence-remediation`)

Wave 1 of the intelligence-remediation audit. All 15 tasks committed; ruff/mypy clean; unit+integration suite green at ≥72% coverage.

- **DATA-01 (truncation propagation)** — `DataProcessor` additive aggregations (sum/count/count_distinct) over a row-capped input are flagged as `PARTIAL DATA`; the summary and the agent-facing output both carry the caveat; never silently presented as a complete total.
- **DATA-02/04 (dispatcher/synthesis/pipeline truncation honesty)** — `ToolDispatcher._full_data_hint` now distinguishes truncated from complete datasets; the synthesis path and pipeline result builder propagate the same caveat; LLMs downstream cannot conflate a capped sample with the whole.
- **DATA-03 (SQL-correctness prompt)** — `SQLAgent` system prompt updated with explicit instructions on GROUP BY completeness, COUNT(*) vs COUNT(DISTINCT), and NULL-handling to reduce silent miscounts at the generation step.
- **DATA-05 (phone E.164)** — `PhoneCountryService` now requires E.164 format (`+<country_code><number>`); non-E.164 inputs degrade gracefully with a warning rather than producing a silent wrong-country mapping. User-facing: phone→country enrichment now needs E.164-formatted numbers.
- **DATA-06 (DataGate on single-query path)** — `DataGate.check_query_result()` public method added; wired into `ResultValidation` so impossible values (150% conversion, negative counts) are caught on the direct single-query path, not only inside multi-stage pipelines.
- **DATA-09 (chart nulls)** — Chart-building path guards against null/missing values in series data; nulls are rendered as gaps rather than plotted as zero, preventing silent chart distortion.
- **DATA-16/17 (validator/investigation honesty)** — `AnswerValidator` and `InvestigationAgent` prompts updated: both must declare uncertainty when data is partial, and must not assert completeness when the result set is capped or the investigation is inconclusive.
- **SYNC-L1 (satisfiable required-filter guard)** — `RequiredFilterGuard` degrades gracefully when a required filter is satisfiable but cannot be applied (emits a warning + increments `filter_guard_degrade_total`) instead of blocking the query entirely.
- **DATA-14 (range-scan late rows)** — Regression test confirms `_check_value_ranges` scans the full in-memory result when `data_gate_value_range_sample=0` (default); impossible value in the last row of a 501-row result is caught. Positive-cap behaviour documented as intentional speed/correctness trade-off.
- **DATA-15 (reconciliation rounding tolerance)** — Deferred: fix belongs to `insight_memory.py` (W3-owned file). `xfail` test documents the gap.
- **DATA-18 (duplicate/null-rate false signals)** — `_check_duplicates` minimum sample raised from 3 → 10 rows to avoid false positives on legitimately-sparse tables. Null-rate warnings labelled "advisory, based on sample only" per DATA-22.
- **DATA-19 (COUNT semantics doc)** — `_compute_agg` docstring updated with explicit NULL-handling notes: `count` uses SQL COUNT(*) semantics (includes NULLs); `count_distinct` uses SQL COUNT(DISTINCT col) semantics (excludes NULLs).
- **DATA-20 (unformatted numbers)** — `ToolDispatcher._fmt_cell` static helper added; aggregation output loop now calls it instead of `str(v)`; large integers and Decimal values render with thousands separators (e.g. `1,234,567`).
- **DATA-21 (small-fan-out cartesian)** — `xfail` test documents that `_check_cross_stage_consistency` only warns above `cartesian_multiplier` (default 100×); a 2× fan-out passes silently. Known limitation, no over-engineering.
- **DATA-22 (sampled signals unmarked)** — Null-rate and duplicate-rate warnings now include "sampled" / "advisory, based on sample only" labels so the LLM knows the signal is partial.

### Added — W4 intelligence-remediation: schema-capture depth (2026-07-06, branch `worktree-intelligence-remediation`)

Wave 4 of the intelligence-remediation audit. All 18 tasks committed; ruff/mypy clean; unit+integration suite green at 77% coverage (≥72% gate).

- **DBIDX-D1/D2/D3 (MongoDB native introspection)** — `MongoDBConnector` overrides `distinct_values` and `approx_stats` using native aggregation pipelines (`$group`/`$sortByCount`/`$sample`). Field types are inferred by union-sampling nested documents; `$type` operator maps BSON types to SQL equivalents. `ProbeService` routes `distinct_count` and `sample` through connector methods so Mongo never receives a raw SQL fallback.
- **DBIDX-D4 (ClickHouse sort key)** — `ClickHouseConnector.introspect_schema` reads `system.columns.is_in_sorting_key` and sets `ColumnInfo.is_sort_key`; schema-context renderer surfaces it as `[sort-key]`.
- **DBIDX-D5 (PostgreSQL enum + CHECK constraints)** — `PostgresConnector.introspect_schema` queries `pg_type`/`pg_enum` for enum labels and `information_schema.check_constraints` for per-column CHECK expressions; both land in `ColumnInfo.enum_labels` and `ColumnInfo.check_constraints`.
- **DBIDX-D6 (views + `object_kind`)** — all four connectors (PG, MySQL, ClickHouse, MongoDB) index VIEWs and MATERIALIZED VIEWs alongside base tables; `TableInfo.object_kind` is set to `"table"`, `"view"`, or `"materialized_view"` so query generation knows not to DML a view.
- **DBIDX-D8 (comments + indexes render)** — `_format_table_context` in `DbIndexService` (the default multi-table schema context path) now renders column comments, table/column-level indexes, enum labels, and ClickHouse sort-key markers in the schema block handed to the LLM.
- **DBIDX-D9 (approx_stats persistence)** — `DbIndexService` persists `ColumnInfo.distinct_count`, `null_pct`, `numeric_format`, and `enum_labels` into `DbIndex.column_stats_json` and `DbIndex.column_distinct_values_json` (JSON columns added in W0); gated by `db_index_stats_enabled` (default on). These fields are now available to the schema-context renderer and downstream consumers (R9/D7 handoff).
- **DBIDX-D10 (completeness gate)** — `DbIndexService` emits a deterministic completeness score (0–1) per index run; runs below the threshold are logged as warnings rather than silently accepted; prevents regressions from partial connector failures.
- **DBIDX-D11 (MongoDB field inference)** — MongoDB schema inference samples `mongo_schema_sample_size` (default 100) documents per collection, unions field paths across the sample, and derives `ColumnInfo` entries for nested sub-document paths; wider schemas with optional fields get better coverage.
- **DBIDX-D12 (schema-cache bust)** — `SchemaCacheRegistry` invalidates the 300-second TTL schema cache on explicit re-index or schema-change event so a re-index is immediately visible to the next query agent turn.
- **DBIDX-D14 (reltuples < 0 fix)** — `PostgresConnector` treats `pg_class.reltuples < 0` (un-analyzed tables in PG 13+) as `None` (unknown) rather than surfacing a negative row count that confuses LLM table selection.
- **DBIDX-D15 (LLM cap)** — DB-indexing LLM analysis is capped at `db_index_max_tables_analyzed` (default 500) tables per run; tables beyond the cap receive a deterministic fallback analysis to prevent runaway cost on very wide schemas.
- **DBIDX-D16 (column prompt cap)** — the LLM analysis prompt is capped at `db_index_max_prompt_columns` (default 100) columns per table; excess columns are replaced with a `"(… N more columns)"` note.
- **DBIDX-D17 (ClickHouse freshness)** — ClickHouse connector surfaces table `last_modified` from `system.tables.metadata_modification_time` so `KnowledgeFreshnessService` can detect stale schema without a full re-index.
- **DBIDX-D18 (MongoDB freshness)** — MongoDB connector surfaces collection `last_modified` approximated from `collStats.lastModified` (if present) or `$natural` order sampling so freshness checks work on document stores.
- **Pipeline routed via connector methods** — `ProbeService` dialect-aware dispatch means `sample(n)`, `distinct_count(col)`, and `approx_stats(col)` calls go through each connector's native implementation (T6/T7); no raw SQL fallbacks for MongoDB.

**W4 handoff note (R9/D7):** `ColumnInfo.distinct_values`, `distinct_count`, `numeric_format`, and `enum_labels` are now populated by all connectors and persisted to `DbIndex.column_stats_json` / `column_distinct_values_json`; downstream waves can read these from the index without re-querying the DB.

### Removed — W4 intelligence-remediation: dead-code pruning (2026-07-06, branch `worktree-intelligence-remediation`)

- **DBIDX-D13 (dead `SchemaIndexer`)** — removed `app/knowledge/schema_indexer.py` and its unit test; schema rendering is unified in `DbIndexService` + `_format_table_context` (T13); no runtime path lost coverage.

### Added — W0 intelligence-remediation foundations (2026-07-03, branch `worktree-intelligence-remediation`)

Wave 0 of the intelligence-remediation audit (spec `docs/superpowers/specs/2026-07-03-intelligence-remediation-design.md`).
All 18 tasks committed; ruff/mypy clean; unit+integration suite green at ≥72% coverage.

- **`derive_result` helper** — pure function extracted from `SQLAgent._handle_execute_query`; converts raw connector rows + column list into a `QueryResult`; locks the data-shaping contract for downstream waves.
- **`ResultValidation` façade + `AnswerQualityGate`** — `ResultValidation(data_gate, result_gate, *, reconcile)` composes the three post-query quality checks into one callable; `AnswerQualityGate.evaluate` (async) wraps `AnswerValidator`; both wired into the agent paths.
- **DataGate Decimal/truncation fixes** — `Decimal` values are now `float()`-converted before comparison (was silently skipped → bogus pass); row-level loop `break` replaced with early `continue` so all rows are checked, not just the first suspicious one.
- **C-D schema-capture surface** — `ColumnInfo` gains `object_kind`, `sample_values`, `distinct_count`, `null_pct`; `TableInfo` gains `object_kind`; `SchemaInfo` gains `object_kind`; `DbIndex` model gains `sample_values_json`, `stats_json` columns (Alembic migration `add_dbindex_capture_columns`).
- **`RequestTrace` routing columns + migration** — `approach`, `complexity`, `route_ms` columns added to `RequestTrace` (Alembic migration `add_request_trace_routing_columns`); both migrations chain to a single Alembic head.
- **Chunk metadata + `retrieval_degraded` scaffold** — `ChunkMetadata` dataclass with `source_path`, `heading_path`, `token_count`, `embedding_model`; `retrieval_degraded` flag on `KnowledgeResult`; `KnowledgeFreshnessService` emits `retrieval_degraded_total` counter when flagged.
- **Prometheus counters** — `retrieval_degraded_total`, `datagate_block_total`, `filter_guard_degrade_total` registered in `MetricsCollector`; incremented at the gate call sites.
- **Config defaults hardened** — `max_orchestrator_iterations` default lowered 100→20; `chroma_embedding_model` defaults to `BAAI/bge-base-en-v1.5` (512-token context model); `embedder_max_tokens` default 512.
- **Hotspot decomposition** — `format_query_results`, `format_schema_overview`, `format_table_detail` extracted from `SQLAgent` → `app/agents/result_handler.py`; `_record_request_metrics` extracted from `OrchestratorAgent._run_tool_loop` (partial ORCH-A04; larger decomposition deferred to W3).
- **5 validation-lock tests** — regression tests in `tests/unit/test_validation_locks_w0.py` assert current (known-buggy) behavior for findings RET-R3, SQL-S4, ORCH-A01, VAL-V3, DATA-D2; owning waves must flip assertions when fixing.

### Added — Diagnostics capture (2026-06-30, branch `feat/diagnostics-capture-2026-06-30`)

Make failed queries fully diagnosable after the fact (motivated by the cohort/GROUP BY
incident where the failing SQL, raw DB error and repair-attempt history evaporated). Spec
`docs/superpowers/specs/2026-06-30-diagnostics-capture-design.md`, plan
`docs/superpowers/plans/2026-06-30-diagnostics-capture.md`.

- **`query_failures` table + capture** — every failed/recovered query execution persists its
  full failing SQL, full raw DB error (capped), classified `error_type`, and the complete
  repair-attempt history (`QueryFailure` model + `QueryFailureService`; captured in
  `SQLAgent._handle_execute_query` after the validation loop). Best-effort, off the request
  path, gated by `diagnostics_capture_enabled`. Composes with the GROUP BY classifier:
  `error_type` reads `group_by_violation` and `final_status` shows `recovered` vs `failed`.
- **Sync/background-job flag provenance** — `IndexingRun.meta_json["flags"]` snapshots the
  feature-flag state (git webhook/poll, auto-sync, freshness reconciler, schema-change alerts,
  incremental index) at creation, so "which flag produced this failed run?" is answerable.
- **Self-observability** — the diagnostics layer can no longer fail silently: persistence
  failures increment `diagnostics_persist_failures`, surfaced at `/api/metrics` under
  `diagnostics`.
- **Read API** — owner-gated `GET /api/logs/{project_id}/query-failures` (list + filters) and
  `/query-failures/{id}` (detail with attempts), project-scoped + tenant-isolated; frontend
  analytics client methods added.

Audit note: the existing trace stack (RequestTrace/TraceSpan/ErrorLog/IndexingRun + owner/admin
read APIs + LogsScreen) is mature; verified that SSE backpressure does NOT starve trace
persistence (persistence hooks fire for every event) — no fix needed there.

### Fixed — Orchestrator audit remediation (2026-06-27, branch `fix/orchestrator-audit-remediation-2026-06`)

Remediation of the multi-specialist orchestrator audit (intake → routing → planning →
execution → data acquisition → validation → bad-data/replan loops). TDD throughout
(failing test first); backend suite 4635 passing at 75.39% coverage; ruff/mypy clean;
new `make smoke` startup self-check (6 deterministic tests on the revenue/cohort scenario).

- **CRITICAL — DataGate semantic gate revived.** The advertised LLM-semantic column
  classifier was dead in prod and the keyword heuristic only covered percent/date, so
  impossible values in differently-named columns (e.g. `conversion` 150%) and negative
  counts reached the user. Now token-based classification (snake/camelCase aware, no
  substring false positives like `account`→count / `electric`→ctr), strict bounded-percent
  vs loose signed rates (NRR>100%, deltas, declines allowed), hard-fail on negative counts,
  and the `data_gate_llm_semantics` flag is observable when wired without a classifier.
- **Security — cross-tenant SSE/WS leak closed.** `/ask/stream` and the WS endpoint now
  subscribe to the process-global workflow tracker scoped by `user_id`+project, so a stream
  can no longer relay/latch another user's in-flight workflow events.
- **Correctness/robustness:** budget hard-stop now emits a proper terminal `pipeline_end`;
  the tool loop no longer KeyErrors (and discards the turn) on a duplicate tool-call id;
  history trimming is tool-pair-aware (no orphaned `tool_call`/`tool` → no provider 400);
  the generic error handler returns a typed code instead of raw `str(exc)` (no DSN/host
  leak); `process_data` honors its declared `depends_on` (no scavenging an unrelated
  dataset); deterministic exceptions are no longer retried as transient; replans with
  dangling deps are rejected before wasting the budget; `query_database` truncation is
  surfaced so the LLM doesn't aggregate over a silently-capped set; `row_count` semantics
  are uniform across all four connectors (returned-count + `truncated`).
- **Resource/abuse:** `POST /api/chat/ask` now acquires the `agent_limiter` slot (+timeout),
  closing the only chat entry point that bypassed concurrency/hourly caps; external MCP
  tool calls have a wall-clock timeout; auto-investigation is budget-gated + limiter-bound
  and its verdict is surfaced to the user via a Notification instead of dead-ending.
- **Validation honesty:** AnswerValidator parse failures now respect `answer_validator_fail_closed`
  (were fail-open); planner rejects stages missing `stage_id`/`description` (was an uncaught
  `KeyError` mid-planning) and reports duplicate stage ids clearly.

Remaining lower-severity findings are tracked in `docs/ORCHESTRATOR_AUDIT_2026-06.md`.

### Fixed — Orchestrator audit follow-ups (2026-06-29, branch `fix/orchestrator-audit-followups-2026-06`)

All 21 deferred follow-ups from the orchestrator audit remediated, TDD throughout (one
commit per finding); full unit suite green, ruff/mypy clean. Register:
`docs/ORCHESTRATOR_AUDIT_2026-06.md` (§ Follow-up remediation).

- **Pipeline robustness:** per-pipeline wall-clock budget (`pipeline_max_wall_seconds`) caps
  the compounded retry surface; the unified-loop wall budget is now respected by every
  expensive sub-agent (not just SQL); a `process_data` call batched with a fresh
  `query_database` is deferred so it can't transform the previous turn's stale result; a
  replan that repeats a prior plan (by semantic fingerprint) is rejected instead of burning
  the budget; resume has an in-process duplicate-run guard and sample-only restores are
  flagged `truncated` so a sample is never treated as the full dataset.
- **Query/validation:** transient DB connection errors retry (same query + backoff) rather
  than fail immediately; a clean empty result is returned as success (not a failure) and the
  repairer won't re-run an equivalent query; the dynamic per-query timeout reaches every
  connector's `execute_query` (Mongo gains one); DataGate's value-range hard check scans the
  full in-memory result by default.
- **Routing/recovery:** a question mis-routed `direct` can escape to the tool loop via a
  model-emitted sentinel (router prompt hardened); the router honors a configured
  `router_model` and `estimated_queries` now influences pipeline selection.
- **MCP:** `call_tool` returns a structured `MCPToolCallResult` so a tool-level `isError` is
  surfaced to the LLM instead of read as data.
- **Context/observability:** a hard per-result ceiling caps a fresh tool result at insertion;
  `_workflow_owners` is FIFO-bounded and `_stream_tokens` event count is capped; robust router
  JSON extraction (nested/trailing-safe) with a larger token cap.
- **Quality/correctness:** entity-info lookups are attributed as sources; auto-investigation
  gains `auto_investigate_budget_enforcement_enabled`; reconciliation rejects non-finite
  numbers; `process_data` defaults `min_rows=0`; dependency serialization into prompts is
  field-capped; cross-stage/business-rule checks documented as intentionally advisory.
- **WebSocket:** idle timeout (`ws_idle_timeout_seconds`) closes abandoned sockets; pipeline
  Continue/Modify/Retry actions are now plumbed over the WS transport.

### Fixed — R5: code↔DB sync reliability & correctness (2026-06-25 sync audit)

Closes all 22 findings of the five-specialist code↔DB synchronization audit (9 High, 9 Medium,
4 Low). Branch `fix/sync-remediation-2026-06-25`; 18 TDD tasks; combined suite 4560 passing, 75%
coverage; ruff/mypy clean. Spec `docs/superpowers/specs/2026-06-25-sync-remediation-design.md`,
plan `docs/superpowers/plans/2026-06-25-sync-remediation.md`.

- **Reliability (High):** the daily-sync parent `IndexingRun` now emits a continuous heartbeat
  (targeted `UPDATE`, no `version` lost-update) so the stale-run reaper no longer kills a healthy
  multi-minute sync (**H1**); the daily cron sub-steps **adopt-or-skip** instead of launching an
  untracked concurrent pipeline on an active-run conflict (**H9**); `RunCoordinator.start` translates
  the single-active `IntegrityError` into a clean `RunAlreadyActiveError`/409 with session rollback,
  and the partial-unique active index is mirrored onto the model for `create_all` test parity (**H8**);
  `is_indexed` now only counts `completed`/`completed_partial` (a failed-only index is no longer
  reported as indexed) (**H7**).
- **Data correctness (High):** batch table analyses are reconciled by the LLM-echoed `table_name`
  instead of tool-call position, ending silent cross-table misattribution (**H2**); a malformed
  `confidence_score` degrades only its own table instead of aborting the batch (**H3**); a degraded
  LLM run (mostly fallback) no longer overwrites previously-good sync rows, and low-confidence rows
  no longer enforce/surface required-filter guidance (**H4**).
- **Cost & privacy (High):** sync LLM calls are now metered + budget-gated against the project
  owner (manual triggers 429 on exhaustion; cron degrades gracefully; ownerless projects run
  unenforced) (**H5**); DB sample data + distinct values are scrubbed (column denylist + value
  redaction) before egress to the LLM at both the sync and db-index analyzers, with a per-connection
  `send_sample_data_to_llm` opt-out (default on) (**H6**).
- **Medium:** freshness reconciler now covers all connections, not just the first (**M1**);
  schema-qualified table identity prevents same-named cross-schema tables from collapsing (**M2**);
  the daily-sync parent run advances through manifest steps instead of 0%→100% (**M3**); the cron
  wave honors the per-project schedule hour (**M4**); daily sync regenerates the project overview
  and the worker logs the correct matched count (**M5**); investigation enrichment is routed to a
  non-enforced field and `required_filters` payloads are validated + value mappings deep-merged
  (**M6**); graph-derived `op_kind` heuristics are labelled non-authoritative (over-broad write verbs
  reclassified) (**M7**); freshness `warnings` uses a proper default + a `sync_failed` flag (**M8**);
  `get_index_age` guards a NULL `indexed_at` (**M9**).
- **Low:** the reaper logs a sweep even when the driver returns an unknown rowcount (**L1**); the
  prompt header no longer fabricates an "analyzed" date for a never-completed sync (**L2**); daily
  child-run orphaning is covered by H1+H9 (**L3**); context truncation is marked and relevance
  matching tightened (**L4**).

### Added

- **MCP protocol-polish (F5/F6/F9).** Shipped in three batched releases on top
  of the remote mount. **F6 — error contract:** actionable tool/resource failures
  now raise `ToolError` so MCP clients receive a proper `isError=true` result
  (access denied, not-found, budget-exhausted, safety block, rate-limit, internal
  error) instead of a normal result whose body is an `{"error": …}` string.
  **F5 — structured output:** `checkmydata_ping`, `checkmydata_query_database`,
  `checkmydata_search_codebase`, and `checkmydata_execute_raw_query` return typed
  Pydantic models, emitting `structuredContent` + an auto-generated `outputSchema`
  for machine-parseable results; the three `response_format` list tools stay text
  (a single schema can't cover the json+markdown switch — intentional). **F9 —
  cleanups:** `query_database` prefers an `is_active` connection when defaulting;
  the `project_schema` resource caps aggregation at 500 tables with
  `total_tables`/`truncated`; `sse` is marked deprecated in the CLI help (still
  accepted); the principal is a typed `Principal` `TypedDict`; and the benign
  userless-sync `TracePersistence` "skipping initial persist" log dropped from
  WARNING to DEBUG to quiet prod logs. Plan:
  `docs/superpowers/plans/2026-06-23-mcp-protocol-polish.md`.

- **MCP server: remote multi-tenant HTTP mount.** The MCP server can now be
  mounted into the FastAPI app as an ASGI sub-app at `/mcp` (streamable-HTTP,
  stateless), gated behind **both** `MCP_ENABLED` and the new
  `MCP_MOUNT_ENABLED` (default off — enabling the stdio surface no longer
  exposes the network endpoint). On the mounted transport, every request is
  authenticated **per request**: a pure-ASGI `McpAuthMiddleware` resolves the
  `Authorization: Bearer` token (`cmd_mcp_…` or JWT; `X-API-Key` fallback) to a
  principal carried in a `ContextVar`, so two clients with two tokens resolve to
  two different users — closing the prior gap where the network transport bound
  every caller to one env-configured user. Fails closed (`401` +
  `WWW-Authenticate: Bearer`) on missing/invalid/errored auth. New config:
  `MCP_MOUNT_ENABLED`, `MCP_MOUNT_PATH` (default `/mcp`), `MCP_ALLOWED_HOSTS`
  (opt-in DNS-rebinding Host validation; empty = permissive). Transport runs
  `stateless_http=True, json_response=True` for horizontal scaling. The stdio
  entry point (`python -m app.mcp_server`) is unchanged. New tests prove
  per-request isolation under both sequential and concurrent (`asyncio.gather`)
  load. Design/plan: `docs/superpowers/specs/2026-06-22-mcp-server-hardening-design.md`,
  `docs/superpowers/plans/2026-06-22-mcp-remote-hardening.md`.

### Changed

- **MCP agent tools enforce token budgets + concurrency.**
  `checkmydata_query_database` and `checkmydata_search_codebase` now run the
  shared token-budget gate before invoking the orchestrator (returning an
  upgrade hint when a plan's budget is exhausted), and all three agent-invoking
  tools acquire a per-user slot from the existing `agent_limiter` (concurrency +
  hourly cap, shared with chat). The budget gate logic was extracted from the
  chat route into `UsageService.check_token_budget` so both surfaces share one
  implementation (chat behaviour unchanged). MCP request traces now persist
  under the mount via a runtime trace-service holder, replacing the
  `app.main` reach-through that never resolved in the standalone process.

### Fixed

- **Pipeline checkpoint "Continue / Modify / Retry" buttons were dead.** When a
  multi-stage pipeline paused at a checkpoint (`stage_checkpoint` / `stage_failed`),
  the agent's `viz_config` — which carries `pipeline_run_id` (+ `stage_id`) — was
  built by the backend but **never serialized** into any client-facing response
  (REST `/api/chat/ask`, SSE `/api/chat/ask/stream` `result` event, or the
  WebSocket `response` payload all dropped it). The checkpoint card still rendered
  (its visibility is driven by the separate streaming `checkpoint` event), so the
  buttons appeared, but the frontend never learned `pipeline_run_id`; its resume
  handler (`sendPipelineAction`) guards `if (!pipelineRunId) return`, so every
  click silently no-op'd and the pipeline could not be resumed. Added the
  `viz_config` field to `ChatResponse` and to all three response paths (and the
  matching frontend `ChatResponse` type). New regression tests cover both the
  REST and SSE checkpoint paths.

- Pinned `mcp` to exactly `==1.27.2` (was `>=1.2.0`) for CI reproducibility,
  matching the ruff/mypy pinning convention.

## [1.14.0] - 2026-06-21 - Audit remediation, MCP tokens & sync-workflow reliability

### Added

- **MCP observability + drop-in agent skill.** Every MCP auth attempt, tool
  start/ok/crash, and key-CRUD event now emits a structured log line
  (`MCP auth: …`, `MCP tool <name> starting (user=…)`, `MCP key issued`,
  etc.) — see `docs/MCP_SERVER.md#logging--debugging` for the grep cheatsheet.
  Plaintext tokens are redacted to their 12-char display prefix in every
  log; tests pin that the secret cannot leak. New documentation:
  `docs/MCP_SERVER.md` (full integration guide), `API.md` (token CRUD
  endpoints + rate limits), `backend/.env.example` (per-user vs operator
  modes), `CLAUDE.md` (architecture note). Portable agent skill at
  `.claude/skills/checkmydata-mcp/` with `SKILL.md`,
  `references/client-configs.md` (Claude Desktop, Cursor, OpenAI Agents
  SDK), `references/tools.md` (tool schema reference), and
  `references/troubleshooting.md` (common error → root-cause table) — any
  MCP-aware agent can ingest this folder and learn the full integration
  flow.

- **Per-user MCP API tokens.** Each user can mint their own `cmd_mcp_…`
  tokens (`POST /api/auth/mcp-tokens`) and point Claude Desktop / Cursor /
  any MCP client at them via `CHECKMYDATA_API_KEY`. The MCP `authenticate()`
  flow now resolves a per-user token to the issuing user, so tool calls and
  resources are scoped to that user's project membership — no shared
  service-account binding required. Storage: new `mcp_api_keys` table
  (sha256 hash + display prefix, optional expiry, revocation, last-used
  touch). Routes (JWT/session-authenticated): list/create/revoke; plaintext
  is returned exactly once at creation. Legacy server-level
  `CHECKMYDATA_API_KEY` + `MCP_API_KEY_USER_ID` operator binding remains
  for single-tenant self-hosted setups. Frontend: `McpTokenManager` in the
  Settings panel with create/list/revoke + one-time plaintext reveal and a
  Claude Desktop config snippet. New backend tests cover issuance,
  hashed-lookup, revocation, expiry, the per-user auth path, and the route
  contract (no plaintext leak on list).

- **MCP server best-practices alignment.** All MCP tools now use the
  `checkmydata_*` service prefix to avoid collisions with other MCP servers a
  client may load in parallel. Every tool carries explicit `ToolAnnotations`
  (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) so
  clients can render appropriate confirmation prompts. List tools
  (`list_projects`, `list_connections`, `get_schema`) gained pagination
  (`offset`/`limit` with `has_more`/`next_offset`) and a `response_format`
  switch between `"json"` (default) and `"markdown"`. New `checkmydata_ping`
  tool returns the resolved principal for client smoke-testing. The package
  now re-exports `create_mcp_server`. Tool/resource descriptions, titles, and
  MIME types are filled in for richer client UI. Tests cover annotations,
  pagination, markdown output, and the package export. Server name updated
  from `CheckMyData.ai` to `checkmydata-mcp` per the MCP naming convention.

- **Knowledge pipeline visibility.** New `GET /api/projects/{id}/pipeline-status`
  aggregates repo index, DB index, and code-DB sync state for all project
  members. ARQ worker workflow events are bridged to API SSE via Redis pub/sub
  (`cmd:workflow_events`). Frontend polls pipeline status and seeds
  `ActiveTasksWidget`, Sidebar, ConnectionSelector, and Knowledge Health panel.

- **Heroku worker + Redis TLS.** Production Docker image installs the `[redis]`
  extra (ARQ task queue). `heroku.yml` and CI deploy release both `web` and
  `worker` dynos. Heroku `rediss://` URLs use `ssl_cert_reqs=none` via
  `app/core/redis_tls.py` (redis-py 5.x compatibility).

- **Daily knowledge sync cron.** Opt-in nightly job (`DAILY_KNOWLEDGE_SYNC_ENABLED`)
  at 00:00 Europe/Berlin runs incremental repo index → DB index → code↔DB sync
  for every eligible project (repo + active connections). Results are persisted
  in `knowledge_sync_runs` and logged with the `Cron: daily knowledge sync`
  prefix for monitoring.

- **Sync-workflow reliability (heartbeat + reaper, durable audit, single-flight cron).**
  A set of interlocking features that make background indexing and sync jobs
  crash-proof and observable:

  - *Heartbeat + StaleRunReaper crash recovery:* every DB-index, code↔DB sync,
    and repo-index run now ticks a `heartbeat_at` timestamp on its status row
    every `HEARTBEAT_INTERVAL_SECONDS` (default 30 s). `StaleRunReaper` runs
    in both the web and worker processes every `REAPER_INTERVAL_SECONDS`
    (default 60 s); any `running` row whose heartbeat is older than
    `STALE_RUNNING_HEARTBEAT_TIMEOUT_SECONDS` (default 300 s) is reset to
    `failed`, so a hard worker crash no longer leaves the UI spinning forever.
    Controlled by `REAPER_ENABLED` (default `True`).

  - *Durable daily-sync audit + history endpoint:* the daily knowledge sync now
    records a `knowledge_sync_runs` row with full outcome (per-project status,
    counts, errors) in a crash-safe way — the audit row is written even if the
    job process dies mid-run. New `GET /api/projects/{id}/sync-history` returns
    the last N runs with per-project breakdown (see `API.md`). Frontend: a
    **Sync History** panel in Project Overview shows run timeline, duration, and
    errors.

  - *Single-flight cron via Redis advisory lock:* the daily_sync ARQ cron
    acquires a Redis `SET NX EX` lock before scheduling work so only one
    scheduler instance can trigger a given sync window, eliminating duplicate
    runs on multi-dyno deployments.

  - *Parent `daily_sync` workflow:* a durable ARQ parent task orchestrates each
    project's sync steps (repo → DB → code↔DB) as child tasks, emitting
    per-project progress SSE events and writing the audit row with final status.

  - *Stale-marking gate:* DB-index and sync stale-marking is gated on real
    status changes — a row already at `failed`/`idle` is not touched again,
    preventing spurious `updated_at` bumps and false SSE events.

  - *Unified background-tasks store:* replaced the frontend `task-store` with a
    unified `useBackgroundTasks` Zustand store that reconciles ARQ/SSE events
    and poller results using SSE-provenance precedence — a running SSE event
    cannot be overwritten by a stale poll response.

  API, agent/orchestrator, MCP, connectors/SSH, and billing:
  - *MCP resources auth (P0):* `project://{id}/schema|rules|knowledge` resources
    now resolve a principal and enforce project membership via
    `_require_project_access` — same fail-closed ownership model as MCP tools.
  - *SSH hardening (P0):* default host-key policy is now `tofu` (unknown policy
    values fail closed to `strict`); SSH pre-commands are validated against a
    strict allowlist (`app/connectors/ssh_pre_commands.py`) with metacharacter
    rejection, count/length limits, and validation at both the API layer and
    `ssh_exec`.
  - *Billing end-to-end (P0):* new `plans`/`subscriptions`/`stripe_events`
    tables (+ seeded Free/Pro/Team plans), Stripe Checkout/Customer Portal/
    webhook routes under `/api/billing/*`, `EntitlementService` (plan-derived
    token limits, connection/project quotas with HTTP 402), `BillingService`
    with idempotent webhook event handling, `/pricing` marketing page,
    `PricingTable` + `BillingPanel` UI, and 402-aware frontend API client.
    Token budget gate (`check_budget`) is now wired into all chat entry points
    (HTTP/SSE/WS) with plan-based limits.
  - *Redis-backed limits (P1):* central `app/core/redis_client.py`; slowapi
    rate limiting, `AgentLimiter` (Lua-scripted concurrency slots), and
    `WsTicketStore` (SET EX / GETDEL) all use Redis when configured, with
    in-memory fallbacks for dev.
  - *Sentry (P1):* backend `sentry-sdk[fastapi]` and frontend `@sentry/nextjs`
    initialization with shared PII/secret scrubbing (`app/core/sentry.py`,
    `frontend/src/lib/sentry-scrub.ts`) covering Bearer tokens, API keys,
    cookies, DSNs, and emails.
  - *ClickHouse streaming + health loop (P1):* `ClickHouseConnector` now streams
    row blocks and stops at the row cap instead of materializing full results;
    the background health loop iterates all registered connector pools via the
    new `app/core/connector_pools.py` registry.
  - *Orchestrator tails (P1):* stuck pipelines emit a `stage_failed` tracker
    event; `WorkflowTracker.end` reports the true terminal status;
    `AnswerValidator` fails closed on LLM errors (configurable via
    `answer_validator_fail_closed`).

### Changed

- **Frontend auth is cookie-only:** removed the legacy `localStorage`
  `auth_token` fallback from `_client.ts` / `sse.ts`; all requests rely on
  httpOnly session cookies + CSRF.
- **Next.js security headers:** `next.config.ts` now emits CSP, HSTS,
  `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, and
  `Permissions-Policy` for the Next shell.
- **Feature flags default-on:** `orchestrator_auto_investigate_enabled`,
  `hybrid_retrieval_enabled`, and `schema_retrieval_enabled` now default to
  `True`; `code_graph_enabled` and `lineage_enabled` remain opt-in.
- **`chat.py` decomposed** (2 855 → ~1 700 lines): session CRUD moved to
  `chat_sessions.py`, feedback/learning-credit endpoints to `chat_feedback.py`,
  and estimate/search/suggestions/explain-sql/summarize to `chat_utility.py`.
  Route URLs are unchanged.

### Removed

- Deprecated legacy modules `app/core/orchestrator.py` and
  `app/core/tool_executor.py` (superseded by `app/agents/*`).

- **Knowledge Architecture roadmap — Phase 0 & Phase 1.** Foundation work toward
  a unified Knowledge Fabric (see `docs/KNOWLEDGE_CATALOG.md`).
  - *Phase 0 (Stabilize & Unify):* the plan-summary routing label now mirrors the
    actual router decision (`RouteResult.use_complex_pipeline` from planner
    signals) instead of the cosmetic table-count heuristic (BACKLOG 10.1); DB
    indexing is dispatched through a single `_dispatch_db_index` helper that uses
    `task_queue.enqueue` (ARQ) when Redis is configured and falls back to
    in-process `asyncio` otherwise, with an ARQ-aware status endpoint that no
    longer false-resets worker-managed runs to `failed`; new `task_queue.is_arq_active()`
    helper; new `docs/KNOWLEDGE_CATALOG.md` artifact-schema & `ContextPack` contract.
  - *Phase 1 (Knowledge Catalog):* new `KnowledgeCatalogService` read-facade and
    `Artifact`/`ContextPack` DTOs (`backend/app/knowledge/context_pack.py`) that
    assemble a structured, traceable bundle (tables+sync notes, lineage,
    learnings, insights, rules, RAG chunks, freshness) from the existing stores
    with per-section graceful degradation. `KnowledgeFreshnessService` now emits
    structured `FreshnessWarningDetail`s carrying a machine-readable
    `recommended_action` (reindex_db / reindex_repo / resync). New
    `GET /api/projects/{id}/knowledge-health` endpoint and a **Knowledge Health**
    UI panel in Project Overview showing artifact counts and one-click
    re-index/re-sync buttons wired to the consolidated execution path.
  - *Phase 2 (Event-Driven Smart Ingestion):* knowledge now refreshes itself
    after a `git push` without user action. All triggers ship OFF by default
    (opt-in flags). New `POST /api/repos/{id}/webhook` endpoint verifies
    GitHub-style `X-Hub-Signature-256` HMAC (and GitLab `X-Gitlab-Token`),
    debounces push bursts (`WEBHOOK_DEBOUNCE_SECONDS`), and enqueues a re-index
    via the consolidated `_spawn_repo_index` dispatcher. A new ARQ task
    `run_repo_index` runs out-of-process when Redis is configured (mirrors the
    in-process path: checkpoint/resume, docs/BM25, overview, auto-sync). A cron
    poll loop (`GIT_POLL_ENABLED` / `GIT_POLL_INTERVAL_MINUTES`) covers repos
    without webhooks by `git fetch` + HEAD comparison. The repo index→sync chain
    is automatic (`AUTO_SYNC_AFTER_INDEX`) via `maybe_autostart_sync`, closing
    the lineage-lag gap. A `FreshnessReconciler` (`FRESHNESS_RECONCILER_ENABLED`)
    in the maintenance loop evaluates `KnowledgeFreshness` per connection and
    auto-dispatches DB re-index / resync / repo re-index when stale. RAG chunks
    now carry temporal metadata (`commit_sha`, `indexed_at`, `source_path`),
    closing the retrieval temporal gap. New `_dispatch_code_db_sync` /
    `maybe_autostart_db_index` consolidate the sync/index dispatch paths.
  - *Phase 3 (Retrieval Stack):* optional cross-encoder reranker
    (`backend/app/knowledge/reranker.py`) as a second stage over fused
    hybrid/schema candidates — lazy model load, graceful no-op when
    `sentence-transformers` is absent (`RERANKER_ENABLED`, `RERANKER_MODEL`,
    `RERANKER_CANDIDATES`). Wired into `HybridRetriever`, `KnowledgeAgent`,
    `ContextLoader`, and a new async `SchemaRetriever.aquery` used by
    `SQLAgent`. New deterministic, LLM-free retrieval-eval harness
    (`backend/app/eval/`: golden set, `hit@k`/`MRR`/context precision·recall/
    `nDCG@k`, threshold gate) with a golden dataset and a CI gate
    (`.github/workflows/ci.yml`).
  - *Phase 4 (Context Planner):* `ContextPlanner`
    (`backend/app/agents/context_planner.py`) turns eager context loading into
    query-aware lazy loading — a `ContextPlan` (needs + per-category limits)
    derived from the question and router signals (`CONTEXT_PLANNER_ENABLED`,
    `CONTEXT_PLANNER_MODE` heuristic|llm, `CONTEXT_PLANNER_BUDGET_TOKENS`).
    `KnowledgeCatalogService.get_context_pack` honours the plan and enriches
    each `Artifact` with a `trust` block (confidence + freshness) via the trust
    layer; `ContextPack` gains `plan`, `all_artifacts()`, and a
    `provenance_summary()` for per-block reasoning transparency.
    `ContextLoader.build_context_pack` is the orchestrator's single entry point.
  - *Phase 5 (Proactive & Cross-Source Intelligence):* proactive
    `schema_change` insights — a DB re-index that detects added/removed/changed
    tables vs the last persisted fingerprint stores an actionable insight
    (`SchemaChangeDetector`, `SchemaChangeAlertsEnabled`), wired into
    `DbIndexPipeline` and surfaced through the existing freshness/insight loops.
    New cross-source foundations (`backend/app/knowledge/cross_source.py`):
    `CrossSourceJoinPlanner` proposes explainable join keys across *different*
    connections (multi-DB JOIN), and `CrossSourceCausalGraph` unions intra-DB
    FK edges with code↔DB lineage into one directed graph answering
    "what feeds / consumes X?" across the code/DB boundary.

- **Pipeline + Admin UX upgrade (Phases 0–4).** Redesigned live pipeline progress
  (`StageProgress`) with `ProgressBar`, icon-based `StatusBadge`, progressive
  disclosure, and `CheckpointCard` data preview. Wired `ToolCallIndicator` during
  active stages; `data_gate` is a first-class SSE event (backend frozenset +
  frontend handler with validating sub-state). Mobile reasoning opens in a bottom
  sheet. Shared UI primitives (`Button`, `Input`, `Card`, `Badge`, `ProgressBar`).
  App shell IA: Setup / Workspace / Operations sidebar groups, deep-linkable
  `?panel=` routes, Project Overview default panel, consolidated Settings, Live
  Activity vs Request History naming, Knowledge hub for Insights/Metrics.
  Custom motion easing tokens in `globals.css` (see DESIGN_SYSTEM §3.2).

Fixes a batch of correctness and lifecycle issues found in a full
business-logic audit of the orchestrator, data integration/storage, and the
self-learning/memory system.

### Fixed

- **Usage Summary "Failed to fetch" on Heroku.** slowapi rate limiting uses Redis
  when `REDIS_URL` is set; Heroku `rediss://` requires `ssl_cert_reqs="none"`
  (same as ARQ/worker). Without it, every rate-limited route (including
  `GET /api/usage/stats`) crashed with SSL verify errors → HTTP 500. Fixed by
  passing `redis_connect_kwargs()` into slowapi `storage_options`.

- **Google sign-in missing on production login page.** Frontend CSP added in
  `next.config.ts` (security headers rollout) blocked Google Identity Services
  (`accounts.google.com` / `apis.google.com` script, connect, and iframe). The
  client ID was baked into the bundle but GIS never loaded, so the login form
  showed email/password only. CSP now mirrors the backend Google OAuth
  allowlist (`script-src`, `connect-src`, `frame-src`, `img-src` for profile
  avatars).

- **Multi-stage chat crash: `WorkflowTracker.emit() got multiple values for
  argument 'status'`.** Every orchestrated request that produced a multi-stage
  execution plan failed with `An unexpected error occurred`. `StageExecutor.
  _emit_stage_result` built an `extra` dict containing a `"status"` key and ALSO
  passed `result.status` positionally to `emit(workflow_id, step, status, ...,
  **extra)`, so `**extra` collided with the positional `status` parameter
  (Python raises a `TypeError` at argument binding). Fixed by dropping the
  redundant `"status"` key from `extra` (the value is already conveyed as the
  positional `status` -> top-level `WorkflowEvent.status` and the SSE payload),
  and updating the frontend `stage_result`/`stage_complete` handler to read the
  top-level `event.status` instead of `extra.status` (value-identical). Closed
  the test gap that let it ship: the `StageExecutor` test tracker now uses
  `create_autospec(WorkflowTracker)` so the real `emit` call signature is
  enforced (plain `AsyncMock(spec=...)` does not), plus a regression test for
  `_emit_stage_result` (success + error). No backend consumer relied on
  `extra.status` (trace persistence uses the top-level `evt.status`).
- **LLM agent outage: Anthropic mid-conversation `system` 400.** Every
  multi-turn chat (and any session with an auto-welcome message) failed with
  `LLMAllProvidersFailedError` -> `400 Bad Request` from OpenRouter for
  `anthropic/*` models. The orchestrator inserted an `--- END OF CONVERSATION
  HISTORY ---` marker as a `Message(role="system", ...)` after the chat history;
  Anthropic (and Bedrock via OpenRouter) reject a `system` role that does not
  immediately follow a user message. Fixed by folding the history-framing
  guidance and the continuation summary into the final user turn instead of
  emitting mid-conversation `system` messages. Added a defensive normalizer in
  the OpenRouter adapter (`_merge_nonleading_system`) that merges any non-leading
  `system` message into the adjacent user turn, making the whole class of bug
  unreachable from any future caller.
- **Planner dict-tool `AttributeError` log spam.** `AdaptivePlanner` passed
  `_CREATE_PLAN_TOOL` (a raw OpenAI function-schema `dict`) where a `Tool`
  dataclass was expected, raising `'dict' object has no attribute 'parameters'`
  on every plan attempt (silenced by a fallback but noisy in logs). Hardened
  `_tools_to_schema`/`_tools_to_anthropic` to accept dict tool specs
  (pass-through / mapped to Anthropic shape) via a new `ToolSpec` type, emit a
  valid `items` clause for `array` parameters (and `properties` for `object`),
  added an optional `ToolParameter.items` field, set explicit array `items` on
  the `git_tools` path params, and dropped the `# type: ignore[list-item]` hacks
  in the planner.
- **Split-domain cookie auth outage (post T-SEC-3).** Browser login broke in
  production because the SPA (`checkmydata.ai`) and API (`api.checkmydata.ai`)
  run on different subdomains while `AUTH_COOKIE_DOMAIN` was empty (host-only).
  The non-httpOnly CSRF cookie set by the API was unreadable by the SPA, so the
  double-submit header was never sent and every cookie-authenticated mutation
  (notably `POST /auth/refresh` during session restore) returned 403, bouncing
  users back to `/login` after a successful Google/email login. Fixed by scoping
  the session + CSRF cookies to the shared parent domain
  (`AUTH_COOKIE_DOMAIN=.checkmydata.ai`). Added a startup guardrail that warns
  when `AUTH_COOKIE_DOMAIN` is empty while serving cross-origin HTTPS SPA
  origins, hardened `clear_session_cookies` to also expire legacy host-only
  cookies, and documented the parent-domain requirement.

### P0 security & reliability (S1/S2 launch-blockers)

Implements the first remediation sprint from the production audit
(`docs/production-plan/00-AUDIT-FINDINGS.md`): the pure-code security and
reliability fixes that unblock any public/paid launch.

- **Query result bounding / MySQL OOM fix (T-ARCH-5).** `MySQLConnector.execute_query`
  now streams via a server-side cursor (`aiomysql.SSDictCursor` + `fetchmany`)
  instead of materializing the full result with `fetchall()`. A shared byte guard
  (`cap_rows_by_bytes`, `MAX_RESULT_BYTES=50MB` in `connectors/base.py`) backstops
  the row cap for wide rows/BLOBs and is applied consistently across the MySQL,
  Postgres, and ClickHouse connectors. `truncated` is reported accurately.
- **CSP + HSTS headers (T-SEC-6).** `SecurityHeadersMiddleware` now emits a
  configurable `Content-Security-Policy` (report-only capable) and
  `Strict-Transport-Security` (HSTS, applied only over HTTPS, proxy-aware via
  `X-Forwarded-Proto`). New `SECURITY_CSP_*` / `SECURITY_HSTS_*` settings.
- **MCP authentication & tenancy (T-SEC-1).** Every MCP tool now requires an
  authenticated principal (no more `mcp-user`/`mcp-anonymous`); project/connection
  ownership is enforced via `MembershipService.can_access` / `list_accessible`,
  `list_projects` is scoped to the caller, the API key is bound to a real platform
  user (`MCP_API_KEY_USER_ID`, compared with `hmac.compare_digest`), and the server
  is off by default (`MCP_ENABLED`), refusing to start unconfigured.
- **WebSocket ticket auth (T-SEC-2).** The chat WS no longer accepts a JWT in the
  URL query string. Clients call an authenticated `POST /api/chat/ws-ticket` to
  mint a short-lived, single-use ticket (`app/core/ws_tickets.py`) and pass it via
  `Sec-WebSocket-Protocol` — credentials never appear in a URL/log.
- **httpOnly cookie session + CSRF (T-SEC-3).** Login/register/Google/refresh now
  set the JWT as an `httpOnly`/`Secure`/`SameSite` cookie plus a readable CSRF
  cookie (`app/core/auth_cookies.py`); `get_current_user` accepts the cookie and
  enforces a double-submit CSRF check on cookie-authenticated mutations. Added
  `POST /api/auth/logout`. `Authorization: Bearer` still works for API clients.
  Frontend stops persisting the token in `localStorage`, sends cookies
  (`credentials: "include"`) + the `X-CSRF-Token` header, and restores sessions
  via refresh.
- **Coverage gate aligned with reality (T-QA-1).** The CI/`pyproject` coverage
  floor is raised from `--fail-under=40` to `72` to match the documented value in
  `README.md`/`CONTRIBUTING.md` (actual combined coverage ~73%); `docs/DEPLOYMENT.md`
  updated to match. New tests cover all of the above (connector bounding + byte
  guard, security headers, MCP auth/tenancy, WS tickets, cookie/CSRF).

### Live Git access + release cohort analysis

Gives the orchestrator live, read-only access to the project's local Git clone
(commit history, diffs, blame, releases, authorship, churn, and commit-trailer
review signals) and a release→cohort bridge so it can correlate releases with
post-release retention/revenue.

- **`GitInspector` service** (`backend/app/knowledge/git_inspector.py`) — async,
  read-only GitPython wrapper: `log`, `show`, `diff`, `blame`, `list_releases`,
  `authors_stats`, `file_churn`, `commits_touching`, `review_signals`. Security
  hardened: explicit arg lists (never `shell`), path-traversal guard
  (`is_relative_to`), output/count limits, no hook execution, binary/non-UTF-8
  safe, and a typed error taxonomy (`RepoNotClonedError`, `InvalidRefError`,
  `PathOutsideRepoError`, `GitCommandFailedError`). Empty/unborn-HEAD repos and
  bad refs are handled explicitly.
- **`GitAgent` sub-agent** (`backend/app/agents/git_agent.py` + `prompts/git_prompt.py`
  + `tools/git_tools.py`) — mirrors `KnowledgeAgent`'s bounded tool-calling loop,
  with a clone-freshness warning (commits ahead of the last indexed SHA), an
  opt-in auto clone-or-pull (`git_agent_auto_pull`), a deterministic
  `get_release_timeline`, and `write_code_note`.
- **Single-loop wiring.** New orchestrator meta-tools `analyze_git`,
  `get_release_timeline`, and `write_code_note` (gated by a `has_repo` capability
  flag threaded through the router, context loader, tool definitions, and
  prompts, exactly like `has_kb`); dispatched to the `GitAgent` via
  `ToolDispatcher`. The router gains a `git` route that downgrades to `explore`
  when no clone is present.
- **Full pipeline wiring.** `analyze_git` is now a first-class planner stage tool
  (`query_planner` validation + `stage_executor._run_git_stage`), enabling the
  release→cohort recipe: `analyze_git` → `query_database` → `process_data`
  (cohort_window) → `synthesize`.
- **`cohort_window` data operation** (`backend/app/services/data_processor.py`) —
  buckets rows into each release's `[release, release+window]` and computes summed
  revenue or distinct-id retention at 7/14-day (configurable) windows. Robust
  date parsing (unparseable rows skipped and counted), empty-window safe, column
  validation. Structured params reach the single-loop `process_data` tool via a
  new `params_json` blob.
- **Code findings persisted to Insight Memory.** Added the `code_finding` insight
  type; `write_code_note` stores durable findings that the context loader already
  auto-injects into future prompts.
- **Bug fix:** `ContextLoader.has_repo` referenced `Path` without importing it,
  so the capability probe always returned `False` (caught by the new unit test).
- **Tests.** New `test_git_inspector.py` (temp-repo + edge cases),
  `test_git_agent.py`, `test_tool_dispatcher_git.py`, plus git-route/plan/stage/
  cohort_window/has_repo cases added to the router, planner, stage-executor,
  data-processor, tools, and context-loader suites.

### Marketing site — narrative, conversion & SEO refine

Repositions the landing and marketing pages around the product's real moat —
correct answers grounded in your schema *and* codebase, self-healing queries,
and institutional memory — and replaces unverifiable social proof with honest,
verifiable trust signals. The cinematic 2.5D system is unchanged; this is a
copy/structure/SEO refine.

- **Hero repositioned to correctness.** H1 now leads with "Correct answers from
  your database — on the first try"; the "Like ChatGPT, but for your database"
  hook is demoted to a small secondary line, and the subhead explains *why* the
  answers are correct (schema + codebase context).
  (`frontend/src/app/(marketing)/page.tsx`)
- **Honest trust signals.** The social-proof bar's unverifiable claims and the
  "Most loved feature" badge are replaced with true signals (MIT open source,
  read-only by default, credentials encrypted at rest, self-host or hosted,
  transparent SQL) plus an optional live GitHub star count that renders only
  when it truly resolves (server-fetched, 1h revalidate, hidden on failure/zero).
- **Moat-first features.** Codebase-aware context is promoted to first; new
  Self-healing queries and Institutional memory cards surface vision-level
  differentiators; all descriptions tightened to benefit-first.
- **New "why the answers are correct" section** (context engine: schema + code +
  rules + memory → validated, dialect-aware SQL) with an honest comparison vs. a
  plain SQL editor and vs. a generic chatbot.
- **Landing FAQ** with objection handling (safety/read-only, vs. ChatGPT, no SQL
  required, what codebase indexing sends, self-host vs. hosted), reusing the
  support accordion pattern.
- **SEO schema & metadata.** Landing JSON-LD now emits `Organization`,
  `SoftwareApplication`, and `FAQPage`; support adds `FAQPage` + `BreadcrumbList`;
  about/contact add `BreadcrumbList`. Meta/OG/Twitter descriptions across the
  landing, about, and root layout are unified around the correctness narrative
  while keeping text-to-SQL / natural-language keywords.
- **Cross-page consistency.** About hero/mission and the footer tagline are
  re-threaded around context/correctness/memory; subtle `cmd-reveal` cohesion
  added to about/support headers (each mounts `CinematicEngine` so reveals
  resolve, with the existing reduced-motion + `<noscript>` failsafes intact).

### Conversational turn isolation & response language

Makes the orchestrator behave like a normal chat partner: it acts only on the
latest user message instead of re-running tasks from earlier turns, and it
replies in the user's language.

- **History is read-only, never re-executed.** The unified tool loop now keeps
  full conversation history for reference but hard-isolates it: a strengthened
  boundary system message states that prior turns are already answered and must
  never be re-run, and a new `CURRENT TURN FOCUS` block in the orchestrator
  prompt reinforces that only the latest message is the task.
  (`backend/app/agents/orchestrator.py`,
  `backend/app/agents/prompts/orchestrator_prompt.py`)
- **Raw SQL stripped from history.** `ChatService.get_history_as_messages` no
  longer echoes the executed `query: SELECT ...` text into assistant history —
  the strongest cue for the model to re-run earlier queries. Result-shape
  metadata (viz, row count, columns, insight/follow-up counts) is preserved.
  (`backend/app/services/chat_service.py`)
- **Per-turn dedup safety net.** New `ToolDispatcher.filter_already_executed`
  skips a data-retrieval call whose question semantically matches one that
  already *succeeded* earlier in the same turn. Gate-flagged and failed calls
  are intentionally not recorded, so corrective re-queries are never blocked.
  (`backend/app/agents/tool_dispatcher.py`, `backend/app/agents/orchestrator.py`)
- **Think in English, answer in the user's language.** A language rule is
  injected at every user-facing synthesis point — orchestrator `PRINCIPLES`,
  direct-response prompt, step-limit synthesis (`build_synthesis_messages`),
  emergency synthesis, and the complex-pipeline `_synthesize` — instructing the
  model to reason internally in English but write the final answer in the same
  language as the user's most recent message. Internal/intermediate prompts
  (planner, router, SQL agent, analysis stage) stay English.

### Google sign-in button disappearing on the login/register page

- **Fixed an init race that hid the Google button.** The Google Identity
  Services init effect on `/login` ran while the page was still in its
  `restoring` state — during which the page renders only a spinner, so the
  button container (`googleBtnRef`) is not mounted. The effect would call
  `renderButton()` against a `null` ref and bail, and (since its deps did not
  include `restoring`) never retry once restore finished. With the GIS script
  already cached — e.g. landing → login warm navigation — the button silently
  vanished. The effect now waits for `!restoring` and re-runs when restore
  completes, so the button reliably renders. The build-time
  `NEXT_PUBLIC_GOOGLE_CLIENT_ID` and CSP were verified correct and were not the
  cause. (`frontend/src/app/login/page.tsx`)
- **Regression tests** cover the warm-navigation race (GIS preloaded + deferred
  restore → button renders after restore) and the no-client-id case.
  (`frontend/src/__tests__/components/LoginPage.test.tsx`)

### Marketing landing — cinematic 2.5D redesign

- **Cinematic landing motion layer (`epic-design`).** The marketing landing now
  has a dark, depth-layered "intelligence" treatment: a drifting technical
  grid, parallax glow blobs, scroll-reveal entrances with stagger, word-lighting
  shimmer on accent headings, and a rising showcase. All built from existing
  semantic design tokens — no color reskin, no image assets, no GSAP.
- **Animated "intelligence core" hero visual.** New `SchemaGraph` (pure SVG +
  CSS) shows database/codebase sources streaming data into a pulsing core that
  emits a verified, charted answer. (`components/marketing/SchemaGraph.tsx`)
- **`CinematicEngine`** client component drives reveals (IntersectionObserver)
  and depth parallax (rAF). Honors `prefers-reduced-motion` (snaps to final
  state, no listeners) and disables parallax on touch (`pointer: coarse`).
  A `<noscript>` failsafe keeps all content visible when JS is off.
- **Design system:** new `cmd-*` cinematic animation catalog documented in
  `DESIGN_SYSTEM.md` §3.2; GPU-safe properties only, all motion neutralized
  under reduced-motion. Scoped to the landing — not for app UI.

### Re-audit remediation

A meta-audit of the audit-remediation changeset surfaced a functional
regression and several correctness gaps that silently negated their own
fixes. These are now fixed, each with a regression test.

- **SSE session lock no longer leaks on normal completion.** The `/ask/stream`
  handler acquired `session_processing_lock(session_id)` but only released it
  on the client-disconnect path; a normally-completing stream left the lock
  held in its 1h-TTL cache, so the session returned `409 Busy` for up to an
  hour. The lock is now released on the normal-completion branch with a
  `finalized` guard so the disconnect and normal paths can't both
  release/persist. (`app/api/routes/chat.py`)
- **Compile-lock eviction race closed.** `_get_compile_lock` could hand out a
  lock and then have it evicted by a concurrent caller (the cap evicted
  *unheld-looking* entries), letting two `_compile_prompt_locked` run for one
  connection. Eviction now tracks an in-flight refcount and never evicts a
  recently-handed-out lock; the bounded cap is preserved.
  (`app/services/agent_learning_service.py`)
- **Binary-skip re-queue is no longer dropped (R3-7).** `state.failed_doc_paths`
  was reassigned (not unioned) late in the run, dropping the binary-skipped
  paths appended earlier; they are now unioned, and binary skips are no longer
  marked processed. (`app/knowledge/pipeline_runner.py`)
- **Stale "suspicious" workflow flag cleared (R5-3).** The result gate set
  `_wf_suspicious[wf_id]` on an over-budget result but never cleared it on a
  later good result, so a subsequent valid query stayed flagged. The flag is
  now popped when the current result is acceptable. (`app/agents/orchestrator.py`)
- **Validation learning credit is idempotent.** A successful answer credited
  exposed learnings, and a following thumbs-up credited them again
  (`apply_learning` is not idempotent), double-bumping `times_applied`; credit
  is now keyed per `message_id` and skipped for results flagged
  `suspicious_result`. (`app/api/routes/chat.py`)
- **Shared SSH tunnels are ref-counted.** Tearing down a tunnel keyed by
  transport identity closed a tunnel still in use by a sibling connection, and
  `delete()` never evicted the connector pool. Tunnels are now ref-counted
  (only torn down at zero refs, unless forced), `delete()` reuses
  `_evict_runtime_caches`, and a metadata-only update with unchanged transport
  identity preserves the tunnel. (`app/connectors/ssh_tunnel.py`,
  `app/services/connection_service.py`)
- **Postgres query timeout no longer poisons the pool.** `asyncio.wait_for`
  cancels mid-cursor; the connection could return to the asyncpg pool in an
  aborted state. On timeout/cancel the connection is now `terminate()`d so the
  pool discards it. (`app/connectors/postgres.py`)
- **Recent-learnings ranking fixed.** `context_loader` fetched the top 15 by
  confidence and *then* sorted by `priority_score`, so high-priority rows past
  the first 15 never surfaced. It now fetches an uncapped pool, sorts by
  `priority_score`, then slices the display count. (`app/agents/context_loader.py`)
- **`process_data` passthrough on the unified path (R5-8).** `_handle_process_data`
  defaulted a missing operation to `""` (→ `ValueError`) while the stage
  executor defaulted to `passthrough`; it now defaults to `passthrough` and
  the tool enum lists it. (`app/agents/tool_dispatcher.py`,
  `app/agents/tools/orchestrator_tools.py`)
- **`completed_partial` indexing is surfaced.** `db_index_service.get_status()`
  now returns `is_partial`, and the connection UI shows an `IDX*` badge plus a
  warning toast so a partial index isn't mistaken for a complete one.
  (`app/services/db_index_service.py`, `frontend/.../ConnectionSelector.tsx`)
- **Reused tables recompute `is_active` from fresh samples.** Incremental reuse
  cloned a possibly-stale `is_active`; it is now recomputed from the fresh
  sample / row count (preserving the prior value only when sampling failed),
  while the LLM analysis is preserved. (`app/knowledge/db_index_pipeline.py`)
- **Code-index incremental correctness (R3-3 / R3-4).** A partial AST parse
  failure no longer purges the failed file's existing graph symbols
  (per-file parse outcome is tracked; failed files are excluded from the merge
  purge set), and a transient-diff fallback to a full re-list now recovers
  deletions by diffing known doc paths against the current tree instead of
  silently leaving `deleted=[]`. `get_head_sha()` in the staleness check also
  runs via `to_thread` instead of blocking the loop.
  (`app/knowledge/pipeline_runner.py`, `app/core/orchestrator.py`)
- **Config hardening.** `SSH_HOST_KEY_POLICY` rejects unknown values
  (`disabled | tofu | strict`), `ORCHESTRATOR_MAX_RESULT_CORRECTIONS` must be
  `>= 0`, and `.env.example` documents the correct SSH policy values. Note:
  `QUERY_EMPTY_RESULT_RETRY` now defaults to `True` (an empty result is treated
  as suspicious and retried once within the correction budget). (`app/config.py`,
  `backend/.env.example`)
- **`cleanup_idle()` is called once.** The shared tunnel manager's idle sweep
  ran once per connector module aliasing it; `main.py` now invokes it a single
  time. (`app/main.py`)
- **Session-note conflict rules aligned with learnings (R4-5).** Note
  reconciliation now uses the strict `>` tie rule and same-polarity conflict
  detection used by learnings, so a verified incumbent can't leave a new
  contradicting note active.

### Indexing integrity

- **Incremental code-graph runs no longer wipe the graph.**
  `CodeGraphService.save()` does a full project-wide delete+reinsert; on an
  incremental run only changed files are parsed, so the graph collapsed to
  that subset and corrupted M5 lineage / M6 clustering for unchanged files.
  Added `save_incremental()` / `_merge_graphs()` that preserve unchanged
  files, replace changed ones, and drop deleted ones; the pipeline runner
  calls it on incremental runs and rehydrates the merged graph for M5/M6.
- **Partial doc-generation failures no longer leave permanent KB holes.**
  Failed paths are persisted (`project_cache.failed_doc_paths_json`, migration
  `68aa15e554e2`) and re-queued into `changed_files` on the next index run,
  then cleared once they succeed.
- **Binary-skipped docs are retried instead of silently lost (R3-7).** A doc
  the `_is_binary_content` heuristic flags is now appended to
  `failed_doc_paths` (and a failure to persist that queue logs at `warning`,
  not `debug`), so a false-positive gets one more attempt on the next run
  instead of being dropped until a forced full re-index.
- **Schema-qualified BM25 doc IDs (R2-6).** The schema-retriever keyed BM25
  docs by the bare lowercased table name, so two same-named tables in
  different schemas (`public.users` / `analytics.users`) collided and one
  became unsearchable. IDs are now `{schema}.{table}`; `metadata["table_name"]`
  stays the bare name for downstream consumers.
- **Worker DB-index path parity (R2-6).** The ARQ `run_db_index` route now
  regenerates the project overview, runs data probes, and surfaces the
  `PARTIAL` evidence status — previously only the in-process fallback did, so
  Redis-backed deployments silently diverged. Index-completion logging also
  reads the returned `tables` key (the old `tables_indexed` never existed and
  always logged `None`).

### Learning / memory lifecycle

- **Compiled-prompt cache invalidation on dedup paths.** Confidence/confirm
  bumps on the exact-hash and fuzzy-dedup paths now invalidate the
  `AgentLearningSummary` cache (previously only new inserts did), so prompt
  ranking no longer served stale order.
- **`times_applied` is live again.** A thumbs-up now credits the learnings
  exposed for that answer as applied (symmetric with the V4 thumbs-down
  contradiction), restoring the ranking and slower-decay signals that had
  degraded to confidence-only because `apply_learning` had no caller.
- **Polarity-aware conflict resolution.** `lessons_contradict()` (negation
  parity + substantive content overlap) runs *before* the fuzzy merge so
  opposite-polarity lessons aren't merged; ties deactivate the older lesson
  and an outranked new lesson is stored inactive so two contradictory lessons
  never both feed prompts.
- **Decay/TTL run on an independent schedule.** A dedicated
  `_maintenance_loop` (`MAINTENANCE_INTERVAL_HOURS`, default 24) runs learning
  + session-note decay and insight TTL/decay regardless of whether backups are
  enabled; session-note decay also runs at startup now.
- **Session-note contradiction reconciliation (R4-6).** `create_note()` now
  runs `_reconcile_contradictions`, reusing the learning-side
  `lessons_contradict` heuristic to penalize (or retire, when the new note is
  verified/stronger) an existing active note that contradicts a new one for
  the same subject+category, so the agent prompt can't carry both sides.
- **Tighter table-scoped note filtering (R4-6).** `get_notes_for_context`
  matches table names on word boundaries (`\btable\b`) instead of a naive
  substring search, so "users" no longer pulls in notes about "power_users".
- **Bounded compile-lock map (R4-6).** The per-connection `_COMPILE_LOCKS`
  dict was unbounded and leaked one `asyncio.Lock` per connection touched over
  a process's lifetime. It's now an `OrderedDict` capped at 512 that evicts the
  oldest *unheld* lock (a held lock is never evicted, so in-flight critical
  sections are safe).

### Retrieval

- **Unified hybrid retrieval.** The orchestrator's pre-loaded knowledge now
  uses the shared BM25⊕Chroma+RRF path (bounded by the previously-dead
  `HYBRID_K`) instead of a Chroma-only lookup. Low-relevance dense hits are
  filtered by `RAG_RELEVANCE_THRESHOLD` before fusion.

### Orchestrator / pipeline

- **Raised the "20" caps.** `MAX_ORCHESTRATOR_ITERATIONS` corrected from 20 to
  the documented 100 (the wall-clock timeout already bounds requests); the
  LLM result preview is no longer hardcoded to 20 rows and reads
  `LLM_RESULT_PREVIEW_ROWS` (default raised 20 → 50).
- **Case-insensitive expected-column validation** removes spurious "missing
  column" stage failures from quoted/lowercased identifiers.
- **Router multi-source signal is acted on.** `needs_multiple_data_sources`
  now also routes to the multi-stage pipeline.
- **Partial data surfaced on `stage_failed`.** The last successful stage's
  query/results are attached and the number of completed stages is noted,
  instead of discarding all progress.
- **`process_data` defaults to `passthrough` (R5-8).** When no operation is
  given the stage executor no longer silently coerces to `filter_data` (which
  could drop rows against intent); it passes data through unchanged. The
  orchestrator's `LLMError` retry check also reads the correct `is_retryable`
  attribute (was the non-existent `retryable`, so retryable LLM errors were
  never retried).
- **`connection_string` + `ssh_host` footgun documented (R1-7).** Supplying a
  raw `connection_string` bypasses SSH tunneling; the combination now warns so
  operators don't assume a tunnel is in effect.

### Knowledge freshness

- `get_head_sha()` no longer blocks the event loop (run via `to_thread`), and
  `count_commits_ahead()`'s `-1` error sentinel no longer surfaces as
  "-1 commit(s) behind".

## [1.13.1] - 2026-06-01

### CI/Deploy Restoration & Toolchain Pinning

Restores a green CI pipeline (and therefore the gated Heroku deploy, which
only runs on `workflow_run` success). CI had been red since early May: the
unpinned dev tooling (`ruff>=0.8.0`, `mypy>=1.13.0`) silently drifted to
newer releases that reformat code and add stricter type rules, so the
`Format check` step failed on commits that never touched the affected files,
and the downstream `Type check`/tests never even ran (fail-fast). Because
`deploy.yml` is triggered by CI success, every Heroku release was skipped.

- **Pinned linters/type-checkers to exact versions** (`ruff==0.15.15`,
  `mypy==2.1.0`) so formatter output and type rules can no longer drift
  between unrelated commits. Bumps are now deliberate.
  (`backend/pyproject.toml`)
- **Reformatted 16 drifted files** with the pinned `ruff` so
  `ruff format --check` passes. Purely cosmetic (line collapsing within the
  100-char limit). (`app/agents/{orchestrator,sql_agent,knowledge_agent}.py`,
  `app/knowledge/{bm25_index,code_db_sync_pipeline,code_graph,graph_db_bridge,hybrid_retriever}.py`,
  `app/models/code_graph.py`, `app/services/code_graph_service.py`, and tests)
- **Resolved 24 `mypy` errors** surfaced by the newer type checker:
  - Fixed a **real runtime bug**: `GET /investigate/{id}` referenced
    `DataInvestigation.current_step`, a column that does not exist, which
    would raise `AttributeError` on every call. The response now mirrors the
    backing `phase` field. (`app/api/routes/data_investigations.py`)
  - Supplied the missing value type-arg on `TTLCache[...]` annotations
    (`app/core/cache.py`, `app/agents/{sql_agent,knowledge_agent}.py`).
  - Switched `Model.__table__.update()` to the typed `update(Model)`
    construct (`app/services/code_graph_service.py`).
  - Added the established `# type: ignore[attr-defined]` for SQLAlchemy
    `Result.rowcount` in the two services that lacked it; disambiguated
    reused loop variables; narrowed dynamic tree-sitter node/grammar types;
    removed three now-unused `# type: ignore` comments.
- **Made the `pg_dump` backup test hermetic.** `test_pg_dump_failure`
  patched `subprocess.run`, but the code pipes `pg_dump` into `gzip` via
  `subprocess.Popen`, so the patch was a no-op and the test only passed when
  a `pg_dump` binary happened to be installed (it errored otherwise). It now
  patches `subprocess.Popen` and is deterministic.
  (`backend/tests/unit/test_backup_manager_extended.py`)
- **Bumped GitHub Actions to their Node 24-native majors**
  (`checkout@v5`, `setup-python@v6`, `setup-node@v6`, `cache@v5`,
  `upload-artifact@v7`) ahead of the June 2 2026 Node 20 deprecation.
  (`.github/workflows/ci.yml`, `.github/workflows/deploy.yml`)
- **Stabilized flaky `RulesManager` frontend tests.** The `Save` button is
  rendered inside a `FormModal` gated on `editingId`; under CI load the
  default real-timer `userEvent` typing interleaved with the modal's focus
  effects and intermittently closed the editor mid-test. Switched the
  interactive tests to the recommended `userEvent.setup({ delay: null })`
  pattern so interactions flush synchronously inside `act()`.
  (`frontend/src/__tests__/components/RulesManager.test.tsx`)

Full suite remains green (3,178 backend unit + 470 backend integration +
400 frontend); combined backend coverage 73%.

## [1.13.0] - 2026-05-19

### Vision Invariants & Correctness Restoration

This release closes four vision invariant violations and six critical
correctness bugs identified during the post-1.12.x cross-subsystem audit.
Every change is paired with focused unit tests; full suite remains green
(3,648 backend / 400 frontend, up from 3,599 / 400 baseline). The release
is single-feature in spirit: it makes the system actually behave the way
vision.md, SYSTEM_ARCHITECTURE.md, and the README have been claiming it
behaves.

### Vision invariants restored

- **V1 — Per-connection learning isolation by default.** A lesson learned
  on connection A is no longer silently injected into prompts for
  connection B. `AgentLearningService.compile_prompt()` now gates
  `_get_cross_connection_learnings()` and `promote_global_patterns()`
  behind the new `CROSS_CONNECTION_LEARNINGS_ENABLED` flag (default
  `False`). The old behavior, where two unrelated databases in the same
  project could poison each other's learnings, is now opt-in for
  homogeneous-schema customers. (`backend/app/services/agent_learning_service.py`,
  `backend/app/config.py`, `backend/.env.example`,
  `backend/tests/unit/test_agent_learning_service.py::TestCompilePromptCrossConnection`)
- **V2 — Continuous learning on every outcome, not just every retry.** The
  `len(attempts) < 2` gate that suppressed learning extraction on
  first-shot successes and first-shot failures is removed from both
  `SQLAgent._extract_learnings` and `ToolExecutor._extract_learnings`. The
  `LearningAnalyzer` cooldown is reduced from 1 h to 5 min, a lightweight
  heuristic `_extract_first_shot_success_signal` captures
  "what worked the first time" patterns (e.g., soft-delete filters, key
  joins), and lesson persistence is unified through `_persist_lessons`.
  The system now learns from every attempt, not only from messy ones.
  (`backend/app/agents/sql_agent.py`, `backend/app/core/tool_executor.py`,
  `backend/app/knowledge/learning_analyzer.py`,
  `backend/tests/unit/test_learning_analyzer_extended.py`,
  `backend/tests/unit/test_sql_agent.py`)
- **V3 — Staleness warning threaded through the complex pipeline.** The
  freshness banner used to die at the orchestrator boundary: planner LLM
  calls and stage-executor sub-agents never saw it. Both
  `AdaptivePlanner._llm_plan` / `replan` and `StageExecutor.execute` now
  accept a `staleness_warning` argument and prepend it to their own
  system / stage prompts, so every LLM call in the complex pipeline —
  initial plan, re-plan, every stage, final synthesis — sees the
  freshness block, not just `_run_tool_loop`. (`backend/app/agents/orchestrator.py`,
  `backend/app/agents/adaptive_planner.py`,
  `backend/app/agents/stage_executor.py`,
  `backend/tests/unit/test_adaptive_planner_staleness.py`,
  `backend/tests/unit/test_stage_executor.py::TestStalenessInjection`)
- **V4 — Negative feedback overrides prior learnings.** Assistant
  responses now record which learnings were exposed in their system
  prompt via `AgentResponse.exposed_learning_ids`, the chat route writes
  the list into message metadata on both the synchronous and SSE paths,
  and the `/feedback` endpoint reads it back. On a thumbs-down, the new
  helper `contradict_exposed_learnings_on_negative_feedback` calls
  `contradict_learning(...)` on each ID (capped to avoid cascades), so
  the very next turn no longer trusts the lessons that produced the bad
  answer. (`backend/app/agents/orchestrator.py`,
  `backend/app/core/agent.py`, `backend/app/api/routes/chat.py`,
  `backend/tests/unit/test_negative_feedback_contradiction.py`)

### Critical correctness fixes

- **C1 — Git rename handling.** `GitTracker.get_changed_files` switched
  from `R=True` to `M=True` on `repo.commit(...).diff()` so renames are
  detected with the correct `--find-renames` semantics; old paths are
  classified as `deleted` and new paths as `changed`, fixing a class of
  silent drift between the indexed graph and the working tree.
  (`backend/app/knowledge/git_tracker.py`,
  `backend/tests/unit/test_git_tracker.py`)
- **C2 — `generate_docs` resilience.** Per-doc LLM failures used to
  abort the indexing pipeline. `pipeline_runner.generate_docs` now uses
  `asyncio.gather(..., return_exceptions=True)` with per-doc retry, and
  only fails the whole step when the failure ratio exceeds the new
  `GENERATE_DOCS_MAX_FAILURE_RATIO` setting (default `0.3`). One bad
  file no longer takes the whole index down. (`backend/app/knowledge/pipeline_runner.py`,
  `backend/app/config.py`, `backend/.env.example`,
  `backend/tests/unit/test_generate_docs_resilience.py`)
- **C3 — Chroma failure policy.** The vector-store health check used to
  treat "Chroma collection is empty" and "Chroma is unreachable"
  identically, causing partial re-indexes on transient network blips.
  The check now distinguishes the two: an empty-but-reachable collection
  forces a full re-index, while an unreachable Chroma warns and
  preserves the previous `last_sha` so the next pipeline run resumes
  cleanly when the service comes back. (`backend/app/knowledge/pipeline_runner.py`,
  `backend/tests/unit/test_pipeline_chroma_failure_policy.py`)
- **C4 — `DataGate.fail()` path.** Out-of-range percentages and dates
  were classified as warnings, so plainly impossible numbers reached the
  final synthesis. `_check_value_ranges` now calls `outcome.fail()` on
  hard violations when `DATA_GATE_HARD_CHECKS_ENABLED` (default `True`)
  is on, blocking obviously wrong results before they're rendered.
  (`backend/app/agents/data_gate.py`, `backend/app/config.py`,
  `backend/.env.example`, `backend/tests/unit/test_data_gate.py`)
- **C5 — Read-only `get_agent_learnings`.** Loading learnings for a
  prompt used to mutate `times_applied`, conflating "the LLM saw it"
  with "the LLM used it." A new `times_exposed` column (Alembic
  migration `f0a1b2c3d4e5_add_times_exposed_to_agent_learning`) tracks
  exposure separately, `SQLAgent._track_exposed_learnings` calls the new
  `expose_learning` service method, and the exposed IDs are stashed into
  `ctx.extra["exposed_learning_ids"]` for V4 to pick up. `times_applied`
  is now reserved for confirmed application by the learning analyzer.
  (`backend/app/models/agent_learning.py`,
  `backend/app/services/agent_learning_service.py`,
  `backend/app/agents/sql_agent.py`,
  `backend/app/alembic/versions/f0a1b2c3d4e5_add_times_exposed_to_agent_learning.py`)
- **C6 — Insight expiry + decay actually run.** `InsightRecord.expires_at`
  and the `decay_stale_insights` job existed but nothing called them.
  The new `_periodic_insight_maintenance` task runs on every backup-cron
  tick (~24 h) and once on startup, calling `expire_old_insights` and
  `decay_stale_insights`. Insight TTL+confirmation semantics now
  actually happen. (`backend/app/main.py`,
  `backend/tests/unit/test_periodic_insight_maintenance.py`)

### Config additions

| Setting | Default | Purpose |
|---|---|---|
| `CROSS_CONNECTION_LEARNINGS_ENABLED` | `False` | Opt-in for cross-connection learning transfer + global pattern promotion (V1). |
| `GENERATE_DOCS_MAX_FAILURE_RATIO` | `0.3` | Per-doc LLM failure ratio at which `generate_docs` aborts (C2). |
| `DATA_GATE_HARD_CHECKS_ENABLED` | `True` | When true, out-of-range percent/date checks call `outcome.fail()` instead of `warn()` (C4). |

### Schema

- `agent_learnings.times_exposed INTEGER NOT NULL DEFAULT 0` — added via
  Alembic revision `f0a1b2c3d4e5`.

### Tests

- **Backend**: 3,648 passing (up from 3,599 baseline). 49 new tests added
  across `test_adaptive_planner_staleness.py`,
  `test_stage_executor.py::TestStalenessInjection`,
  `test_negative_feedback_contradiction.py`,
  `test_generate_docs_resilience.py`,
  `test_pipeline_chroma_failure_policy.py`, `test_data_gate.py`,
  `test_periodic_insight_maintenance.py`, plus updates to
  `test_agent_learning_service.py`, `test_sql_agent.py`,
  `test_learning_analyzer_extended.py`, `test_git_tracker.py`,
  `test_orchestrator.py`.
- **Frontend**: 400 passing (unchanged — release is backend-only).

## [1.12.3] - 2026-05-18

### Changed — Documentation actualization (no code, no schema, no flag flips)

A docs-only pass that closes every doc-vs-code gap surfaced during the
post-1.12.2 Heroku audit, plus consolidates the M1-M6 follow-ups into the
strategic backlog so they stop living only inside the rollout playbook.

**Doc-vs-code accuracy fixes**

- **`docs/SYSTEM_ARCHITECTURE.md` §2.4** rewritten — the old narrative
  pointed at `app/agents/intent_classifier.py::classify_intent()` and
  `prompts/orchestrator_prompt.py::build_classification_prompt()`, none of
  which exist. Routing now goes through the unified LLM router in
  `backend/app/agents/router.py` (`_build_router_prompt()`,
  `route_request()`, `RouteResult` dataclass with `route` + `complexity`
  in a single call). Section reflects the actual route list (`direct` /
  `query` / `knowledge` / `mcp` / `explore`) and complexity tag.
- **`ARCHITECTURE.md` Knowledge Indexing Flow** reordered to match
  `pipeline_runner.py`: `ast_parse` and `graph_build` (M1+M2) now precede
  `analyze_files` / EntityExtractor instead of being listed after. Added
  `record_index` final step, the `CodeGraphService.load_graph()`
  rehydration path that fires on M5/M6 resume, and the
  `services/indexing_artifacts.py` cleanup contract on project/connection
  delete.
- **`ARCHITECTURE.md` module table** — extended the `knowledge/` and
  `services/` rows with the modules that shipped during M1-M6
  (`pipeline_runner.py`, `db_index_pipeline.py`, `ast_parser.py`,
  `code_graph.py`, `bm25_index.py`, `hybrid_retriever.py`,
  `schema_retriever.py`, `code_db_sync_analyzer.py`,
  `code_graph_service.py`, `knowledge_freshness_service.py`,
  `indexing_artifacts.py`).
- **`docs/ROLLOUT_M1_M6.md` §2.1** — replaced an invalid + unsafe SQL
  smoke command (`xargs -I{} psql {} -c "… COUNT(*) FROM a, COUNT(*) FROM
  b …"`, which both leaked `DATABASE_URL` into `ps` and was malformed
  SQL) with `heroku pg:psql -a checkmydata-api -c "SELECT (SELECT
  COUNT(*) FROM …) …"` using subqueries.
- **`docs/ROLLOUT_M1_M6.md` §2.5** — renamed prose `has_clusters` →
  `has_code_clusters` to match the actual identifier in
  `sql_agent.py` / `sql_prompt.py` / `sql_tools.py`.
- **`docs/ROLLOUT_M1_M6.md` §4.2** — converted the brittle line-anchored
  cleanup-PR table (`pipeline_runner.py:406`, `sql_agent.py:1887`, …) to
  stable `grep -n "<predicate>"` markers so the inventory survives normal
  line drift.
- **`docs/MASTER_TEST_PLAN.md`** — fixed `POST /api/chat/stream` →
  `POST /api/chat/ask/stream` (the actual route in
  `backend/app/api/routes/chat.py`).
- **`README.md`** — `LEARNING_ANALYZER_MODE` default `hybrid` →
  `llm_first` (matches `backend/app/config.py:225`); test count `3,309
  total` → `3,999 total (3,129 backend unit + 470 backend integration +
  400 frontend)` (verified via `pytest --collect-only`); added the
  `make rollout-check` row to the Development Commands table; added a
  paragraph each on `indexing_artifacts.py`, the `staleness_warning`
  injection, and the `graph_callers` lineage rendering in the M1-M6
  summary section.
- **`CHANGELOG.md` 1.x historical entry** — corrected
  `learning_analyzer_mode` default note from `"hybrid"` to `"llm_first"`
  for consistency with code.

**New documentation (shipped behavior that previously had no docs)**

- **`docs/SYSTEM_ARCHITECTURE.md` §2.6.1 — Knowledge Freshness Warning
  Injection** — describes how `KnowledgeFreshnessService.check_staleness()`
  feeds a `KNOWLEDGE FRESHNESS WARNINGS` block into both the simple
  tool-calling loop and the multi-stage pipeline orchestrator messages,
  with the code-graph-conditional behavior gated by
  `settings.code_graph_enabled`.

**Backlog consolidation (BACKLOG.md, ROADMAP.md)**

- **`BACKLOG.md` Sprint 8 — M1-M6 rollout completion** (P0, blocked by
  2-week per-flag soak): seven tasks covering the five default flips and
  the post-soak cleanup PR (flag-gate removal + prompt-builder kwarg
  removal), with an explicit non-removal list (preserve
  `_dense_only_search`, ABC stubs, per-request flag overrides).
- **`BACKLOG.md` Sprint 9 — Test coverage gaps** (P2): eight tasks
  covering the full-pipeline E2E with a real fixture repo, incremental
  indexing, binary-file filtering, hybrid-retrieval relevance smoke,
  `KnowledgeDocs` / `WorkflowProgress` component tests, a11y matrix
  execution + fixes, and the 72% → 80% coverage threshold flip.
- **`BACKLOG.md` Sprint 10 — Documented "for now" debts** (P2/P3): seven
  tasks covering the planner-LLM table-routing replacement, optional
  Chroma extension for `SchemaRetriever`, incremental per-file
  code-graph updates, multi-language receiver-type resolution,
  multi-repo cross-repo code graph, and the
  `query_empty_result_retry` / `data_gate_llm_semantics` opt-in flags.
- **`ROADMAP.md`** — new "Architectural Debt & Rollout-Gated Cleanups"
  subsection pointing at the rollout playbook and Sprints 8/9/10 so a
  casual roadmap reader finds the M1-M6 story.

**Heroku audit snapshot (informational, no action)**

- Release **v129** (`b13f530`), web dyno up 10h+, `/api/health` = 200.
- 38h of production logs (1500 lines): **0** app-level WARNING / ERROR /
  CRITICAL / exception lines from `app[web.1]`.
- Router warnings limited to expected SSE client disconnects (`H27`) on
  `/api/workflows/events`; 1 × `H18` over 38h (single 1133s SSE backend
  interruption — not a defect).
- No production fix needed; documentation was the only out-of-sync piece.

### Notes

- **No** source edits under `backend/app/**` or `frontend/src/**`.
- **No** Alembic migrations, **no** schema changes.
- **No** `heroku config:set`, **no** flag flips, **no** dyno restart.
- The M1-M6 feature flags still default to `False` per [docs/ROLLOUT_M1_M6.md](docs/ROLLOUT_M1_M6.md); the operator drives the rollout (see Sprint 8).

## [1.12.2] - 2026-05-17

### Added — M1-M6 rollout playbook

Closes the final M1-M6 plan item (`rollout`). Every milestone has shipped
to production (v129, commit `b13f530`); all five feature flags still
default to `False`. This release ships the operator-facing artifacts to
safely flip them.

- **`docs/ROLLOUT_M1_M6.md`** — per-flag canary criteria, smoke tests,
  daily soak metrics with healthy/alarm bands, rollback commands, and a
  precise file:line inventory of the legacy branches the post-soak
  cleanup PR will delete (plus an explicit "do not delete" list for the
  load-bearing fallbacks like `_dense_only_search` and the
  `relevance_score` safety net).
- **`make rollout-check`** — one-command production health snapshot
  (flag state, dyno state, `/api/health`, and `code_graph_*` counters
  via JSON `/api/metrics`). Accepts `ADMIN_TOKEN` and `HEROKU_APP`
  overrides for staging.
- **README** — links to the playbook from the M1-M6 feature section.

The rollout itself (`code_graph_enabled` → `hybrid_retrieval_enabled` →
`schema_retrieval_enabled` → `lineage_enabled` → `clustering_enabled`,
each with a 2-week soak) is the operator's job from here. The status
table at the bottom of `ROLLOUT_M1_M6.md` is the canonical record.

## [1.12.1] - 2026-05-15

### Fixed — M1–M6 integration audit

Concrete bugs + wiring gaps surfaced by an end-to-end audit of the
M1–M6 code-intelligence pipeline against the consumer-facing surfaces
(orchestrator, SQL agent, knowledge agent, CodeDbSyncAnalyzer). Each
flag now flips cleanly to `True` without leaking artifacts or silently
serving stale data.

- **Broken `get_settings` import** in `db_index_pipeline.py` schema-embed
  step would have silently aborted M4 the moment `schema_retrieval_enabled`
  flipped to `True`. Replaced with the canonical `settings` singleton.
- **Orphan artifact lifecycle**: `ProjectService.delete`,
  `ConnectionService.delete`, and `DbIndexService.delete_all` now invoke a
  new `app/services/indexing_artifacts.py` helper to wipe the BM25 `.pkl`
  snapshots (code corpus + schema) and the ChromaDB collection that used to
  outlive their parent Postgres rows.
- **Checkpoint integrity**: `bm25_build` and `graph_clustering` now only
  call `complete_step` on actual success. A failed step no longer fools a
  later resume into thinking the artifact is fresh.
- **Code graph rehydration on resume**: when `ast_parse` collects no files
  (incremental run) or `graph_build` raises, `state.code_graph` was `None`
  and M5/M6 silently skipped. `CodeGraphService.load_graph` now reconstructs
  the in-memory `CodeGraph` from persisted rows so lineage + clustering can
  still run from existing data.
- **Staleness warning now reaches the LLM**: the orchestrator's unified
  tool loop appends a `KNOWLEDGE FRESHNESS WARNINGS` section to the system
  prompt, and the complex pipeline path now computes the same signal
  instead of passing `None`.
- **`graph_callers` rendered in `KnowledgeAgent`**: `_format_entity_detail`
  surfaces the M5 lineage block (caller name / file / endpoint kind / op
  kind / confidence) when `lineage_enabled=True`.
- **Prompts taught the new capabilities** so the model actually uses them:
  - `sql_prompt.py` documents question-aware ranking (M4), the
    `Lineage (top callers)` block (M5), and the `get_tables_in_cluster`
    tool (M6).
  - `knowledge_prompt.py` explains hybrid retrieval (BM25 ⊕ vectors fused
    via RRF) and the entity lineage section.
  - `code_db_sync_analyzer.py` system prompt instructs the LLM to derive
    `required_filters` / `column_value_mappings` from the new "Code
    callers" section.
  - `get_query_context` tool description now describes question-aware
    table ranking and the inline lineage block.
- **`MetricsCollector.snapshot_counters(prefix=...)`** + JSON `/api/metrics`
  now exposes `code_graph_*` counters without scraping Prometheus.
- **Tests**: 6 new integration assertions in `test_indexing_e2e.py` cover
  prompt rendering, entity-detail lineage, code-graph rehydrate, cleanup
  idempotency, and metrics prefix filtering. Suite total: 3,309.

## [1.12.0] - 2026-05-11

### Added — In-house code intelligence pipeline (M1–M6)

A GitNexus-inspired layer that augments (does not replace) our existing 5-pass
ORM/SQL pipeline. All milestones ship behind feature flags and degrade
gracefully to legacy behavior when disabled.

- **M1 — AST parser**: `app/knowledge/ast_parser.py` wraps `tree-sitter` +
  `tree-sitter-language-pack` to extract `Symbol` / `ImportRef` / `CallSite` /
  `ParsedFile` records for Python, JS/TS, Go, Java, Ruby, PHP, C#. File-size
  guard, binary/minified detection, parse-error ratio threshold, async
  semaphore in the pipeline. Flag: `code_graph_enabled`.
- **M2 — Code knowledge graph**: `app/knowledge/code_graph.py` two-pass
  builder produces a NetworkX `CodeGraph` (CALLS/IMPORTS/EXTENDS edges with
  confidence scores). Persisted via `app/services/code_graph_service.py` to
  new `code_graph_symbols` + `code_graph_edges` tables (Alembic
  `d8e9f0a1b2c3`).
- **M3 — Hybrid retrieval**: `app/knowledge/bm25_index.py` (rank_bm25 with
  code-aware tokenizer + atomic snapshots on disk) and
  `app/knowledge/hybrid_retriever.py` (BM25 ⊕ Chroma fused with Reciprocal
  Rank Fusion, soft timeouts, graceful single-leg degradation).
  `KnowledgeAgent._handle_search_knowledge` now uses the hybrid path when
  `hybrid_retrieval_enabled=true`. Flag: `hybrid_retrieval_enabled`.
- **M4 — Question-aware table resolution**:
  `app/knowledge/schema_retriever.py` builds a per-connection BM25 snapshot of
  LLM-enriched schema docs. `SQLAgent._build_query_context` unions retrieved
  tables with the legacy `relevance_score >= 2` safety net, bounded by
  `sql_agent_max_context_tables`. Flag: `schema_retrieval_enabled`.
- **M5 — Code→DB lineage**: `app/knowledge/graph_db_bridge.py` walks the code
  graph outward from each entity, classifies callers as
  `http`/`cli`/`migration`/`service` and ops as `read`/`write`, decays
  confidence with depth, and writes the top-N refs onto
  `EntityInfo.graph_callers`. Consumed by `CodeDbSyncAnalyzer` and rendered
  by `SQLAgent._format_table_context`. Flag: `lineage_enabled`.
- **M6 — Functional clustering**: `app/knowledge/code_clustering.py` runs
  Louvain community detection on the weighted CALLS+IMPORTS graph,
  optionally LLM-labels clusters in batches of 10, and persists to a new
  `code_clusters` table (Alembic `e9f0a1b2c3d4`). SQL agent exposes a new
  `get_tables_in_cluster` tool. Flags: `clustering_enabled`,
  `cluster_llm_label_enabled`.
- **Observability**: `KnowledgeFreshnessService` now surfaces a
  `code_graph_symbol_count` signal (warns when the graph is empty).
  `MetricsCollector` grew a generic `inc()` / `add()` API; new counters:
  `code_graph_symbols_total`, `code_graph_edges_total`,
  `code_graph_lineage_refs_total`, `code_graph_clusters_total`,
  `code_graph_builds_total`. Visible via `/api/metrics` and
  `/api/metrics/prometheus`.

### Added (files)
- `backend/app/knowledge/ast_parser.py`, `code_graph.py`, `bm25_index.py`,
  `hybrid_retriever.py`, `schema_retriever.py`, `graph_db_bridge.py`,
  `code_clustering.py`.
- `backend/app/models/code_graph.py` (extended with `CodeCluster`).
- `backend/app/services/code_graph_service.py` (extended with cluster ops).
- Alembic migrations `d8e9f0a1b2c3_add_code_graph_tables.py`,
  `e9f0a1b2c3d4_add_code_clusters_table.py`.
- Tests: `tests/unit/test_ast_parser.py`, `test_code_graph.py`,
  `test_bm25_index.py`, `test_hybrid_retriever.py`, `test_schema_retriever.py`,
  `test_graph_db_bridge.py`, `test_code_clustering.py`,
  `test_entity_info_graph_callers.py`; integration:
  `tests/integration/test_code_graph_service.py`,
  `test_schema_retriever_integration.py`,
  `test_graph_db_bridge_integration.py`, **`test_indexing_e2e.py`** (full
  M1→M6 chain).

### Changed
- `backend/pyproject.toml`: pinned `tree-sitter>=0.23.0,<0.24` +
  `tree-sitter-language-pack>=0.7.3,<1.0`, added `networkx`, `rank-bm25`.
- `backend/app/agents/knowledge_agent.py`: hybrid retrieval branch
  preserving the legacy "no relevant" / "no sufficiently relevant" message
  distinction.
- `backend/app/agents/sql_agent.py`: schema-retriever union, lineage
  formatting, cluster lookup tool wiring.
- `backend/app/agents/tools/sql_tools.py`: new
  `GET_TABLES_IN_CLUSTER_TOOL` (gated by `has_code_clusters`).
- `backend/app/knowledge/entity_extractor.py`: `EntityInfo.graph_callers`.
- `backend/app/knowledge/code_db_sync_pipeline.py`: caller groups in the
  code-context prompt.
- `backend/app/services/knowledge_freshness_service.py`: empty-graph signal.
- `backend/app/core/metrics.py`: generic `inc`/`add` API.
- `backend/.env.example` & `app/config.py`: new flags
  `code_graph_enabled`, `ast_parse_concurrency`, `ast_max_file_bytes`,
  `ast_parse_error_ratio`, `code_graph_max_symbols`,
  `code_graph_call_confidence_threshold`, `hybrid_retrieval_enabled`,
  `bm25_data_dir`, `hybrid_rrf_k`, `hybrid_min_score`, `hybrid_k`,
  `schema_retrieval_enabled`, `sql_agent_max_context_tables`,
  `lineage_enabled`, `lineage_max_depth`, `clustering_enabled`,
  `cluster_llm_label_enabled`.

### Notes
- All flags default `false` for a 2-week soak. Per-feature rollout planned;
  legacy paths will be deleted in a separate cleanup PR once the new
  pipeline holds in production.

## [1.11.0] - 2026-05-05

### Changed — AI-First Refactor: Infra & Deploy (T33–T40)
- **Multi-stage backend image (T33)**: `Dockerfile.backend` now builds deps in an isolated builder stage and ships them through a venv into a minimal runtime; added `HEALTHCHECK` against `/api/health`. `.do/app.yaml` aligned with DigitalOcean's `$PORT` convention (`http_port: 8080`) and the platform health-check schedule.
- **DB indexes (T34)**: Alembic `c7d8e9f0a1b2` adds `ix_connections_project_id` and `ix_projects_owner_id` to back the `list_by_project` / `get_accessible_projects` hot paths. SQLAlchemy models declare `index=True` for parity.
- **Config drift guard (T35)**: rewrote `backend/.env.example` to mirror every `Settings` field (commented when optional); added `TestEnvExampleSync` to fail CI if a new setting forgets a doc entry. `Settings._validate_production_secrets` now also rejects short JWTs (<32 chars), `DEBUG=true`, and `*` in `CORS_ORIGINS`. New `_validate_numeric_ranges` validator fences invalid percentages, learning-analyzer mode, and default LLM provider.
- **CI hardening (T36)**: `ci.yml` now caches HuggingFace / sentence-transformer downloads + pytest cache + Next.js build cache, runs unit and integration tests under a single `coverage append` flow, enforces a combined coverage gate (`--fail-under=40`), uploads the combined `coverage-combined.xml` as an artifact, and uses concurrency cancellation per ref.
- **Test gap closure (T37)**: added `frontend/src/__tests__/usePolling.test.tsx` (6 cases: interval, leading, disabled, max-duration cap, unmount cleanup, error swallowing) and `frontend/src/__tests__/pipeline-event-handlers.test.ts` (11 cases covering every SSE event type → state transition).
- **Regression sweep (T38)**: full backend (`3007 unit + 453 integration`) and frontend (`400 vitest`) suites green. Updated `test_edge_cases.py` and `test_routes_coverage.py` to grant admin via `monkeypatch.setattr(settings, "admin_emails", …)` for routes hardened in T01/T03.
- **Deploy (T39–T40)**: green release pushed to Heroku; production rollout guarded by combined CI coverage gate + container HEALTHCHECK.

### Added
- `backend/alembic/versions/c7d8e9f0a1b2_add_tenancy_hot_path_indexes.py`.
- `frontend/src/__tests__/usePolling.test.tsx`, `frontend/src/__tests__/pipeline-event-handlers.test.ts`.

## [1.10.0] - 2026-05-01

### Changed — AI-First Refactor (T01–T32)
- **Security & tenancy (P0)**: backup router admin/owner enforcement with 403 tests, project-scoped usage stats, SSE/workflow tenancy hardening, `project_service.update` mass-assignment whitelist, fixed `insight_feed` sample-size bug and `models` route OpenRouter fallback.
- **AI-first reasoning (P1)**: replaced heuristics with LLM-driven flows in `learning_analyzer`, `data_gate`, `stage_validator`, `suggestion_engine`, `default_rule_template`, `feedback_pipeline`, `orchestrator`, `tool_dispatcher`, `viz_agent`. Added structured `span_type` to all trace producers and consolidated chart rules into `app/viz/chart_rules.py`.
- **Performance (P2)**: parallelized sequential LLM/IO via `asyncio.gather`, eliminated N+1s (delete_stale_tables, list_projects roles, ClickHouse introspect), batched GeoIP/phone lookups, shared connector-per-batch in `batch_service`. Added `TTLCache` for `SESSION_LOCKS`, health state, SSH tunnels, and workflows. Replaced `SequenceMatcher` with embedding-based similarity (`text_similarity.semantic_similarity`/`semantic_best_match`). Moved bcrypt to `asyncio.to_thread`. Migrated `IndexingCheckpoint` from JSON-rewrite to append-only `indexing_checkpoint_step` / `indexing_checkpoint_doc` tables (Alembic `b6c7d8e9f0a1`).
- **Architecture (P3)**: split `chat.py` into `cost_estimation_service` + `chat_response_builder`, split `connections.py` into `connection_learnings`, split `data_validation.py` into `data_investigations`. Centralized magic numbers in `app/config.py`. Standardized Pydantic `response_model` (`OkResponse`, `OkWithIdResponse`, `AckWithCountResponse`). LLM adapters now classify errors via structured codes/types instead of substring matching.
- **Frontend (P4)**: split `lib/api.ts` (1794 lines) into `lib/api/{_client,types,auth,projects,connections,chat,workspace,analytics,index}.ts` while preserving the `@/lib/api` import surface. Extracted helpers from `ChatPanel` (`pipeline-event-handlers.ts`) and `ConnectionSelector` (`connection-form-helpers.ts`). Added unified `usePolling` hook with visibility-aware backoff and tightened `useGlobalEvents` reconnect lifecycle. Introduced zod (`lib/schemas/workflow-event.ts`) for runtime DTO validation. Design system pass: replaced raw palette classes with semantic tokens, added `--color-error-hover` and `--color-accent-strong`.

### Added
- `app/services/text_similarity.py` — embedding-first similarity helpers with `difflib` fallback.
- `app/services/cost_estimation_service.py`, `app/services/chat_response_builder.py` — extracted chat helpers.
- `app/api/schemas/common.py` — shared Pydantic response models.
- `app/api/routes/connection_learnings.py`, `app/api/routes/data_investigations.py` — split routers.
- `app/viz/chart_rules.py` — consolidated chart-validation rules.
- Backend Alembic `b6c7d8e9f0a1_add_append_only_checkpoint_tables`.
- Frontend `hooks/usePolling.ts`, `lib/schemas/workflow-event.ts`, `components/chat/pipeline-event-handlers.ts`, `components/connections/connection-form-helpers.ts`.

## [1.9.0] - 2026-04-13

### Changed
- **Orchestrator audit & improvement plan implementation** — completed the full multi-phase improvement program covering conversation handling, error handling, SQL planning, data/knowledge layer, observability, and long-term refactors.

#### Phase 3 — Error handling parity
- Centralized LLM retry/back-off via shared `llm_call_with_retry` helper.
- Stage-error normalization (`_stage_error_message`, `_classify_stage_error`); `StageResult` now carries `error_category` (`transient | configuration | data_missing | fatal`) and a `retryable` property.
- Pipeline `AgentResponse` now correctly populates `error` and supports a `degraded` synthesis status with `degraded_reason`.
- `LLMAllProvidersFailedError.is_retryable = False` (no infinite provider thrash).
- Parallel tool-call errors are typed (`tool_call:error` events with structured `error_type`).

#### Phase 4 — Planner/executor improvements
- Removed the legacy `QueryPlanner` class (`AdaptivePlanner` is now the sole planner).
- `_MAX_REPLANS` moved to `settings.max_pipeline_replans`.
- Replan history is threaded into `build_replan_prompt` so the LLM avoids repeating failed approaches.
- Repair context (`ContextEnricher.build_repair_context`) now includes attempt error type and longer query/error excerpts.
- Stage executor implements topological scheduling with `pipeline_max_parallel_stages` for safe parallel stage execution.

#### Phase 5 — Data/knowledge layer
- **Insight expiry & dedup (D1, D2):** `InsightRecord.expires_at` is now set per severity; `_find_duplicate` uses title+description+type+severity; `expire_old_insights` reaper added.
- **Unified learning API (D12):** `AgentLearningService.get_learnings(...)` consolidates the previous getters with category/table/confidence/limit filters.
- **Unified freshness (D6):** new `KnowledgeFreshnessService` combines DB-index age, code↔DB sync status, and Git HEAD into a single `staleness_warning`.
- **Note deactivation (D5):** `SessionNote.deactivated_at` column + `decay_stale_notes` now deactivates notes whose confidence drops below `deactivate_below`. Alembic migration `a5b6c7d8e9f0_add_deactivated_at_to_session_notes` ships the column.
- **Structured tool responses (D14):** `_handle_record_learning` and `_handle_write_note` return JSON (`{"status": "ok"|"rejected", ...}`) so the LLM can parse outcomes and retry.
- **RAG pre-query (D13):** `ContextLoader.load_relevant_knowledge` injects the top-K relevant KB chunks into the orchestrator context for every question.
- **Insight reconciliation (D15):** `InsightMemoryService.reconcile_with_query_results` auto-confirms reproduced anomalies and dismisses stale ones.
- **Insight injection (D11):** `ContextLoader.load_relevant_insights` surfaces the top active insights for the orchestrator prompt.

#### Phase 6 — Quality and observability
- **Answer validator (S11):** new `AnswerValidator` LLM-based quality gate replaces the `len > 80` heuristic when step / wall-clock limits are hit. Toggle via `answer_validator_enabled`.
- **Metrics (X2):** new `MetricsCollector` records per-request route / complexity / response_type / replans / retries / SQL calls / wall clock. Exposed at `/metrics` (recent rows) and `/metrics/prometheus` (text exposition format).
- **Settings group (X1):** new `AgentSettingsView` dataclass (accessible via `settings.agent`) groups all agent-related thresholds into a single typed view.
- **End-to-end tests (X5):** added integration coverage for the question → router → complex pipeline → stage failure → replan → success path.

#### Phase 7 — Long-term
- **LLM-first learning analyzer (D10):** new `learning_analyzer_mode` setting (`heuristic | hybrid | llm_first`); the analyzer now falls back to (or leads with) the LLM extractor while keeping the legacy `_detect_*` rules as a fast pre-filter.
- **ClickHouse EXPLAIN warnings (S5):** `ExplainValidator` now parses ClickHouse plan text and warns on full MergeTree scans without `PREWHERE`/`WHERE` and on unbounded result sets.
- **Token-aware synthesis budget (S8):** `ResponseBuilder.build_synthesis_messages` now budgets data inclusion by real token estimates (`LLMRouter.estimate_tokens`) instead of a `chars / 4` heuristic.

### Added
- `pipeline_max_parallel_stages` config (default `3`).
- `answer_validator_enabled` config (default `True`).
- `learning_analyzer_mode` config (default `"llm_first"`).
- `KnowledgeFreshnessService`, `AnswerValidator`, `MetricsCollector`, `AgentSettingsView` modules.
- `/metrics/prometheus` endpoint.
- Alembic migration `a5b6c7d8e9f0_add_deactivated_at_to_session_notes`.
- New unit tests: `test_answer_validator.py`, `test_metrics_collector.py`, `test_knowledge_freshness_service.py`.

### Removed
- `QueryPlanner` class (legacy plan-decomposition path).
- Hardcoded `_MAX_REPLANS` constant in `orchestrator.py`.

## [1.8.0] - 2026-04-14

### Changed
- **LLM-driven agent architecture refactor** — eliminated hardcoded heuristics, keyword matching, and rigid decision logic across the entire agent system, empowering the LLM to make all routing, complexity, tool selection, and budget decisions based on context
- **Unified LLM router** (`router.py`) — replaces `intent_classifier.py` and `AdaptivePlanner._is_complex()` with a single LLM call that determines route, complexity, approach, estimated queries, and multi-source needs
- **Unified tool loop** — merged `_run_data_query`, `_run_knowledge_query`, `_run_mcp_query` into a single `_run_unified_agent` that provides all available tools to the LLM without intent-gated tool surface restrictions
- **Dynamic budget management** — replaced rigid synthesis deadlines (`orchestrator_synthesis_reserve_steps`, `orchestrator_synthesis_time_ratio`, `orchestrator_max_query_db_calls`) with per-iteration budget injection; the LLM self-regulates based on step/time percentages with emergency synthesis at 90% threshold
- **LLM-driven visualization** — `VizAgent` now delegates all chart type selection to the LLM, replacing `_rule_based_pick()` with a minimal `_edge_case_fallback` for degenerate cases only
- **LLM-driven SQL table/rule handling** — removed `_auto_detect_tables`, `_filter_rules`, `_extract_warning_tag` from `sql_agent.py`; the LLM receives the full table map and all custom rules directly
- **LLM-driven query repair** — `retry_strategy.py` now passes raw error details and schema context to the repair LLM instead of pre-generated hint templates per error type
- **Semantic tool deduplication** — `tool_dispatcher.py` uses word-overlap similarity (Jaccard, threshold 0.8) instead of exact string matching
- **Simplified prompts** — `orchestrator_prompt.py` and `sql_prompt.py` replaced rigid behavioral rules (TOOL CALL ECONOMY, SINGLE-QUESTION RULE, STEP BUDGET, ERROR RECOVERY, QUERY PLANNING, SELF-IMPROVEMENT PROTOCOL) with concise PRINCIPLES sections, letting the LLM decide approach
- **Removed `_parse_process_data_params` heuristics** — `stage_executor.py` no longer infers operations from description keywords; operation must be explicit in `input_context`

### Removed
- `table_resolver.py` — LLM + table map handles resolution
- `_COMPLEXITY_KEYWORDS`, `_TEMPORAL_PATTERN`, `_DIMENSION_KEYWORDS`, `_CONJUNCTION_WORDS` from `adaptive_planner.py`
- `detect_complexity`, `detect_complexity_adaptive` from `query_planner.py`
- `build_classification_prompt` from `orchestrator_prompt.py`
- `max_simple_query_steps`, `orchestrator_synthesis_reserve_steps`, `orchestrator_synthesis_time_ratio`, `orchestrator_max_query_db_calls` config settings

### Added
- `agent_emergency_synthesis_pct` config setting (default: 0.90) — budget threshold for emergency synthesis
- `router_model` config setting — optional model override for the routing LLM call

## [1.7.0] - 2026-04-14

### Changed
- **Always-deliver orchestrator (two-phase loop)** — the orchestrator tool-calling loop now operates in two phases: Phase 1 (data gathering) runs tool calls normally, and Phase 2 (mandatory synthesis) strips all tools from the LLM call, guaranteeing a text response. The system automatically enters Phase 2 when step budget (`orchestrator_synthesis_reserve_steps`, default 2) or time budget (`orchestrator_synthesis_time_ratio`, default 65%) is mostly consumed. This eliminates the "Analysis reached step limit" dead-end: even when resources are exhausted, the system always produces a complete, professional answer from whatever data was gathered
- **Time-budget propagation to sub-agents** — the orchestrator now threads `remaining_wall_seconds` through `ToolDispatcher` to the SQL agent. The SQL agent caps its per-query timeout at `min(query_timeout_seconds, remaining_wall * 0.5)` (floor: 5s), preventing a single slow query from consuming the entire time budget
- **Smarter synthesis prompt** — `ResponseBuilder.build_synthesis_messages` now includes ALL SQL query results (not just the last one), with query explanations and insights. The prompt instructs the LLM to produce a complete, professional analysis without mentioning step limits or partial results
- **Graceful response_type on budget exhaustion** — when synthesis produces a valid answer and at least one SQL result has data, the `response_type` is set to `sql_result` instead of `step_limit_reached`, giving users a normal-looking answer rather than a warning banner
- **Expanded complexity detection** — `AdaptivePlanner._is_complex` now recognizes temporal ranges ("last N months"), comparison keywords ("which performed better", "vs"), and multi-dimensional analysis patterns ("by payment method", "by region"). Revenue analysis queries that previously ran through the flat tool loop now get the more robust multi-stage pipeline
- **Continuation budget boost** — `continue_analysis` runs receive 50% more steps and wall-clock budget, reducing the chance of hitting limits again during continuation
- **Lighter repair queries on timeout** — when a SQL query times out and enters the repair loop, the repair hints now explicitly instruct the LLM to produce a lighter query (add LIMIT, remove unnecessary JOINs, narrow date ranges, use approximate aggregations)
- **Two-phase step budget prompt** — the orchestrator system prompt STEP BUDGET section updated to describe the two-phase model, instructing the LLM to maintain a running analysis so it can synthesize from partial data at any point
- **`query_database` cap raised to 3** — new `orchestrator_max_query_db_calls` setting (default 3, up from hard-coded 2) allows richer multi-query analyses

### Added
- `orchestrator_synthesis_reserve_steps` config setting (default: 2) — steps reserved for the synthesis phase
- `orchestrator_synthesis_time_ratio` config setting (default: 0.65) — fraction of wall-clock time after which synthesis begins
- `orchestrator_max_query_db_calls` config setting (default: 3) — configurable cap on `query_database` calls per request
- `wall_clock_remaining` parameter on `SQLAgent.run()` for time-aware query timeout capping

## [1.6.1] - 2026-04-08

### Fixed
- **Rule schema validation now functional** — `validate_rules_against_schema` no longer requires a `previous_tables` diff (which was never supplied). Instead it scans rule content for underscore-delimited identifiers not present in `known_tables`, detecting stale table references without needing a before/after comparison
- **Table resolution for complex queries** — `_run_data_query` now computes `table_hints` before the complexity check, so complex queries also benefit from programmatic table resolution instead of silently skipping it
- **`build_resolution_hints` logic** — fuzzy NOTEs are no longer suppressed when some tables matched exactly; unresolved-term WARNINGs are now always emitted regardless of whether other terms were resolved
- **Reasoning state cleanup on stream errors** — `handleSend` error handler, `handleStop`, and session-switch `useEffect` now finalize reasoning traces and clear `streamingMsgIdRef`, preventing orphaned traces and memory leaks
- **Reasoning store memory bounds** — traces are capped at 20 (evicting oldest on overflow), steps per trace capped at 200, and `clearAllTraces` action added for session resets. `closePanel` now also clears `activeMessageId`
- **ReasoningButton always visible** — moved out of the metadata-metrics conditional block so it appears for all assistant messages that have a reasoning trace, not only those with row_count/execution_time/token_usage
- **ReasoningButton render efficiency** — store selector narrowed from `s.traces` (entire object) to `!!s.traces[messageId]` (boolean), eliminating unnecessary re-renders when other traces update
- **`handleSend` useCallback deps** — added `reasoningInitTrace`, `reasoningFinalize`, `reasoningAddStep` to the dependency array

## [1.6.0] - 2026-04-08

### Added
- **Programmatic table resolution** — new `table_resolver.py` with `resolve_tables()` heuristic that matches user question terms against known tables via exact, plural/singular, substring, and keyword-to-description matching. Generates prompt-injectable warnings for unresolved terms. Wired into `_run_data_query` and `_run_full_pipeline` as a soft-nudge before the tool-calling loop
- **QUERY PLANNING rule 5** — orchestrator prompt now mandates `ask_user` when TABLE RESOLUTION WARNINGS are present, preventing the LLM from guessing at unknown tables
- **RULE FRESHNESS CHECK** — new prompt section (only when custom rules are loaded) instructs the orchestrator to compare query results against loaded rules and propose updates via `manage_rules` when discrepancies are detected
- **Schema-aware rule validation** — `RuleService.validate_rules_against_schema()` detects rules referencing tables that were dropped during schema refresh; wired into `POST /connections/{id}/refresh-schema` alongside existing learning validation
- **Execution plan visibility** — `plan_summary` event emitted from orchestrator (tables, strategy, rules_applied, learnings_applied, has_warnings); forwarded via SSE; rendered as a collapsible `PlanSummaryCard` in the chat thinking area
- **Agent Reasoning Panel** — new slide-out right-side panel (`ReasoningPanel.tsx`) showing full orchestrator internals: plan summary, thinking log, step-by-step timeline with icons and durations, rules and learnings applied. Brain icon on each assistant message toggles the panel
- **Reasoning store** — new `reasoning-store.ts` (Zustand) collecting per-message reasoning traces from SSE events during streaming, with trace finalization and temp-to-real message ID mapping
- **ToolCallIndicator wired into ChatPanel** — previously unused component now renders active tool calls as badges below the thinking area
- **`agent_start`/`agent_end` SSE events forwarded** — enriched with `extra` metadata and consumed by the frontend SSE parser as step events for the reasoning panel

### Changed
- Orchestrator prompt `build_orchestrator_system_prompt` now accepts optional `table_hints` parameter
- `_run_tool_loop` accepts optional `table_hints` parameter and emits `plan_summary` before the loop starts
- SSE pipeline events set extended with `plan_summary` in both backend (`chat.py`) and frontend (`api.ts`)
- `app/app/page.tsx` layout includes `ReasoningPanel` alongside `NotesPanel` in the right-side slot

## [1.5.4] - 2026-04-03

### Fixed
- **Custom rules ignored by orchestrator and SQL agent** — custom rules were never proactively injected into system prompts; they relied entirely on the LLM choosing to call optional tools (`get_custom_rules`, `get_query_context`), which was frequently skipped. Now rules are loaded via `CustomRulesEngine` and injected directly into both `build_orchestrator_system_prompt` and `build_sql_system_prompt` with budget-aware truncation (2000 chars for orchestrator, 3000 chars for SQL agent). The `ContextBudgetManager` `rules_text` slot (10% of budget) is now wired into the orchestrator's `_run_tool_loop`. An efficiency hint in the SQL prompt tells the LLM not to re-fetch rules via the tool when they're already in the prompt

## [1.5.3] - 2026-04-03

### Fixed
- **Intent classifier parse error resilience** — `_parse_classification_response` now uses a three-tier extraction strategy: (1) direct `json.loads`, (2) regex-based `{...}` extraction for JSON with trailing text, (3) plain-text intent name recovery. Previously, LLM responses with trailing text or without JSON structure caused `parse_error` fallback to `MIXED` intent, leading to unnecessary full-context loading and slower responses
- **Pipeline continuation crash protection** — `json.loads` calls on `stage_results_json` / `user_feedback_json` in `orchestrator.py` now wrapped in try/except, returning a user-friendly error instead of crashing when pipeline state is corrupted
- **Complexity classifier logging** — `query_planner.py` now logs at WARNING level when the LLM returns non-JSON for complexity classification, making parse failures visible in production logs

### Changed
- **Intent classifier logging promoted** — parse_error and invalid_intent logs elevated from DEBUG to WARNING level for production visibility on Heroku

## [1.5.2] - 2026-04-03

### Added
- **Hard step limits by query type** — simple data queries capped at 4 steps (`max_simple_query_steps`), global max reduced from 100 to 12 (`max_orchestrator_iterations`). Wrap-up injection fires 1 step before limit
- **`query_database` call cap** — after 2 `query_database` calls in a single request, a hard system message is injected and the tool is stripped from the tool list, forcing the LLM to compose a final answer
- **Multilingual complexity keywords** — `_COMPLEXITY_KEYWORDS` extended with Russian, Spanish, German, and Portuguese equivalents; conjunction words in `_is_complex` heuristic now include multilingual variants
- **Per-viz timeout** — each `viz.run()` call wrapped with `asyncio.wait_for(timeout=viz_timeout_seconds)` (default 15s); catches `TimeoutError` and `CancelledError` with graceful fallback to table visualization
- **Empty-answer guard** — all `_run_tool_loop` exit paths now check for empty `final_text`; when the LLM returns empty content but SQL results exist, `build_partial_text` is used as a fallback to guarantee a visible response
- **Viz deduplication** — `viable_sql` is deduplicated by query text before the viz loop; duplicate queries keep only the result with more rows, preventing redundant viz calls
- **`_stream_tokens` on all exit paths** — step-limit and synthesis-failure branches now always stream final text to the client, fixing silent empty responses

### Changed
- **Orchestrator prompt strengthened** — TOOL CALL ECONOMY, SINGLE-QUESTION RULE, and STEP BUDGET sections now explicitly instruct the LLM to combine sub-queries into one comprehensive SQL call; hard limit of 2 `query_database` calls stated in prompt
- **`orchestrator_wrap_up_steps` default** changed from 2 to 1 for earlier wrap-up injection
- **Config** — new settings: `max_simple_query_steps` (4), `viz_timeout_seconds` (15); `max_orchestrator_iterations` reduced from 100 to 12

## [1.5.1] - 2026-04-02

### Added
- **Agent Learning quality gates** — blocklist for SQL keywords/metadata subjects (`columns`, `tables`, `information_schema`, `pg_catalog`, etc.), minimum lesson length (15 chars), non-ASCII ratio rejection (>50%), and normalization (whitespace cleanup, capitalization, max 500 chars). Write-time validation via `validate_learning_quality()` and read-time filtering via `skip_blocklisted` flag
- **Schema cross-validation** — `validate_learnings_against_schema()` deactivates learnings whose subject no longer exists in the DB schema. Runs automatically on schema refresh and available as manual `POST /connections/{id}/learnings/validate-schema` endpoint
- **Learning confirm/contradict API** — `POST /connections/{id}/learnings/{lid}/confirm` (upvote) and `POST /connections/{id}/learnings/{lid}/contradict` (downvote) endpoints with RBAC (editor+). Votes immediately invalidate the compiled prompt cache
- **Audit script** (`scripts/audit_learnings.py`) — production database learning audit tool with dry-run and apply modes; diagnoses blocklisted subjects, short lessons, and high non-ASCII content
- **Orchestrator request summary logging** — each request now logs `request_summary` with step count, wall clock time, SQL call count, response type, and error types
- **RulesManager view mode** — viewers can now click rules to read them in a read-only modal; editors get dirty-state tracking with disabled Save button when unchanged

### Changed
- **Accelerated confidence decay** — never-applied learnings (times_applied=0) lose 0.05 per 30-day cycle vs 0.02 for applied ones, enabling faster cleanup of unproven learnings
- **Orchestrator hardened wrap-up** — time limit and step limit messages use stronger "CRITICAL" directive; hard wall-clock cutoff tightened from 1.5x to 1.2x to prevent excessive overruns
- **Table map propagation** — orchestrator now sets `context.table_map` from the loaded table map when not already set, fixing downstream stages receiving empty table maps

### Fixed
- **Vote cache invalidation** — `confirm_learning()` and `contradict_learning()` now call `_invalidate_summary()` to clear the compiled prompt cache immediately after voting
- **Blocklist filtering on read** — `get_learnings()` and `get_learnings_for_table()` now skip blocklisted subjects by default, catching legacy bad data that was stored before write-time validation

## [1.5.0] - 2026-04-01

### Added
- **AdaptivePlanner** — replaces heuristic + LLM complexity detection with a unified planner that generates quick (deterministic) plans for simple queries and LLM-driven plans for complex ones. Supports `recent_learnings` injection
- **DataGate** — intermediate data-quality validator between pipeline stages. Checks null rates, type consistency, duplicate rows, value ranges, truncation, and cross-stage consistency
- **Replan loop** — when a pipeline stage fails after retries, the orchestrator asks the `AdaptivePlanner` to generate a new plan (up to 2 replans) that avoids the failed approach and reuses completed results
- **PipelineLearningExtractor** — extracts lessons from pipeline events (replans, DataGate failures, validation failures) and stores them via `AgentLearningService` for future planning
- **ToolDispatcher** — extracted from `OrchestratorAgent`; centralizes all meta-tool dispatch logic
- **ResponseBuilder** — extracted from `OrchestratorAgent`; centralizes response assembly and synthesis
- **ContextLoader** — extracted from `OrchestratorAgent`; lazy-loads table maps, KB, learnings, staleness
- **Per-stage `max_retries`** — each `PlanStage` can define its own retry budget; `StageExecutor` respects it over the global setting
- **`replan_on_failure` flag** — per-stage control over whether a failed stage triggers replanning
- **Replan prompt** — `build_replan_prompt` in `planner_prompt.py` provides context about completed stages and the failure to guide replanning
- **Pipeline learning categories** — `pipeline_pattern`, `data_quality_hint`, `replan_recovery` added to `AgentLearningService`

### Changed
- **Orchestrator slimmed** — `orchestrator.py` reduced from 2728 to ~1760 lines by extracting `ToolDispatcher`, `ResponseBuilder`, and `ContextLoader`
- **`StageExecutor` unified validation loop** — now runs `StageValidator` then `DataGate` after each stage, with retry and replan signals
- **Complexity detection** — replaced dual `detect_complexity` + `detect_complexity_adaptive` with `AdaptivePlanner._is_complex` (single deterministic check, no extra LLM call)
- **Pipeline planning** — `_run_complex_pipeline` now uses `AdaptivePlanner._llm_plan` instead of `QueryPlanner.plan`, with learnings injected into the prompt

## [1.4.0] - 2026-04-01

### Added
- **Compound SQL responses** — when a user asks multiple questions in one message, each SQL result now gets its own chart, "View SQL Query" section, and insights card. Previously only the last SQL result was shown
- **`SQLResultBlock` dataclass** — new structured type for individual SQL results with their own viz_type, viz_config, and insights
- **`SQLResultSection` React component** — extracted reusable component for rendering per-query SQL viewer, chart toggle, visualization, data table, and insight cards
- **`sql_results` field** on `AgentResponse`, `ChatResponse`, SSE event, and `ChatMessage` — carries the array of compound results end-to-end from orchestrator to frontend
- **VizAgent runs per-result** — each SQL result in a compound response gets its own visualization recommendation instead of only the last one

## [1.3.2] - 2026-04-01

### Changed
- **Agent step limits raised** — `max_orchestrator_iterations` 25 → 100, `max_sql_iterations` 3 → 15, `agent_wall_clock_timeout_seconds` 90 → 300. Prevents premature termination on complex queries or slow LLM responses
- **Wall-clock timeout now uses distinct message** — hard timeout fallback produces "I reached the processing time limit" instead of the misleading "maximum number of analysis steps" message (via new `_build_timeout_text` method)
- **Timeout sets `response_type` correctly** — `wall_clock_timeout_hit` flag ensures `response_type = "step_limit_reached"` when the wall-clock cutoff fires (previously fell through as `"sql_result"`)

### Fixed
- **SSE stream closing before agent finishes** — `stream_timeout_seconds` 120 → 360, `stream_safety_margin_seconds` 90 → 120 (total 480s). The old SSE deadline of 210s was shorter than the new 300s agent timeout, causing premature "Request timed out" errors and agent task cancellation

## [1.3.1] - 2026-03-31

### Fixed
- **CI lint fixes** — resolve 24 ruff errors: `IntentType` migrated from `(str, Enum)` to `StrEnum` (UP042), unused `ClassifiedIntent` imports removed (F401), import blocks sorted (I001), line-length violations fixed (E501), local variable naming corrected (N806), format inconsistencies resolved

## [1.3.0] - 2026-03-31

### Fixed
- **8 bugs**: Clarification requests no longer swallowed in parallel tool execution; double `tracker.end()` eliminated from complex pipeline fallback, pipeline resume, and `_run_data_query`/`_run_full_pipeline` paths; intent classifier no longer crashes on JSON array responses; `KnowledgeAgent._collected_sources` moved from instance state to per-run local to prevent concurrency corruption; `MCPSourceAgent` adapter now restored after each `run()` call; `loop_budget` aligned with `max_context_tokens` cap (was using raw model window); `StageContext.from_persistence` now warns when resumed data is truncated

### Changed
- **Dedup extended to all data tools** — `_dedup_tool_calls` now deduplicates `search_codebase` and `query_mcp_source` in addition to `query_database`. Removed error-prone history-based substring dedup (prompt-level guidance is more reliable)
- **Viz fallback uses structured data** — `ValidationOutcome.fallback_viz_type` replaces fragile string-matching on warning text; viz type set in `validation.py` consolidated (viz_agent imports from validator)
- **Context immutability** — all intent-path methods now use `replace(context, ...)` instead of mutating `context.chat_history` in-place
- **Symmetric tool scoping** — `_run_data_query` no longer exposes MCP tools (matching `_run_mcp_query` which doesn't expose DB tools); mixed intent still exposes all
- **MCP plan validation** — `query_mcp_source` added as valid data-retrieval tool in `_validate_plan_structure`, enabling MCP-only complex plans
- **Pipeline responses include metadata** — `_build_pipeline_response` now populates `token_usage`, `tool_call_log`, `steps_used`, `steps_total`
- **MCP connection hoisted out of retry loop** — `_handle_query_mcp_source` lookups DB once, then retries only the LLM/tool calls
- **MCP source check cached** — `_has_mcp_sources` now caches results per project for 60s
- **Config defaults tuned** — `max_context_tokens` raised from 16K to 32K; `rag_relevance_threshold` lowered from 1.3 to 0.8; `"then"` keyword tightened to `" then "` to reduce false-positive complexity detection

### Added
- **`list_rules` tool** — LLM can now list existing project rules to discover IDs before update/delete (resolves `manage_rules` update/delete being unusable)
- **Intent classification tracker event** — orchestrator now emits the classified intent and reason to the workflow tracker
- **MCP result thinking event** — `_emit_tool_result_thinking` now called for MCP source results (parity with SQL and Knowledge)
- **`manage_rules` output_preview** — step data now includes output_preview for observability

### Removed
- Dead error types `AgentTimeoutError` and `AgentValidationError` (never raised/caught)
- Dead config settings `daily_token_limit`, `monthly_token_limit`, `query_cache_persist_dir`
- Aspirational prompt text: "Data Verification Protocol" tracking, "session note" references, "sanity checker" mention, "COMPLEX MULTI-STEP QUERIES" section (moved to code-level handling)
- `numeric_range` question type from `ask_user` (never implemented)

## [1.2.0] - 2026-03-31

### Added
- **Orchestrator intent classification** — The orchestrator now runs a lightweight LLM-based intent classification step (~500 tokens, ~0.5s) before loading any heavy context. User messages are classified into `direct_response`, `data_query`, `knowledge_query`, `mcp_query`, or `mixed`, and only the relevant context and tools are loaded for each intent type. A simple greeting like "What can you do?" now completes in ~1-2s with 2 LLM calls and 0 DB queries, down from ~15s / 34 spans / 174K tokens. New module: `backend/app/agents/intent_classifier.py`. New prompt builders: `build_classification_prompt()`, `build_direct_response_prompt()` in `orchestrator_prompt.py`. The orchestrator `run()` method now routes to `_run_direct_response`, `_run_data_query`, `_run_knowledge_query`, `_run_mcp_query`, or `_run_full_pipeline` based on the classified intent. Falls back to `mixed` (full pipeline) on any classification error

## [1.1.1] - 2026-03-31

### Fixed
- **402 Payment Required misclassified as retryable error** — HTTP 402 from OpenRouter (insufficient credits) was falling through to `LLMServerError` (retryable), causing 12+ seconds of futile retries before surfacing the error. Added `LLMBillingError` to the error hierarchy (non-retryable, allows fallback to other providers). Fixed the same gap in all three adapters (OpenRouter, OpenAI, Anthropic). The router now skips per-provider retries for billing errors but still tries the next configured provider in the fallback chain

## [1.1.0] - 2026-03-31

### Added
- **Welcome chat for new users** — When a user enters a project with no existing chats, a default "Welcome" session is automatically created with an agent greeting that explains capabilities (database queries, codebase analysis, visualizations, learning, data validation) and invites the user to communicate in any language. Backend endpoint `POST /chat/sessions/ensure-welcome` is idempotent. Frontend triggers it on project restore and project switch

### Improved
- **Orchestrator history-awareness refactoring** — Fixed the orchestrator re-executing SQL queries from prior conversation turns. Six changes: (1) Explicit turn separator injected between chat history and the current user message so the LLM sees history as completed, not actionable; (2) New prompt directives (CURRENT TURN FOCUS, TOOL CALL ECONOMY, SINGLE-QUESTION RULE) prevent the LLM from decomposing history+current into multiple tasks; (3) Chat history enrichment simplified — removed raw SQL text and sample data from assistant context, keeping only row count, column names, and viz type to reduce token usage and avoid "looks like active tool output" confusion; (4) Tool-call deduplication guard removes duplicate `query_database` calls in the same batch and skips calls whose questions already appear in history; (5) SQL sub-agent now receives only the last 4 history messages instead of the full conversation, reducing noise in the validation/repair loop; (6) Reduced `max_history_tokens` from 4000 to 2500
- **Orchestrator gaps audit follow-up** — Extended history scoping to the complex pipeline path and all sub-agent call sites: (1) StageExecutor now scopes chat_history to last 4 messages for both SQL and Knowledge stages; (2) `_run_complex_pipeline` and `_resume_pipeline` pass scoped context to the executor; (3) SINGLE-QUESTION RULE amended to exclude `process_data` chaining from the tool-call cap; (4) Legacy `QueryBuilder.build_query` now injects a history boundary and scopes to last 4 messages; (5) Removed dead `chat_history` parameter from `detect_complexity` and `detect_complexity_adaptive`; (6) `_handle_search_codebase` and `_handle_query_mcp_source` defensively scope context; (7) SQL agent system prompt now includes a CURRENT QUESTION FOCUS directive; (8) Cost estimate formula aligned with runtime — `max_history_tokens` is now a separate budget from static context
- **Orchestrator full flow audit** — Seven fixes from end-to-end audit: (1) CRITICAL: initialized `iteration = 0` before the main loop to prevent `UnboundLocalError` when `max_iter == 0`; (2) CRITICAL: VizAgent now receives scoped context (last 4 history messages) instead of the full unscoped context, matching all other sub-agents; (3) MCP tool `query_mcp_source` is now described in the orchestrator system prompt (capabilities + guidelines) via new `has_mcp_sources` parameter, giving the LLM proper routing guidance; (4) Parallel-tools guideline amended to explicitly exclude `process_data` from parallel recommendations ("chain sequentially"); (5) Knowledge validation failure in `_handle_search_codebase` now retries (matching `_handle_query_database` pattern) instead of returning immediately; (6) `steps_used` formula simplified to always use `iteration + 1` (1-based) regardless of how the loop ended; (7) Integration test added verifying `_run_complex_pipeline` passes scoped context to `StageExecutor`

- **Orchestrator audit round 3** — Comprehensive 32-finding audit with fixes across the entire orchestrator system: (1) HIGH: Fixed `exclude_empty="false"` truthy string bug in process_data — the string `"false"` was treated as truthy, now only `"true"/"1"/"yes"` activate; (2) HIGH: `_handle_process_data` no longer mutates shared `SQLAgentResult` in-place — uses `dataclasses.replace()` to preserve original query results for chain operations; (3) HIGH: `_run_complex_pipeline` and `_resume_pipeline` wrapped in try/except with pipeline-specific logging and tracker.end on failure; (4) HIGH: `query_mcp_source` added to planner `_VALID_TOOLS`, planner prompt, and stage executor with new `_run_mcp_stage` method — MCP data sources can now participate in multi-stage pipelines; (5) MEDIUM: `_apply_continuation_context` uses `replace()` instead of in-place mutation; (6) MEDIUM: `_create_pipeline_run` and `_persist_stage_results` wrapped in try/except; (7) MEDIUM: `RETRYABLE_LLM_ERRORS` added to SQL handler's except chain; MCP handler now validates results via `validate_mcp_result()`; (8) MEDIUM: VizAgent and MCPSourceAgent LLM calls wrapped with local try/except and graceful fallbacks; (9) MEDIUM: `_handle_ask_user` return type corrected to `NoReturn`; (10) MEDIUM: Fixed `ctx.session_id` to `ctx.extra.get("session_id")` in sql_agent.py; (11) MEDIUM: Planner now receives `project_overview` and `current_datetime`; (12) MEDIUM: `process_data` returns enriched sub-result for all operations (not just aggregate); (13) MEDIUM: `QueryRepairer` imports `EXECUTE_QUERY_TOOL` from `sql_tools` instead of deprecated `query_builder`; (14) MEDIUM: `_determine_response_type` returns `"mcp_source"` when only MCP results exist; (15) LOW: Dead constants `KNOWLEDGE_SYSTEM_PROMPT`/`VIZ_SYSTEM_PROMPT` removed; double synthesis skipped when last stage is `synthesize`; `_emit_tool_result_thinking` now logs exceptions; `AgentResponse` type annotations parameterized; history enrichment includes query, insights, followups; empty pipeline answer guarded; (16) 30 new tests covering process_data handler, wall-clock timeout, trim_loop_messages, should_wrap_up, MCP validation, and response type determination

### Fixed
- **Agent timeout hang (330s)** — Complex queries could hang for 330 seconds before timing out due to no wall-clock budget on the orchestrator loop and a double SSE timeout cascade (210s event loop + 120s wait loop). Fixed with three changes: (1) Added `AGENT_WALL_CLOCK_TIMEOUT_SECONDS` (default 90s) that forces the orchestrator to wrap up when elapsed time exceeds the limit, with a hard cutoff at 1.5x; (2) Reduced the SSE post-event grace period from `stream_timeout_seconds` (120s) to 20s, bringing worst-case total from 330s to ~230s; (3) Added `MAX_PARALLEL_TOOL_CALLS` (default 2) semaphore to cap concurrent tool executions, preventing resource exhaustion from unbounded parallel `query_database` calls
- **Trace persistence FK violation** — `_persist_workflow` was inserting into `request_traces` with empty `project_id` which violated the foreign key constraint. Now skips the initial persist when `project_id` or `user_id` is empty; `finalize_trace()` creates the trace row with correct IDs via its else branch

### Fixed
- **Favicon looked squished in browser tabs** — Regenerated `favicon.ico` as multi-size ICO (16x16, 32x32, 48x48) instead of single 32x32. Added `favicon.svg` for modern browsers. Removed unused `favicon-32.png`
- **OG image dimensions mismatch and size** — Resized `og-image.png` from 1376x768 to standard 1200x630 and compressed from 985KB to 74KB. Optimized all icons from SVG source (icon-512.png 247KB → 20KB, icon-192.png 31KB → 6KB)
- **Duplicate `<head>` tags in HTML output** — Removed manual `<link>` and `<meta>` tags from root layout `<head>` that duplicated what the Next.js `metadata` export already generates
- **Sub-page titles bypassed template** — Changed all marketing sub-pages from hardcoded `"Title | CheckMyData.ai"` to just `"Title"` so the root `template: "%s | CheckMyData.ai"` applies consistently
- **Missing Twitter cards on sub-pages** — Added `twitter` metadata to About, Contact, Support, Privacy, and Terms pages
- **`/login` in sitemap** — Removed auth page from sitemap and added `robots: { index: false }` via a login layout
- **`#main-content` skip link target missing** — Added `id="main-content"` to `<main>` in the marketing layout so the skip-to-content link actually works for keyboard users
- **`text-tertiary` failed WCAG AA** — Lightened token from `#71717a` (4.12:1) to `#84848e` (5.37:1 on surface-0, 4.79:1 on surface-1). Fixed `text-muted` usage on meaningful content (copyright, CTA notes) by switching to `text-tertiary`
- **No mobile navigation on marketing pages** — Added hamburger menu component (`MobileMenu`) with animated dropdown for About, Support, GitHub, and Log in links
- **PWA manifest missing icon purpose** — Added `"purpose": "any maskable"` to manifest.json icon entries for Android adaptive icon support

### Fixed
- **Orchestrator `steps_used` always same** — Fixed dead ternary `iteration + 1 if step_limit_hit else iteration + 1` (both branches identical); now correctly reports `iteration` when the agent finished before the step limit
- **SPAN_TYPE_MAP stale tool names** — Updated trace span classification keys to match actual knowledge agent tools (`search_knowledge` instead of `search_codebase`, `get_entity_info` instead of `get_entity_details`) and SQL agent tool (`get_sync_context` instead of `get_sync_status`); removed non-existent `list_entities` entry
- **Tautological test assertion** — Fixed `assert ... or True` in `test_persists_when_project_id_empty` that always passed regardless of actual condition
- **ARCHITECTURE.md wrong API paths** — Corrected traced request paths (`/ask` → `/api/chat/ask`, `/ws/chat` → `/api/chat/ws/{project}/{connection}`) and health endpoint path (`/health` → `/api/health`)
- **CHANGELOG duplicate entries** — Removed 5 duplicate fix entries (useRestoreState race, ProjectSelector race, Health endpoint, Graceful shutdown, seedActiveTasks race)
- **deploy.yml checkout ref** — Added `ref: ${{ github.event.workflow_run.head_sha }}` to ensure CI-validated commit is deployed, not whatever is on the default branch at deploy time
- **deploy-heroku.sh exit code** — Unknown CLI options now exit 1 instead of falling through to `usage()` which exits 0
- **`.env.example` wrong default** — Fixed `STREAM_SAFETY_MARGIN_SECONDS` comment from 30 to 90 to match actual `config.py` default
- **Clarification flow broken end-to-end** — The `ask_user` tool's structured data (question type, options, context) was lost in transit from orchestrator to frontend because `clarification_data` was stored in `viz_config` but never mapped to the API response. Added a dedicated `clarification_data` field to `AgentResponse`, `ChatResponse`, and all three response paths (REST, SSE, WebSocket). The `ClarificationCard` UI (yes/no, multiple choice, free text, numeric range) now renders correctly with structured data
- **`ask_user` unavailable without DB connection** — The `ask_user` tool was gated behind `has_connection=True` in `get_orchestrator_tools()`, preventing clarification questions for knowledge-only projects. Moved `ask_user` to be always available regardless of connected capabilities

### Improved
- **Proactive request analysis** — Added "REQUEST ANALYSIS PROTOCOL" to the orchestrator system prompt instructing the LLM to assess request ambiguity, check schema/knowledge coverage, and use `ask_user` proactively before executing tools. Previously the prompt only encouraged post-query verification

### Fixed
- **CI backend build failure** — `pyproject.toml` referenced `../README.md` which broke `pip install -e .` in CI because setuptools prohibits reading files outside the package root. Replaced with inline description text
- **29 backend lint errors** — Fixed variable naming conventions (`N806`), line-too-long violations (`E501`) in welcome message and email HTML templates, CamelCase-as-acronym import (`N817`), module-level imports not at top of file (`E402`), duplicate test method name (`F811`), and unused local variable (`F841`)
- **24 backend mypy errors** — Fixed type mismatches across 5 files: `ssh_tunnel.py` dict.pop default arg type; `email_service.py` resend `SendParams`/`Tag` type conflicts (5 call sites); `trace_persistence_service.py` missing `rowcount` attribute on `Result`; `sql_agent.py` handler dict value type inference (10 entries); `orchestrator.py` `result` variable shadowed by two incompatible types in `_resume_pipeline`
- **Frontend logs components not tracked in git** — `.gitignore` pattern `logs/` was matching `frontend/src/components/logs/` recursively; changed to `/logs/` to only ignore the root-level logs directory
- **Lost error traces** — Failed requests that crashed before `pipeline_end` was emitted now always appear in the Logs screen with full step breakdown and error details. Six root causes fixed: (1) `ConversationalAgent.run()` now wraps the orchestrator call in `try/except/finally` with a safety-net `pipeline_end` emission via `WorkflowTracker.has_ended()`; (2) Orchestrator `_resume_pipeline` early return ("pipeline not found") now calls `tracker.end()`; (3) Non-streaming `POST /ask` wraps `_agent.run()` in `try/except` to call `finalize_trace()` on crash; (4) `_persist_workflow` no longer silently drops traces with empty `project_id`/`user_id` — they are persisted with empty IDs and `finalize_trace()` updates later; (5) `_cleanup_stale_buffers` persists stale buffers as failed traces (synthetic `pipeline_end`) instead of discarding them; (6) Streaming `_finalize_on_error` uses a fallback workflow ID when the original is `None`, and the "no result" branch now surfaces the actual task exception
- **Trace persistence FK violation** — `_persist_workflow` now persists traces even when `project_id` or `user_id` are missing from the workflow context, using empty strings as placeholders. `finalize_trace()` later updates these rows with correct IDs. This replaces the earlier approach of skipping persistence entirely, which caused error traces to be lost
- **SSE stream cut off on complex queries** — Increased `stream_safety_margin_seconds` from 30 to 90 (total deadline 210s) to accommodate multi-step agent workflows that exceed 150s, preventing premature "SSE event loop exceeded safety timeout" breaks

### Improved
- **Enriched trace spans** — Trace spans in the Request Logs screen now include full step-by-step data: LLM prompt/response previews with token counts and model info, SQL query text and result summaries, RAG search inputs/outputs, sub-agent delegation details, and validation step data. Noise events (`token`, `thinking`, `orchestrator:warning`, `orchestrator:llm_retry`) are filtered out. Duplicate `execute_query` spans removed. `WorkflowTracker.step()` now accepts a `step_data` dict for capturing enrichment data inside context managers. `SPAN_TYPE_MAP` expanded with all agent step names for accurate classification. Fallback `_build_spans_from_tool_log` now handles both `args`/`result` and `arguments`/`result_preview` key formats. Initial trace creation now includes `project_id` and `user_id` from `begin()` context
- **Complete trace capture** — Fixed multiple gaps where requests bypassed trace persistence: WebSocket chat now calls `finalize_trace()` after each message; SSE streaming error/timeout/cancel paths now finalize traces with `status=failed`; MCP tools (`query_database`, `search_codebase`) switched from isolated `WorkflowTracker()` instances to the singleton tracker so events reach `TracePersistenceService`; data validation investigation agent switched to singleton tracker with `project_id` context; batch execute now includes `project_id` and `user_id` in `tracker.begin()` context; standalone LLM endpoints (`generate-title`, `explain-sql`, `summarize`) now create lightweight traces with proper pipeline names. Request list in Logs screen now shows user display names when viewing all users, and date range filter is passed to the request list API call for consistency with summary/user sidebar time windows

### Fixed
- **Markdown table rendering in chat** — Added `remark-gfm` plugin to `react-markdown` so GFM pipe tables (`| col | col |`) generated by the LLM are rendered as proper HTML tables instead of raw text. Affects `ChatMessage.tsx`, `ChatPanel.tsx` (streaming), and `SQLExplainer.tsx`
- **Streaming text markdown** — Streaming (in-progress) assistant messages now render through `ReactMarkdown` with GFM support instead of plain `<p>` tag, so tables/bold/lists display correctly while generating
- **Backend tool result formatting** — `_format_query_results` in `sql_agent.py` and `tool_executor.py` now produces proper GFM markdown tables (with header + separator rows) instead of bare pipe-separated lines, improving LLM output quality
- **Table CSS layout** — Removed `display: block` from `.chat-markdown table` in `globals.css` which broke native table column alignment; overflow scrolling is now handled by the wrapper `<div>` in `mdComponents`

### Added
- **Request Logs screen (owner-only)** — New full-panel logs screen accessible from the sidebar that shows every chat request as a structured trace. Features: KPI summary cards (total requests, success rate, failed count, LLM calls, DB queries, avg latency, cost), user filter panel, paginated request list with status/type badges, and expandable trace detail view showing the full orchestrator route with individual spans (LLM calls, DB queries, sub-agent steps, validation, RAG). Each span displays type icon, duration, token count, and error details. New `request_traces` and `trace_spans` DB tables persist orchestrator workflow events via `TracePersistenceService`. New `/api/logs/` endpoints with owner-only access control. Date range filter (7d/14d/30d/90d) and status filter (All/Completed/Failed)
- **Usage API server-side authorization** — `/api/usage/stats` now enforces owner-level access when `project_id` query param is provided (previously only frontend-gated)
- **Project creation eligibility gate** — New `can_create_projects` flag on users table (default `false`). Only eligible users can create projects on the hosted version; others see a "Request Access" modal with email/description/message form that sends a request to `contact@checkmydata.ai`. Backend enforces with 403 on `POST /api/projects`. New `POST /api/projects/access-requests` endpoint. Admin emails (configured via `ADMIN_EMAILS` env var) are seeded with `can_create_projects=true` via Alembic migration. Non-eligible users can still join projects via invite or use the self-hosted version
- **Analytics & Usage RBAC** — Analytics (`GET /chat/analytics/feedback/{pid}`, `GET /data-validation/analytics/{pid}`, `GET /data-validation/summary/{pid}`) and Usage sidebar panels are now restricted to project **owners** only. Non-owners no longer see these sections in the sidebar
- **Dashboard RBAC** — Dashboard create/edit/delete operations now require at least **editor** role. Viewers can list and view shared dashboards but cannot modify them. The "New dashboard" sidebar action and Edit button on dashboard pages are hidden for viewers. Any editor/owner can edit or delete any dashboard in their project (not just the creator)
- **`FormModal` component** (`frontend/src/components/ui/FormModal.tsx`) — Reusable modal shell with title bar, close (X) button, Escape key, backdrop click dismiss, focus trap, and scroll support
- **KnowledgeResult.sources populated** — RAG search results now correctly wire `RAGSource` objects into `KnowledgeResult.sources`, enabling citation display in chat
- **Global learning patterns** — `AgentLearningService` now identifies learnings that appear across 2+ connections and promotes them into every connection's prompt as universal patterns
- **Pre-call token estimation** — `LLMRouter.estimate_tokens()` uses tiktoken (OpenAI-accurate) with char-based fallback for pre-call context budgeting
- **Knowledge quality scoring** — `RAGFeedbackService` now computes per-source quality scores combining success rate and average retrieval distance, and identifies low-quality sources for re-indexing
- **Persistent query cache** — `QueryCache` supports optional file-based persistence via `query_cache_persist_dir` config, surviving process restarts
- **Incremental schema diff** — `SchemaInfo.fingerprint()` and `SchemaInfo.diff()` enable comparing schemas to detect only changed tables, avoiding full re-introspection
- **Token budget caps** — `UsageService.check_budget()` enforces configurable daily/monthly token limits per user with `BudgetExceededError` and remaining-budget reporting
- **Landing page and full branding** — New public landing page at `/` with hero section, feature grid (6 cards), how-it-works flow, open-source CTA, and supported databases banner. Dark theme using existing design system tokens with JSON-LD structured data for SEO
- **Marketing layout** — Shared `(marketing)` route group layout with sticky blurred header (logo, nav, Login, Get Started CTA) and 4-column footer (Product, Legal, Community links)
- **Dedicated login page** (`/login`) — Standalone authentication page with CheckMyData.ai branding replacing the inline AuthGate form. Supports email/password and Google OAuth
- **About page** (`/about`) — Product mission, technology stack overview, and open-source philosophy
- **Contact page** (`/contact`) — Email channels (contact@checkmydata.ai, support@checkmydata.ai) and GitHub community links
- **Support page** (`/support`) — FAQ with expandable details, documentation links, and support channels
- **Branding assets** — Generated favicon.ico, icon-192.png, icon-512.png, apple-touch-icon.png, og-image.png (1200x630), and reusable `Logo.tsx` SVG component (`LogoMark` + `LogoFull` variants)
- **SEO infrastructure** — robots.txt (disallows /app and /dashboard), dynamic sitemap.xml via Next.js `sitemap.ts`, `metadataBase` on root layout, canonical URLs and OG/Twitter Card metadata on all pages

### Fixed
- **Authenticated user landing redirect** — Added `AuthRedirect` client component to the landing page so authenticated users visiting `/` are automatically redirected to `/app` instead of seeing the marketing page

### Changed
- **Custom Rules editor enlarged** — Rule edit/create modal widened from `max-w-lg` (512px) to `max-w-3xl` (768px) with a taller monospaced textarea (rows=12, min-h-200px) for comfortable markdown editing
- **Agent Learnings popup** — LearningsPanel converted from an inline accordion inside the sidebar to a centered `FormModal` popup (`max-w-3xl`) with 60vh scroll area, larger text, and roomier edit textareas
- **Sidebar forms → centered modals** — All 6 sidebar create/edit forms (Project, Connection, SSH key, Rule, Schedule, Dashboard) now open as centered pop-up modals instead of rendering inline in the sidebar
- **StageValidator configurable strictness** — Min/max row count checks can now fail (not just warn) via `strict_row_bounds` flag
- **SSH tunnel idle cleanup** — `SSHTunnelManager` now tracks last-used time per tunnel and closes idle tunnels (default 30min TTL)
- **Parallel batch queries** — `BatchService.execute_batch()` now runs queries concurrently (up to 4 parallel, configurable)
- **Expanded rule-based viz** — `VizAgent` now handles more cases without LLM calls: auto-detects pie/bar/line charts for common data shapes
- **Deprecated orchestrator decoupled** — `core/orchestrator.py` is no longer imported by any production code
- **Route restructure** — Main application moved from `/` to `/app`. Unauthenticated users see the landing page at `/` instead of a login form
- **AuthGate simplified** — Reduced from 293-line login form to a 42-line redirect guard that sends unauthenticated users to `/login`
- **Legal pages moved** — `/terms` and `/privacy` migrated from `(legal)` to `(marketing)` route group to share the common header/footer
- **401 redirect** — Session-expired handler in `api.ts` now redirects to `/login` instead of `/`
- **manifest.json** — Updated `start_url` to `/app`, added enhanced description

### Added
- **Adaptive step budget system** — Replaced the hard 10-iteration orchestrator ceiling with an adaptive step budget (default 25). The LLM is now informed when it's running low on steps via a step-budget-aware wrap-up prompt (`orchestrator_wrap_up_steps`). When exhausted, a final LLM synthesis call (`orchestrator_final_synthesis`) produces a coherent summary instead of a static "maximum steps reached" message.
- **Continuation protocol** — When the step limit is reached, the response includes `response_type: "step_limit_reached"` with `steps_used`, `steps_total`, and `continuation_context`. The frontend renders a "Continue analysis" button that lets users resume the analysis from where it left off.
- **Per-project and per-request step overrides** — Added `max_orchestrator_steps` column to the `Project` model and `max_steps` field to the chat request body. Resolution order: request `max_steps` > project `max_orchestrator_steps` > global `max_orchestrator_iterations`.
- **Consistent sub-agent iteration limits** — `KnowledgeAgent` and `InvestigationAgent` now use `settings.max_knowledge_iterations` and `settings.max_investigation_iterations` instead of hardcoded class constants. `MAX_SUB_AGENT_RETRIES` in the orchestrator uses `settings.max_sub_agent_retries`.
- **Orchestrator prompt efficiency guideline** — Added a tool-usage efficiency guideline to the orchestrator system prompt encouraging the LLM to combine related questions and parallelize independent tool calls.

### Fixed
- **Email service security and reliability hardening** (`backend/app/services/email_service.py`) — Fixed HTML injection vulnerability: all user-provided values (`display_name`, `project_name`, `inviter_name`, etc.) are now HTML-escaped via `html.escape()` before interpolation into email templates. Added retry with exponential backoff (1s, 2s, 4s) for transient Resend errors (429 rate-limit, 500 server error), max 3 retries. Moved `resend.api_key` assignment from every `_send()` call to `__init__()`. Email send results now log the Resend email ID for traceability. Added category tags (`welcome`, `invite`, `invite-accepted`) for Resend dashboard analytics.
- **ARQ worker crash** — `run_db_index` and `run_code_db_sync` worker tasks referenced non-existent service methods (`set_indexing_status_standalone`, `index_connection`, `run_sync_standalone`). Rewrote both to use `DbIndexPipeline` and `CodeDbSyncPipeline` with proper session management. Fixes #128
- **ReadinessBanner stale state** — Banner showing "index outdated" from a previous project was never cleared on project switch. Now resets `staleInfo` to null when the new project is not stale. Fixes #129
- **WrongDataModal empty connection_id** — Investigation form sent `connection_id: ""` when no DB connection was selected, causing 422 errors. Now validates connection and shows user-friendly toast. Fixes #130
- **useGlobalEvents null workflow_id crash** — `toLogEntry` called `.slice()` on potentially null `workflow_id`, crashing SSE event processing. Added null-safe fallback. Fixes #131
- **Traceback logging in task callbacks** — 5 files passed exception instances to `exc_info=` in asyncio task done callbacks where `sys.exc_info()` is empty. Changed to explicit `(type, value, traceback)` tuples for reliable stack traces. Fixes #132
- **chat.py missing ConnectionConfig import** — Added `TYPE_CHECKING` import for `ConnectionConfig`, resolving ruff F821 and mypy name-defined errors. Fixes #133
- **Ruff lint violations** — Resolved all E501 (line too long) and I001 (import sorting) across `chat.py`, `task_queue.py`, `main.py`, `email_service.py`. `ruff check app/` now passes clean. Fixes #134
- **Logout state leak** — Sign-out now resets all Zustand stores (app, notes, log, task) preventing previous user's chat messages and project data from persisting in memory. Fixes #135
- **Knowledge agent raw tool fallback** — When max iterations exhausted, fallback now uses the last assistant message instead of raw tool output. Fixes #136
- **task_queue.py mypy regression** — Fixed `exc_info` tuple type by adding explicit None guard on `t.exception()`. Fixes #137
- **SSE premature connected flag** — Removed eager `setConnected(true)` after subscription setup; connected state now only set on first received event. Fixes #138
- **Orchestrator shared SQL state** — Per-request SQL results (`_last_sql_result`) scoped per `workflow_id` to prevent data leakage between concurrent requests. Fixes #139

### Added
- **Design system documentation** (`DESIGN_SYSTEM.md`) — Comprehensive visual guide covering semantic color tokens, typography scale, spacing, border-radius, shadows, icons, button variants, form inputs, cards, modals, tooltips, toasts, status indicators, animations, responsive rules, and accessibility guidelines
- **Frontend design system skill** (`.cursor/skills/frontend-design-system/SKILL.md`) — Cursor agent skill that enforces design system compliance on all future frontend work
- **Celery worker infrastructure** (`backend/app/worker.py`, `backend/app/core/task_queue.py`, `backend/app/core/cache.py`) — Redis-backed task queue with shared cache layer for background job processing

### Changed
- **Full design system migration** (68 frontend files) — Migrated all raw Tailwind palette classes (`zinc-*`, `blue-*`, `red-*`, `emerald-*`, `amber-*`, `purple-*`, etc.) to semantic design tokens (`surface-*`, `text-*`, `border-*`, `accent`, `success`, `error`, `warning`, `info`). Zero raw palette classes remain in component files
- **Typography scale enforcement** — Eliminated all off-scale font sizes: `text-[8px]`/`text-[9px]` → `text-[10px]`, `text-[11.5px]` → `text-[11px]`, `text-[12px]`/`text-[13px]` → `text-sm`, legal page h1 `text-3xl` → `text-2xl`
- **Card/panel border-radius standardization** — All card and panel containers now use `rounded-xl`; form inputs use `rounded-lg`; modals use `rounded-lg`
- **Modal accessibility** — OnboardingWizard now has `role="dialog"`, `aria-modal="true"`, `aria-labelledby`, focus trap, and Escape-to-close. WrongDataModal updated with `aria-labelledby` and correct shadow level
- **Toast styling** — Success/error/info toast variants now use semantic tokens instead of raw palette colors
- **Button focus rings** — ConfirmModal Cancel/Confirm buttons now have `focus-visible:ring` styles
- **Shadow standardization** — Eliminated `shadow-2xl` (modals → `shadow-xl`), `shadow-md` (LogPanel toggle → `shadow-lg`)
- **Batch service refactored** for Celery task queue support with improved error handling

### Fixed
- **Missing ARIA labels** — Added `aria-label` to icon-only buttons in InviteManager, LearningsPanel, ScheduleManager, NoteCard, DashboardBuilder, AccountMenu, LlmModelSelector, and OnboardingWizard
- **Missing `transition-colors`** — Added smooth color transitions to interactive elements in StageProgress, Sidebar, NotificationBell
- **ActionCard `aria-expanded`** — Expand/collapse button now correctly announces its state to screen readers
- **ConfirmModal typing input** — Added `aria-label` for the confirmation phrase input
- **SessionContinuationBanner invalid tokens** — Fixed references to non-existent tokens (`text-text-2`, `bg-border`) → valid semantic tokens
- **Test assertions updated** — VerificationBadge and ConfirmModal tests updated to match semantic token class names

### Added
- **Transactional emails via Resend** (`backend/app/services/email_service.py`) — Three email types: welcome email on registration, invite notification when a project owner invites a collaborator, and acceptance confirmation when an invite is accepted. Uses the Resend Python SDK with `asyncio.to_thread()` for async compatibility. Idempotency keys prevent duplicate sends. Gracefully no-ops when `RESEND_API_KEY` is not configured. New env vars: `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `APP_URL`
- **Session rotation** (`backend/app/services/session_summarizer.py`) — Automatic context-aware session rotation when chat history approaches the context window limit. Summarizes the old session via LLM, creates a new session with a continuation banner linking back to the original. Frontend `SessionContinuationBanner` component shows the transition. Cost estimate endpoint now includes `rotation_imminent` flag. Configurable via `SESSION_ROTATION_ENABLED`, `SESSION_ROTATION_THRESHOLD_PCT`, `SESSION_ROTATION_SUMMARY_MAX_TOKENS`
- **Context usage tracking in AgentResponse** — `context_usage_pct` field added to `AgentResponse` so the frontend can display how much of the context window has been consumed
- **Connection health auto-refresh** — `ConnectionHealth` component now auto-refreshes status periodically and shows more detailed health info
- **ChatMessage copy-all button** — New button on chat messages to copy the entire message content
- **GeoIP two-tier cache** (`backend/app/services/geoip_cache.py`) — In-memory LRU (100k entries, ~20MB) + SQLite persistent storage (`data/geoip_cache.db`, WAL mode, `WITHOUT ROWID`) for IP geolocation results. Eliminates redundant lookups across requests and survives process restarts. Handles millions of unique IPs. Batch operations deduplicate IPs and use batch SQL reads/writes. Configurable via `GEOIP_CACHE_ENABLED`, `GEOIP_CACHE_DIR`, `GEOIP_MEMORY_CACHE_SIZE` env vars
- **Data Processing meta-tool (`process_data`)** — Orchestrator tool that enriches query results with derived data between query steps. Enables multi-step analysis workflows (e.g., query DB for IPs, convert to countries, filter, aggregate). Supports chaining multiple operations sequentially
- **IP-to-country enrichment (`ip_to_country`)** — Offline GeoIP resolution using `geoip2fast` (MaxMind GeoLite2 database). Converts IP address columns to ISO country codes and country names with no external API calls
- **Phone-to-country enrichment (`phone_to_country`)** — Offline E.164 dialing code prefix resolution (~250 countries/territories) with Canadian area code disambiguation for US/CA differentiation within NANP +1 zone
- **In-memory aggregation (`aggregate_data`)** — Groups enriched data by one or more columns and computes `count`, `count_distinct`, `sum`, `avg`, `min`, `max`, `median`. **Multiple functions per column supported** (e.g., `amount:sum,amount:avg,*:count`). Optional `sort_by` / `order` params for controlling result ordering
- **Row filtering (`filter_data`)** — Post-enrichment row filtering by column value. Supports operators: `eq`, `neq`, `contains`, `not_contains`, `gt`, `gte`, `lt`, `lte`, `in`. Can exclude empty/null values with `exclude_empty`
- **`count_distinct` aggregation** — Counts unique non-null values in a column within each group (e.g., unique users per country)
- **`median` aggregation** — Computes median value for numeric columns within each group
- **GeoIPService** (`backend/app/services/geoip_service.py`) — Singleton service for offline IP geolocation lookups with graceful fallback when the library is unavailable
- **PhoneCountryService** (`backend/app/services/phone_country_service.py`) — Singleton service for offline phone number to country resolution via E.164 dialing codes, including Canadian area code disambiguation
- **DataProcessor** (`backend/app/services/data_processor.py`) — Pluggable data transformation engine that operates on `QueryResult` objects with four operations: `ip_to_country`, `phone_to_country`, `aggregate_data`, `filter_data`
- **Complex pipeline support** — `process_data` registered as a valid stage tool in `QueryPlanner` and `StageExecutor` for multi-stage queries (up to 10 stages). Stage executor parses structured JSON from `input_context` with fallback heuristics and emits fine-grained progress events
- **Sequential guard for `process_data`** — When `process_data` appears among parallel tool calls, the orchestrator forces sequential execution to prevent race conditions on shared `_last_sql_result` state
- **Aggregation visualization** — VizAgent is automatically triggered after `aggregate_data` to produce charts/tables for aggregated results
- **Cross-message enriched data persistence** — Enriched `QueryResult` survives across conversation turns for 5 minutes, enabling follow-up questions without re-running the full enrichment pipeline
- **Orchestrator iteration limit raised to 10** — Supports complex multi-enrichment workflows (e.g., dual-query call+SMS analysis with ip_to_country + phone_to_country + aggregate_data for each)

### Fixed
- **Google OAuth 403 on cross-origin** — CSRF double-submit cookie check in `/api/auth/google` now skips verification when the cookie is absent (cross-origin setup where frontend and API are on different domains). The nonce parameter already provides replay protection for the programmatic GIS callback flow
- **Heroku backup skip** — `BackupManager` now detects Heroku (`DYNO` env var) and skips `pg_dump` for managed Postgres, recommending `heroku pg:backups` instead
- **Noisy orchestrator context messages** — Replaced verbose SSE "thinking" events for context usage with quieter log-level messages to reduce UI clutter
- **LLM error formatting** — Improved error message formatting in LLM error classes
- **Registration race condition** — Concurrent duplicate email registrations now caught by DB `IntegrityError` and returned as 409 instead of 500
- **Invite accept commit on early return** — `accept_invite` now commits invite status change when user is already a project member, preventing the update from being silently rolled back
- **PATCH project response missing user_role** — `update_project` now returns a full `ProjectResponse` with `user_role` instead of the raw ORM object
- **Chat feedback learning trigger** — Negative feedback learning now triggers based on the clamped rating value instead of the raw request value, ensuring ratings like -2 or -5 still fire the learning pipeline
- **Reconnect handler connection leak** — `reconnect_connection` now always calls `connector.disconnect()` in a `finally` block, preventing connection/tunnel leaks on successful health checks
- **MCP connector TypeError on health check** — Reconnect and test-connection endpoints now gracefully handle MCP connections that don't support the `DatabaseAdapter` interface
- **Session rename title validation** — `SessionUpdate.title` now enforces `min_length=1` and `max_length=255` to prevent empty or oversized session titles
- **useRestoreState access detection** — `isAccessError` now detects permission errors by matching actual API error messages instead of just HTTP status code strings
- **Missing model imports** — Added 5 missing models (`BatchQuery`, `DataBenchmark`, `Dashboard`, `DataValidationFeedback`/`DataInvestigation`, `SessionNote`) to `models/__init__.py` for consistent mapper registration
- **Integration test auth for /health/modules** — Tests for the authenticated `GET /api/health/modules` endpoint now use `auth_client` instead of unauthenticated `client`
- **Performance smoke test limit for external API** — `test_models_list_latency` now uses a 2-second limit appropriate for the external OpenRouter API call instead of the 300ms internal-only limit
- **Mobile sidebar missing Dashboards** — Added Dashboards section to mobile sidebar drawer, matching desktop feature parity
- **DashboardBuilder JSON.parse crash** — Wrapped `visualization_json` parse in try/catch to prevent builder crash on malformed data
- **Investigation IDOR** — `get_investigation` and `confirm-fix` endpoints now verify the investigation's connection belongs to the requested project, preventing cross-project data access
- **SQL safety guard bypass** — UPDATE pattern now matches qualified table names (`schema.table`, `"schema"."table"`) and added MERGE/UPSERT DML patterns to read-only guard
- **Backend container runs as root** — Dockerfile.backend now creates a non-root `appuser` and runs the application with reduced privileges
- **Auth store localStorage consistency** — `storeAuth` now uses the safe-storage module matching the rest of the auth store, preventing partial state on Safari private mode
- **Pipeline end event not emitted** — Complex query and pipeline resume paths now emit `pipeline_end` event, preventing SSE streams from hanging indefinitely
- **SQL agent connector leak** — Connector cache now capped at 32 entries with LRU eviction and stale connector detection, preventing unbounded connection growth
- **Session title generation MissingGreenlet** — `generate_session_title` now uses explicit async query instead of triggering lazy-loaded relationship
- **Chat search LIKE injection** — Search term `%`, `_`, `\` characters now escaped before building LIKE pattern
- **WebSocket error information leak** — Error handler now sends generic message instead of raw exception string
- **SSE event regex mismatch** — Frontend SSE parser now matches hyphenated event names (e.g., `pipeline-end`)
- **ChatInput max length mismatch** — Frontend char limit raised from 4000 to 20000 to match backend
- **ChatMessage note state not reactive** — Note saved indicator now uses reactive Zustand subscription
- **Learning IDOR** — `update_learning` now verifies ownership before mutating, preventing cross-connection learning edits
- **MongoDB URI credential encoding** — Username and password now URL-encoded with `quote_plus` to handle special characters
- **SSH tunnel race condition** — Per-key asyncio locks prevent concurrent tunnel creation for the same config
- **ClickHouse password in process list** — Exec templates now pass password via environment variable instead of CLI argument
- **SSH key delete without user_id** — `delete()` now called with `user_id` for ownership verification consistency
- **Schedule pagination** — `list_schedules` and `get_history` endpoints now accept `skip`/`limit` query params
- **Alert conditions validation** — `alert_conditions` JSON validated as array with max_length; `notification_channels` capped
- **Result summary size cap** — Schedule run results truncated to 50 rows if JSON exceeds 1MB
- **Benchmark query unbounded** — `get_all_for_connection` now limited to 500 results
- **OpenRouter model fetch contention** — Double-check locking pattern reduces lock contention during cache misses
- **Connection service default limit** — `list_by_project` default reduced from 2000 to 200
- **Test connection error sanitization** — Error messages truncated to 500 chars to prevent internal detail leaks
- **Input validation hardening** — Added `max_length` to `LearningUpdate.lesson`, `SshKeyCreate.passphrase`, `mcp_env` size limits
- **Orchestrator fire-and-forget warning** — `ensure_future` callback now retrieves exceptions to suppress "Task exception was never retrieved" warnings
- **Default rules protection** — Default rules (system-generated) now return 403 on update/delete attempts, preventing accidental corruption
- **Shared notes access broken** — `get_note` and `execute_note` now use `_require_note_access` which allows project members to access shared notes (previously always returned 403)
- **NoteCard comment editing for non-owners** — Comment section now read-only for non-owners, preventing guaranteed 403 failures
- **Viz endpoint DoS** — `RenderRequest` rows capped at 10K, `ExportRequest` at 50K, columns at 500 to prevent server OOM
- **Dashboard update/delete membership check** — Both endpoints now verify project membership before checking creator ownership
- **Session notes unbounded queries** — `_find_similar` capped at 100 candidates, `get_notes_for_context` capped at 200 with 50-note default return
- **Rules rate limiting** — Added rate limits to `list_rules` (60/min) and `update_rule` (20/min)
- **Dashboard refresh parallelized** — `handleRefreshAll` now uses `Promise.allSettled` instead of sequential awaits
- **DashboardBuilder noteMap memoization** — `noteMap` wrapped in `useMemo` to prevent needless re-renders
- **Frontend input maxLength** — Added maxLength to RulesManager name/content, DashboardBuilder title inputs
- **ChartRenderer unknown type fallback** — Shows descriptive message instead of blank rectangle for unsupported chart types

### Security
- **Auth register error sanitization** — Register endpoint no longer exposes internal ValueError messages; returns static "already exists" message while logging details server-side
- **Rate limits on write endpoints** — Added rate limits to 7 previously unprotected mutation endpoints (PATCH projects, PATCH/DELETE sessions, generate-title, feedback, mark notification read, delete SSH key)
- **Probe service SQL injection hardening** — Tightened `_VALID_TABLE_RE` regex to reject quote characters; added `_quote_identifier()` with proper double-quote escaping per SQL standard
- **WebSocket input validation** — Chat WebSocket handler now validates incoming JSON with `WsChatMessage` Pydantic model (enforces message length, provider/model max_length)
- **Credentials cleanup** — Deleted local `notes.md` containing plaintext DB password and SSH private key (never committed to git history)

### Fixed
- **LLM health checks activated** — `start_health_checks()` now called on app startup; failed providers auto-marked unhealthy and skipped in fallback chain until recovered
- **Connector query result row cap** — All 4 DB connectors now cap results at 10,000 rows with `truncated` flag, preventing OOM on large result sets
- **useRestoreState race condition** — Sequence counter prevents stale restore data from overwriting user's active project selection during rapid switching
- **Misleading reconnect banner** — ChatPanel connection-down banner now says "Click Retry to reconnect" instead of the inaccurate "Attempting reconnect..."
- **Form input length limits** — Added maxLength to all text inputs in OnboardingWizard and ConnectionSelector (hosts, ports, credentials, URLs, commands)
- **Connector query timeout** — All connectors now use `settings.query_timeout_seconds` (default 30s) instead of hardcoded 120s
- **Workflow tracker synchronization** — `subscribe()` and `unsubscribe()` now async and acquire `_lock`, matching `_broadcast`'s locking discipline
- **Error boundary logging** — Both ErrorBoundary and SectionErrorBoundary now log caught errors with component stack via `componentDidCatch`
- **WebSocket token usage tracking** — WebSocket chat path now records LLM token usage via UsageService, matching HTTP `/ask` and `/ask/stream` endpoints (costs were previously untracked for WS users)
- **Toast notification cap** — Toasts limited to 5 max; oldest evicted when exceeded (prevents screen flooding during network failures)
- **Unbounded message loading** — `ChatService.get_session()` no longer eagerly loads all messages via `selectinload`; messages now fetched with DB-level LIMIT/OFFSET
- **SSH tunnel cleanup on connection delete** — `ConnectionService.delete()` now closes associated SSH tunnels across all connector types, preventing tunnel accumulation
- **localStorage Safari compatibility** — All localStorage access across 9 files wrapped in try/catch to prevent crashes in Safari private browsing mode
- **JWT expiry zombie state** — `scheduleRefresh` now triggers immediate logout with toast when token is already expired, instead of silently returning
- **WrongDataModal focus trap** — Tab key now cycles within the modal when open, preventing keyboard users from tabbing into background content
- **SSE stream deduplication** — `ConnectionHealth` components now use a shared event bus instead of each opening its own SSE stream to `/workflows/events`
- **Connector pool leak** — All 4 DB connectors (Postgres, MySQL, MongoDB, ClickHouse) now close existing pool/client in `connect()` before creating new ones, preventing connection leaks on repeated connect calls
- **Silent exceptions in sql_agent.py** — Added `logger.debug(exc_info=True)` to 13 previously silent `except` blocks in context-loading helpers, making failures diagnosable from logs
- **ConnectionHealth loading state** — Component now shows pulsing indicator during initial health check instead of immediately displaying "unknown" status
- **Accessibility** — Added `aria-label` attributes to 3 inputs in `ClarificationCard` and `MetricCatalogPanel` that only had placeholder text

### Added
- **Frontend API retry** — GET/HEAD requests automatically retry up to 2 times on network errors and 502/503/504 with exponential backoff; mutation methods (POST/PATCH/DELETE) never retry
- **TTLCache utility** — Generic TTL + LRU cache class (`app/core/ttl_cache.py`) with bounded size and time-based expiry
- **Safe storage utility** — `safe-storage.ts` module with try/catch-wrapped localStorage helpers
- **SSE event bus** — Local pub/sub (`broadcastEvent`/`onEvent`) in `sse.ts` for sharing SSE events without duplicate streams
- **Custom 404 page** — Branded `not-found.tsx` with dark theme styling and link back to home
- **Focus refresh** — `useRefreshOnFocus` hook re-fetches projects, connections, and sessions when browser tab regains focus (throttled to once per 30 seconds)

### Performance
- **Agent cache LRU eviction** — `sql_agent` and `knowledge_agent` caches now use TTLCache with max_size=128, preventing unbounded memory growth over long runtimes
- **Lazy-loaded react-markdown** — `ChatMessage.tsx` and `SQLExplainer.tsx` now use `next/dynamic` to load `react-markdown` on demand as a separate chunk

### Changed
- CI coverage threshold raised from 69% to 72%
- **Chat feedback redesign** — Removed quick-action chips, FollowupChips, DataValidationCard, and WrongDataModal from chat messages. Thumbs up/down now record data validation and thumbs down auto-triggers agent investigation in chat
- **Sidebar "+New" redesign** — Moved all "+New" buttons from section content into section header "+" icons that appear only when expanded. Applies to Projects, Connections, Chat History, Rules, Schedules, and Dashboards

### Security
- **KnowledgeAgent cache isolation** — Fixed critical cross-project data leakage where cached knowledge could bleed between projects (single-slot cache → dict keyed by project_id)
- **MCP connection IDOR** — Added project ownership check before using MCP connections in orchestrator
- **SafetyGuard on diagnostic queries** — Investigation agent `run_diagnostic_query` now validates SQL through SafetyGuard before execution
- **SafetyGuard on schedule run-now** — Manual schedule execution now applies the same safety checks as the cron scheduler
- **Rate limiting** — Added rate limits to `/visualizations/render`, `/exploration`, `/semantic-layer`, `/reconciliation`, `/temporal` endpoints

### Fixed
- **Build type error** — Fixed TypeScript build failure in ChatSessionList.tsx: added proper type assertions for metadata fields after Record<string, unknown> migration
- **Health modules auth** — /api/health/modules now requires authentication, preventing unauthenticated infrastructure reconnaissance
- **Session messages pagination** — GET /sessions/{id}/messages now supports limit/offset (default 500, max 2000) to prevent unbounded responses
- **Knowledge cache TTL** — KnowledgeAgent and SQLAgent now expire cached project knowledge after 5 minutes, preventing stale data after DB/schema updates
- **Query timeouts** — MySQL and ClickHouse connectors now enforce 120s query timeout via asyncio.wait_for, preventing pool exhaustion from long-running queries
- **Connector disconnect safety** — All 6 connectors (postgres, mysql, mongodb, clickhouse, mcp, ssh_exec) now use try/finally in disconnect() to always clear handles even when teardown throws
- **Keyboard shortcut conflict** — Removed duplicate Cmd/Ctrl+K handler from ChatInput; ChatSearch now exclusively owns the shortcut
- **Double-submit guards** — ConnectionSelector handleUpdate/handleIndexDb/handleSync and ScheduleManager toggle now prevent duplicate API calls on rapid clicks
- **useRestoreState race** — Added cancellation flag to prevent stale async restore results from overwriting store after unmount or auth change
- **ProjectSelector race** — Added sequence counter to discard out-of-order API responses when rapidly switching projects
- **Health endpoint** — /api/health now verifies DB connectivity (SELECT 1), returns 503 when database is unreachable
- **Graceful shutdown** — Indexing and sync background tasks are now cancelled during app shutdown
- **seedActiveTasks race** — useGlobalEvents checks active flag before writing to store, preventing stale seed after disconnect
- **Markdown image blocking** — ChatMessage and SQLExplainer now block markdown img tags to prevent arbitrary external image requests
- **Suggestion stale closure** — ChatPanel suggestion reset now depends on activeProject?.id, ensuring suggestions reload on project switch
- **ConnectionHealth feedback** — Reconnect failure now shows error toast instead of silently swallowing errors
- **Silent exceptions** — Added debug logging to remaining silent except blocks (WebSocket send, OpenRouter error body, tunnel introspection)
- **Input validation** — Added max_length constraints to ConnectionCreate (10+ fields) and ProjectUpdate (10 fields)
- **localStorage quota safety** — Wrapped localStorage.setItem calls in auth-store and app-store with try/catch to handle QuotaExceededError gracefully
- Recreated backend venv to fix stale shebangs from old project path
- **InsightFeedPanel** now shows "Couldn't load insights" with Retry when API fails (previously showed misleading empty state)
- **DashboardList** now shows "Couldn't load dashboards" with Retry when API fails (previously showed misleading empty state)
- **ConnectionSelector** now shows "No connections yet" empty state when no connections exist
- **VizRenderer** now shows "Visualization data unavailable" instead of rendering nothing when payload is missing
- **SSE stream completion guard** — Chat stream now fires `onError` if server ends without result/error event, preventing stuck loading state
- **DataValidationCard** — Removed premature optimistic `setVerdict` before API confirmation; UI only updates on success
- **AccountMenu** — Added Escape key handler for keyboard dismissal
- **RetryStrategy** — Fixed empty repair hints when COLUMN_NOT_FOUND has no suggested columns
- **Sidebar callbacks** — Replaced 11 inline lambdas with stable useCallback refs to prevent unnecessary child effect re-runs
- **Notes store** — `loadNotes` failure now shows toast error instead of silent empty state
- **Silent exceptions** — Added debug logging to 10+ previously silent `except: pass` blocks across chat, connectors, and agent modules
- **Accessibility** — Added dialog semantics to BatchRunner, aria-labels to icon-only buttons and form inputs across 6 components
- **Performance** — Narrowed Zustand selectors in 17+ components to prevent full-store re-renders
- **test_alembic.py** — use `sys.executable -m alembic` instead of bare `alembic` CLI to avoid picking up system Python outside venv

### Tests
- batch_service.py: 46% -> 100% coverage (9 new tests for execute_batch)
- code_db_sync_service.py: 55% -> 93% coverage (39 new tests — CRUD, status helpers, runtime enrichment, formatting)
- connection_service.py: 69% -> 99% coverage (20 new tests — test_ssh full flow, to_config error paths, update extended fields, pagination)
- project_overview_service.py: 67% -> 93% coverage (24 new tests — save_overview, _split_overview_sections, _hash_section, notes section, edge cases)
- viz/export.py: 68% -> 100% (xlsx export test), viz/utils.py: 83% -> 100% (serialize_value edge cases)
- agent_learning_service.py: 66% -> 87% (53 new tests — CRUD, fuzzy dedup, decay, compile_prompt, priority score)
- benchmark_service.py: 66% -> 100% (24 new tests — find/create/confirm/flag_stale, normalize, edge cases)
- db_index_service.py: 69% -> 100% (48 new tests — upsert, delete, index_age, is_stale, indexing_status, detail edge cases)
- Overall backend coverage: 68.78% -> 72.63%

### Added
- Open-source repository documentation (CONTRIBUTING, ARCHITECTURE, API, etc.)
- GitHub issue templates and PR template
- MIT License
- **Foundation Layer: Data Graph** — unified metrics registry with auto-discovery from DB index, relationship mapping, and graph queries (`/api/data-graph/`)
- **Foundation Layer: Insight Memory** — persistent store for discovered findings with lifecycle management (active → confirmed/dismissed/resolved), deduplication, and confidence decay (`/api/insights/`)
- **Foundation Layer: Trust Layer** — confidence scoring, provenance tracking, and freshness labels for every insight (`TrustService`, `TrustedInsight`)
- New models: `MetricDefinition`, `MetricRelationship`, `InsightRecord`, `TrustScore`
- Frontend `InsightFeedPanel` component with severity filtering, confidence badges, and insight lifecycle actions (confirm/dismiss/resolve/investigate)
- **Autonomous Insight Feed Agent** — proactive data source scanning, auto-discovers trends/outliers/patterns from DB index, LLM-powered deep analysis, stores findings in Memory Layer (`InsightFeedAgent`, `/api/feed/`)
- **Anomaly Intelligence Engine** — upgrades `DataSanityChecker` with root cause analysis, business impact scoring, severity classification, recommended actions, and confidence. Replaces basic warning text with rich `AnomalyReport` objects (`AnomalyIntelligenceEngine`, `AnomalyReportCard`)
- New API endpoints: `POST /api/data-validation/anomaly-analysis` (ad-hoc analysis), `POST /api/data-validation/anomaly-scan/{connection_id}` (table-level scan)
- SQL Agent now automatically stores critical/warning anomalies as insight records in Memory Layer
- Probe Service enriched with anomaly intelligence reports per table
- Frontend `AnomalyReportCard` component with expandable root cause, impact, and action details
- **Opportunity Detector** — finds high-performing segments, conversion gaps, undermonetized users, and growth-potential channels with impact estimates (`OpportunityDetector`, `OpportunityCard`)
- New API endpoint: `POST /api/feed/{project_id}/opportunities/{connection_id}` (opportunity scan with auto-store to insights)
- **Loss Detector** — finds revenue leaks, funnel drop-offs, spend inefficiency, declining trends, and high-churn segments with monetary quantification (`LossDetector`, `LossReportCard`)
- New API endpoint: `POST /api/feed/{project_id}/losses/{connection_id}` (loss scan with auto-store to insights)
- **Insight → Action Engine** — transforms every insight (anomaly, opportunity, loss) into a concrete recommended action with expected impact %, priority, effort, prerequisites, and risks (`ActionEngine`, `ActionRecommendation`, `ActionCard`)
- **Cross-Source Reconciliation Engine** — compares data between two connections: row counts, aggregate values, schemas, and key overlap. Detects missing records, value mismatches, schema divergence. Stores critical discrepancies as insights. (`ReconciliationEngine`, `ReconciliationCard`, `/api/reconciliation/`)
- **Semantic Layer Auto-Build** — auto-discovers metrics from DB index entries, infers aggregation (SUM/COUNT/AVG), units, and categories, normalizes across connections via canonical name mapping (70+ business metric aliases), and links equivalent metrics in the Data Graph. Browsable metric catalog with search and category filters. (`SemanticLayerService`, `MetricCatalogPanel`, `/api/semantic-layer/`)
- **Query-less Exploration** — autonomous investigation engine: user says "What's wrong?" and the system scans insights, anomalies, opportunities, losses, reconciliation discrepancies, and data health to compile a prioritized investigation report with findings sorted by severity. (`ExplorationEngine`, `ExplorationReport`, `POST /api/explore/`)
- **Temporal Intelligence Engine** — pure-Python time series analysis: linear trend detection with R² fit quality, seasonality detection via autocorrelation on detrended data (weekly/monthly/quarterly/yearly), temporal anomaly detection adjusted for trend, and cross-series lag/lead detection via cross-correlation. (`TemporalIntelligenceService`, `TemporalReport`, `/api/temporal/`)
- New API endpoint: `GET /api/insights/{project_id}/actions` (generate prioritized action recommendations from active insights)
- BACKLOG.md for iterative development tracking

### Fixed
- **Sidebar popup overflow** — NotificationBell dropdown, AccountMenu, and Tooltip now render via React portals (`PopoverPortal`) to escape sidebar `overflow-hidden`, preventing clipping on desktop collapsed/expanded states
- **Charts missing in Saved Queries** — NoteCard now renders `VizRenderer` (bar/line/pie/scatter charts) from `visualization_json` in a collapsible "Chart" section
- **Refresh-to-chat** — Clicking "Refresh" on a saved query now posts the refreshed result as a message in the currently active chat session (with `[Refreshed]` prefix)
- **Critical: Router prefix duplication** — Sprint 1 routes (reconciliation, semantic-layer, explore, temporal) had double-prefixed paths (e.g. `/api/reconciliation/reconciliation/...`) causing 404s from frontend. Removed redundant router-level prefix.
- **Security: Cross-project insight access** — confirm/dismiss/resolve insight endpoints now verify the insight belongs to the target project before mutation, preventing cross-project data manipulation.
- **Feed API empty responses** — `scan_opportunities` and `scan_losses` now return `insights_stored: 0` when no DB entries exist, matching frontend DTO expectations.
- **Next.js viewport metadata deprecation** — moved `themeColor` and `viewport` from `metadata` export to proper `viewport` export per Next.js 15 API, eliminating build warnings.
- **Float conversion safety** — added `_safe_float` utility in action_engine and exploration_engine to handle `None`, non-numeric, and string confidence values without crashing.
- **Reconciliation schema handling** — `reconcile_schemas` now handles `None` column lists gracefully with `set(schema.get(table) or [])`.
- **Feed HTTPException consistency** — replaced inline `from fastapi import HTTPException` with top-level import and keyword args for consistency.

### Changed
- Test coverage increased from 68.90% to 71.03%
- Added integration tests for Sprint 1 route path reachability (reconciliation, semantic-layer, explore, temporal)
- Added integration test for cross-project insight access prevention
- Added unit tests for `_safe_float` edge cases and `None`/non-numeric confidence handling

## [0.10.0] - 2026-03-22

### Security
- Path traversal protection via `validate_safe_id` on filesystem-facing params
- Project creation uniqueness check (owner_id + name) returns 409 on duplicates
- Audit logging on auth routes, repo mutations, and data validation
- SQL identifier quoting in probe_service to prevent injection
- Rate limiting on all mutating endpoints
- Security headers middleware (X-Content-Type-Options, X-Frame-Options, etc.)
- Command injection fix in subprocess calls
- Input validation with Pydantic Literal types across all routes

### Fixed
- VectorStore shutdown cleanup (close ChromaDB client)
- Stale git lock file cleanup on app shutdown
- Silent exception handling replaced with proper logging across 15+ locations
- Race condition in VectorStore collection access (threading.Lock)
- Invite acceptance atomicity with begin_nested transaction
- MongoDB connection timeout configuration
- N+1 queries in project_overview_service and batch_service
- Frontend unmounted setState guards on 18+ components
- Silent .catch blocks replaced with toast notifications

### Added
- Configurable timeouts: model_cache_ttl, health_degraded_latency, ssh_connect/command
- Database pool_timeout configuration
- Pagination on list_repositories endpoint
- aria-live regions for streaming chat and batch progress
- Cmd/Ctrl+K keyboard shortcut to focus chat input
- React.memo + useCallback optimization on ChatSessionList
- DataTable row cap (500) with "show all" toggle
- LearningsPanel item cap (200)
- DataValidationCard maxLength + aria-label on inputs
- Accessibility: skip-to-content, focus traps, keyboard navigation

### Changed
- Background task error logging via add_done_callback
- Moved hardcoded timeouts to centralized config

## [0.1.0] - 2026-03-15

### Added
- Initial release
- Multi-agent chat system (Orchestrator, SQL, Knowledge, Viz agents)
- Database connectors (PostgreSQL, MySQL, ClickHouse, MongoDB)
- SSH tunnel support
- Git repository indexing with ChromaDB RAG
- Natural language to SQL translation
- Automatic visualization (tables, charts)
- Batch query execution
- Dashboard creation
- Custom validation rules
- Team collaboration with invitations
- Google OAuth integration
- Onboarding wizard
- Demo project setup
