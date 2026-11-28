import base64
import logging
from dataclasses import dataclass
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.embedder import BUNDLED_EMBEDDING_MAX_TOKENS, BUNDLED_EMBEDDING_MODEL


@dataclass(frozen=True)
class AgentSettingsView:
    """Immutable, typed grouping of agent-related thresholds.

    Provides a single named-tuple-like surface so consumers can pass
    ``settings.agent`` around instead of importing the full ``Settings``
    object. The fields are populated lazily via :pyattr:`Settings.agent`.
    """

    max_orchestrator_iterations: int
    agent_wall_clock_timeout_seconds: int
    max_parallel_tool_calls: int
    max_sub_agent_retries: int
    max_sql_iterations: int
    max_mcp_iterations: int
    max_knowledge_iterations: int
    max_investigation_iterations: int
    agent_emergency_synthesis_pct: float
    history_tail_messages: int
    router_last_turn_char_limit: int
    history_db_load_limit: int
    synthesis_data_token_budget_pct: float
    pipeline_run_ttl_days: int
    max_stage_retries: int
    max_pipeline_replans: int
    pipeline_max_parallel_stages: int
    pipeline_max_wall_seconds: int
    llm_result_preview_rows: int
    answer_validator_enabled: bool
    learning_weight_confidence: float
    learning_weight_confirmed: float
    learning_weight_applied: float
    insight_ttl_days_low: int
    insight_ttl_days_warning: int
    insight_ttl_days_critical: int


_config_logger = logging.getLogger(__name__)

# Environments treated as non-production. The production secret guard fails *closed*
# (F-AUTH-11): any environment NOT in this allow-list — including unset/empty, a typo,
# "staging" used as prod, "live", "prod-eu" — is treated as production and must pass
# the secret checks. Only these explicit dev/test names relax them.
_SAFE_ENVIRONMENTS = frozenset({"development", "dev", "test", "testing", "local", "ci"})


#: Connections the vector store's own psycopg pool opens, derived exactly as
#: `PgVectorStore` derives it (`pgvector_store.py:87`). Duplicated deliberately rather
#: than imported: importing the store here would pull psycopg into every config load,
#: and ``tests/unit/test_connection_budget_fits_the_pooler.py`` pins the two
#: expressions against each other so they cannot drift.
def _pgvector_pool_size(pool_size: int) -> int:
    return max(2, pool_size // 2)


def worst_case_connections_per_process(*, pool_size: int, overflow: int) -> int:
    """Every database connection one process can hold at once.

    Two pools, and the second is the one that was invisible: `PgVectorStore` builds its
    own psycopg pool inside the store rather than beside the SQLAlchemy engine, so the
    arithmetic lived in three files that never referred to each other. On 2026-09-09 that
    added up to 17 per process against a pooler that allows 15 in total.
    """
    return pool_size + overflow + _pgvector_pool_size(pool_size)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "CheckMyData.ai"
    # Fail closed (F-AUTH-11 / S-04): the default is "production" so an unset,
    # empty, or mistyped ENVIRONMENT keeps the production secret guards active
    # (see _validate_production_secrets). Local dev/test must opt in explicitly
    # (ENVIRONMENT=development — set in .env.example, copied by `make setup`).
    environment: str = "production"
    debug: bool = False
    sql_echo: bool = False

    database_url: str = "sqlite+aiosqlite:///./data/agent.db"

    # Connection pool settings
    #: What the connection pooler in front of Postgres allows in TOTAL, across every
    #: process. `0` means no ceiling is declared and nothing is checked — a self-hosted
    #: install talking straight to Postgres has no such limit and must not be throttled by
    #: one.
    #:
    #: When set, the boot refuses a configuration whose worst case cannot fit. Measured
    #: 2026-09-09: Supavisor session mode caps this project at 15 while the app was
    #: configured for up to 34, surviving only because the pools are lazy — 14 of 15 at
    #: rest, no headroom, and a `psql` session was enough to push it over.
    db_connection_ceiling: int = 0
    db_pool_size: int = 5
    db_pool_overflow: int = 10
    db_pool_recycle: int = 3600
    db_pool_timeout: int = 30

    @model_validator(mode="after")
    def _fix_database_url(self) -> "Settings":
        """Heroku provides postgres:// but SQLAlchemy 2+ requires postgresql://."""
        url = self.database_url
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
            self.database_url = url
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
            self.database_url = url
        return self

    master_encryption_key: str = ""
    #: Comma-separated retired Fernet keys, kept for READING only (F-CONN-05).
    #: Rotation: put the new key in ``master_encryption_key``, move the previous one
    #: here, deploy. `app.ops.credential_rotation` then sweeps stored rows onto the
    #: new key; once its pending count reaches zero the old key can be dropped.
    master_encryption_keys_old: str = ""

    # F-KNOW-13: which backend holds the vectors.
    #
    # "chroma" writes to `chroma_persist_dir`, which on Heroku is the container
    # filesystem — wiped on every dyno restart, and NOT shared between the `web` and
    # `worker` process types. Measured 2026-08-27: the worker found the store empty
    # five hours after a deploy, so the pipeline set `force_full`; a full rebuild of
    # the one real customer repository costs 12 039 s against the nightly ceiling of
    # 7 200 s; the run was reaped and the store was empty again the next night.
    # 16 of 94 repo-index runs have ever completed.
    #
    # "pgvector" puts them in Postgres, which every dyno shares and a restart does
    # not touch. Requires Postgres — development and the test suite run on SQLite,
    # where the migration is a no-op and this must stay "chroma".
    #
    # `auto` resolves by DATABASE_URL: SQLite gets chroma, Postgres gets pgvector.
    # The old default was "chroma", with the flip deferred until one full re-index had
    # reached pipeline_end on pgvector. It has: pgvector went live in production on
    # 2026-08-28 (release v285), a full rebuild ran 2026-08-31 08:32-11:57 UTC and
    # finished `completed`, and `doc_embeddings` holds 34 348 rows.
    #
    # It resolves rather than naming a winner because neither literal serves both cases.
    # `pgvector` breaks a fresh `make setup`, which creates SQLite, where the migration
    # that creates `doc_embeddings` is deliberately a no-op. `chroma` leaves the real
    # deployment on a store written to the dyno's container filesystem — wiped on every
    # restart, unshared between web and worker — which is what made `index_repo` complete
    # 16 times in 94 runs. An explicit value still pins it.
    vector_store_backend: str = "auto"
    # How many embedded rows go to Postgres in one statement. Separate from
    # `embedding_upsert_batch_size` because the two pull in opposite directions and
    # only shared a number while ChromaDB's write was local and free: embedding is
    # memory-bound (967 MiB at 200 against 415 MiB at 8), writing is round-trip-bound.
    # Measured against production with the embedder stubbed, 800 rows: 16.67 s at 8,
    # 2.31 s at 100, 1.92 s at 400 — a fixed ~167 ms per statement, paid 3 196 times
    # over a full rebuild when the two were tied. 100 takes most of the win; beyond it
    # the curve is flat and the buffer only grows.
    pgvector_write_batch_size: int = 100
    chroma_persist_dir: str = "./data/chroma"
    chroma_server_url: str = ""
    chroma_embedding_model: str = Field(
        default=BUNDLED_EMBEDDING_MODEL,
        description=(
            "Embedding model. The default NAMES the bundled ONNX all-MiniLM-L6-v2 "
            "(384-d) that actually runs. It used to default to BAAI/bge-base-en-v1.5 "
            "(768-d), which needs the optional `ml` extra that no shipped install "
            "carries -- so every install configured a model it could not use, and the "
            "window below was sized for that model rather than for the one embedding. "
            "Setting anything else requires the optional `sentence-transformers` "
            "package (`pip install -e '.[ml]'`) AND a full re-index: 384-d and 768-d "
            "vectors are not comparable, and without that package the value here is "
            "silently ignored."
        ),
    )
    # Real tokenizer context window of the embedder that RUNS (tokens). Chunking sizes to
    # this, not chars/4.
    #
    # 512 -> 256 on 2026-09-01, and the 512 was not a safety margin — it was the window of
    # a model that never embedded anything here. ChromaDB's bundled ONNX MiniLM does
    # `tokenizer.enable_truncation(max_length=256)`, so a quarter of the index was cut:
    # measured over 1 500 production chunks, p90 490 tokens and 434 (28.9%) above 256, with
    # everything past 256 absent from the vector. The number is pinned against ChromaDB's
    # own source by a test rather than restated here, and both this key and the model ride
    # `embedding_fingerprint()`, so changing either enqueues one idempotent full rebuild.
    embedder_max_tokens: int = BUNDLED_EMBEDDING_MAX_TOKENS

    # AUD-0819-01: how many documents reach one `collection.upsert` call. This is
    # the knob that decides peak worker memory, and it is not obvious why.
    # ChromaDB's bundled ONNX MiniLM pads EVERY document to 256 tokens and runs
    # its own inner batch of 32, so the transformer's intermediate activations are
    # sized by the batch and nothing else — content length does not matter.
    # Measured through `VectorStore.add_documents` itself, 960 chunks, macOS
    # (`chromadb` 1.x, ONNXMiniLM_L6_V2, base RSS 290 MiB):
    #
    #     batch=200 -> peak 967.1 MiB,  9.27 s
    #     batch=8   -> peak 414.5 MiB, 10.86 s
    #
    # So 8 costs about 17% more wall clock and saves ~552 MiB — the difference
    # between finishing and being SIGKILLed. This is what killed the production
    # worker at `code_symbol_embed` (R15, 1053 MiB against a 512 MiB quota) with
    # no run ever reaching `pipeline_end`. Raise it only on a dyno with headroom.
    # (A raw-chroma probe made the small batch look *faster*; that was warm-up
    # noise in the probe, not a property of the batch size.)
    embedding_upsert_batch_size: int = 8

    default_llm_provider: str = "openai"

    # The model every call site that names none resolves to (env DEFAULT_LLM_MODEL).
    # Empty keeps each adapter's own default, which is what self-hosted installs
    # expect. A slash-namespaced id ("deepseek/deepseek-v4-flash-0731") is an
    # OpenRouter id and is refused at boot unless the default provider is
    # openrouter — handed to a native OpenAI/Anthropic adapter it would 404 on
    # the first fallback instead of at start-up, which is the wrong place to
    # find out.
    default_llm_model: str = ""

    #: Reasoning for calls that resolve to `default_llm_model` — the background stream
    #: (sync analyzer, validators, learning analyzer, db-index analysis). "default" leaves
    #: the provider's behaviour; "off" sends OpenRouter `reasoning: {enabled: false}`.
    #: O-1, audit 2026-09-23 §2: 25-40% of the background model's completion tokens were
    #: reasoning, and with it off a batch cost 30-40% less with the same facts in 3 of 3
    #: runs. A pinned model (chat, indexing) is never touched. OpenRouter only.
    default_llm_model_reasoning: str = "default"

    # F-LLM-01. The router falls back to another vendor when the chosen one fails, and
    # the messages it retries with are the user's question, their schema and their query
    # results — so a transient 503 at Anthropic sends that content to OpenAI. Fallback
    # stays ON by default: turning it off for everyone would trade every deployment's
    # resilience for a guarantee most never asked for, and a control that breaks the
    # normal case gets switched off and then protects nobody. Set False where the choice
    # of processor is a promise made to customers; crossing the boundary is logged at
    # WARNING naming both vendors either way.
    llm_allow_provider_fallback: bool = True
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    openrouter_api_key: str = ""
    #: OpenRouter **management** key — a higher privilege than the inference key above: it
    #: can mint API keys that spend money. Only the cloud build sets it; the open-source
    #: build provisions nothing and uses `openrouter_api_key` directly, bring-your-own.
    #: Never logged. Belongs in the same class as `master_encryption_key`.
    openrouter_management_key: str = ""

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # Browser session cookies (T-SEC-3). The JWT is delivered to browsers as an
    # httpOnly/Secure/SameSite cookie so it is never readable from JS/storage,
    # paired with a non-httpOnly CSRF cookie (double-submit) for mutations.
    # ``Authorization: Bearer`` still works for non-browser API clients.
    auth_cookie_enabled: bool = True
    auth_cookie_secure: bool = True  # set False only for local http dev
    auth_cookie_samesite: str = "lax"  # lax | strict | none
    auth_cookie_domain: str = ""  # empty = host-only cookie

    # Default lifetime (days) for newly minted MCP tokens when the caller doesn't
    # specify one (F-AUTH-12). 0 = never expire (opt-out). Bounds long-lived bearer
    # credentials by default; an explicit per-token expiry still overrides this.
    mcp_token_default_expiry_days: int = 90

    google_client_id: str = ""

    # Password reset (SCN-013): how long an emailed reset link stays valid, in hours.
    # Kept short so a leaked link has a small window; the token is single-use anyway.
    password_reset_expiry_hours: int = 1

    # Transactional email through Cloudflare Email Sending (Resend retired 2026-11-13).
    cloudflare_email_api_token: str = ""
    cloudflare_email_account_id: str = ""
    email_from: str = "CheckMyData <noreply@mail.checkmydata.ai>"
    app_url: str = "http://localhost:3000"

    custom_rules_dir: str = "./rules"

    # F-RULE-03. Rule text goes straight into an LLM prompt and its size is bounded by
    # nothing the code controls — files an operator drops in `rules/` plus rows a user adds
    # through `manage_custom_rules`. The cap lives in `rules_to_context` so no caller can
    # forget it; two of five used to carry their own unrelated numbers (2000 and 3000) and
    # three had none. Whole rules are dropped rather than cut, and the notice says how many,
    # so the agent can tell the user its answer may not reflect all of them.
    rules_context_max_chars: int = 3000

    repo_clone_base_dir: str = "./data/repos"

    # Where the demo project's sample SQLite lives (F-EXP-01). A file, not `:memory:`:
    # an in-memory database is empty on every fresh connection, so seeding it in one
    # says nothing to the next — which is why "Try demo instead" showed a new user an
    # empty database while SCN-003 promised sample data. On an ephemeral filesystem the
    # file disappears with the dyno, and `demo_setup` re-seeds when it is missing rather
    # than assuming it survived.
    demo_db_dir: str = "./data/demo"

    # FA-004 SSRF guard for user-supplied git repository URLs. By default
    # ``validate_repo_url`` DNS-resolves the repo host and rejects
    # loopback/private/link-local/reserved targets so `git ls-remote`/`clone`
    # can't be turned into an internal network probe or a cloud-metadata
    # (169.254.169.254) fetch. Set True ONLY for self-hosted deployments whose
    # git server lives inside a trusted private network (e.g. GitLab on RFC1918).
    repo_allow_private_hosts: bool = False

    # F-CONN-04 SSRF guard for user-supplied connection hosts (db_host, ssh_host, and a
    # DSN's host). Unlike ``repo_allow_private_hosts`` this defaults to **True**, and the
    # asymmetry is deliberate: a public git remote is the normal case, while a database
    # on 10.x / 192.168.x / 127.0.0.1 is the normal case, so refusing private addresses
    # by default would break the product for most deployments. Cloud metadata endpoints
    # (169.254.169.254 and friends) are refused either way — no database lives there and
    # what does hands out credentials for the whole account. Set this False when running
    # multi-tenant, where a tenant reaching 127.0.0.1 reaches *your* infrastructure.
    #
    # SQL-07 (2026-09-12): the check now runs in `ConnectionService.to_config` as well
    # as at save. `host_guard`'s own docstring argues it must see every address the name
    # resolves to "because `db.attacker.test` may resolve to a public address in the
    # operator's check and a private one a second later" — and that reasoning only holds
    # if it runs when the socket opens. Running it at write time alone let a tenant save
    # a public record and repoint it at 169.254.169.254 with a short TTL before calling
    # `/connections/{id}/test`.
    connection_allow_private_hosts: bool = True

    # Live Git access (GitInspector / GitAgent). All operations are read-only.
    # ``git_agent_auto_pull`` lets the GitAgent refresh the local clone before
    # answering when it has fallen behind the indexed HEAD; off by default
    # because a pull costs network IO + can block on auth.
    #
    # F-GIT-02: it also **moves the working tree mid-conversation**, so two answers in
    # one session can come from different trees and a follow-up question can contradict
    # the answer it follows up on. The transport risk the row worried about does not
    # apply — `RepoAnalyzer.clone_or_pull` validates the URL and branch and pins
    # `GIT_ALLOW_PROTOCOL` itself, so this caller inherits the guard — but the
    # consistency cost is real and is the reason to leave this off unless a deployment
    # specifically wants live answers over stable ones.
    git_agent_auto_pull: bool = False
    git_clone_pull_timeout_s: int = 60
    # Bounded iterations for the GitAgent tool-calling loop.
    max_git_iterations: int = 6
    # Output guards so a single huge file/diff cannot blow up memory or the
    # LLM context window.
    git_max_output_bytes: int = 100_000
    git_max_log_count: int = 200
    # Freshness: warn the agent when the local clone is this many commits (or
    # more) behind the indexed HEAD.
    git_staleness_warn_commits: int = 5
    # When true, ``classify_freshness`` compares the indexed SHA against
    # ``origin/<branch>`` (after an offline ``repo.remotes.origin.fetch``)
    # instead of the local ref, catching a clone that is behind the remote.
    # Off by default — a fetch is network I/O and can hang; enable only where
    # the clone auto-pulls.
    git_freshness_fetch_origin: bool = False

    # Query validation loop settings
    query_max_retries: int = 3
    query_enable_explain: bool = True
    query_enable_schema_validation: bool = True
    # R5-2: enabled by default — an empty result set is usually a
    # wrong-query signal (bad table/column/filter), so the ValidationLoop
    # retries once with schema hints (bounded by ``query_max_retries``).
    # Set QUERY_EMPTY_RESULT_RETRY=false to restore "empty is always valid".
    query_empty_result_retry: bool = True
    query_explain_row_warning_threshold: int = 100_000
    query_timeout_seconds: int = 30

    # Orchestrator unified-path result-quality gate (R5-3). On the unified
    # tool loop (used by simple/moderate queries) a failing query_database
    # result was previously fed straight back to the LLM with no signal.
    # When enabled, the orchestrator appends a correction directive to the
    # tool message (hard failure: validation error / no query / exec error;
    # soft: suspicious empty result, only when ``query_empty_result_retry``
    # is on) so the LLM re-queries. Bounded per workflow to avoid loops.
    orchestrator_result_gate_enabled: bool = True
    orchestrator_max_result_corrections: int = 2

    max_history_tokens: int = 2500
    history_summary_model: str = ""

    # Database index settings
    db_index_ttl_hours: int = 24
    db_index_batch_size: int = 5
    # DBIDX-D11: number of documents sampled per collection during MongoDB schema
    # inference. Larger values improve field coverage for sparse/optional fields at
    # the cost of a slightly slower introspect_schema call. 100 is a good balance
    # for most collections; raise for very sparse schemas.
    mongo_schema_sample_size: int = 100

    # --- R5 sync remediation -------------------------------------------------
    # H6: scrub PII / secrets from DB samples + distinct values before LLM egress.
    sync_pii_scrubbing_enabled: bool = True
    # H4: per-table analyses below this confidence never enforce hard SQL filters.
    sync_min_confidence_to_enforce_filters: int = 2
    # H4: if the fraction of non-fallback analyses is below this, keep prior rows
    # instead of overwriting with a degraded run. 0.0 disables the guard.
    sync_min_success_ratio_to_persist: float = 0.5
    # H5: gate sync LLM spend on the project owner's token budget.
    sync_budget_enforcement_enabled: bool = True
    # B-06: completion budget for one table's ``table_sync_analysis`` call. It was
    # 2048 and the schema it has to fill is ten parameters, three of them long prose:
    # measured against fourteen real production tables on 2026-09-15, **all fourteen
    # stopped at exactly 2048**, the arguments JSON never closed, and the map was
    # overwritten with 126 rows reading ``unknown``. A setting rather than a constant
    # because the right value depends on the model, and the models differ by 3.4x in
    # how much they write for the same table (measured: 1386 to 4735 completion tokens).
    #: B-09: compare tables that both look like revenue, by running the same aggregate
    #: on each and storing the divergence. On because the fact it produces cannot be had
    #: any other way — `payment_histories` was described accurately and recommended
    #: anyway by every per-file document, being 4.3x off `purchases` for one month and a
    #: different factor every other. Off is for an operator who does not want a
    #: background job issuing aggregates against their database at all.
    db_index_rival_tables_enabled: bool = True
    #: Wall clock for the whole comparison. The pair caps bound how many queries are
    #: issued; this bounds what they cost, and only the second survives meeting a table
    #: the planner decides to scan.
    db_index_rival_budget_seconds: float = 120.0
    sync_analysis_max_tokens: int = 8192
    # The batch call analyses up to ``BATCH_SIZE`` small tables in one response, so it
    # needs headroom per table rather than per call.
    sync_analysis_batch_max_tokens: int = 16384
    # B-06, the same defect in the DB-index writer: one ``analyze_table`` call fills a
    # business description, per-column notes, data patterns and query hints.
    db_index_analysis_max_tokens: int = 8192

    auto_index_db_on_test: bool = False
    # R2-3: reuse prior LLM table analysis for tables whose schema signature
    # is unchanged since the last successful index, instead of re-LLM-ing every
    # table on each run. Samples/row-counts still refresh; only the expensive
    # business-description generation is skipped for unchanged tables.
    db_index_incremental_enabled: bool = True
    # DBIDX-D9: collect per-column approximate stats (distinct count, null rate,
    # min/max) during db-indexing via connector.approx_stats().  Gated so the
    # extra per-column queries can be disabled if they add unacceptable latency
    # against very wide or large tables.
    db_index_stats_enabled: bool = True
    # DBIDX-D9: maximum number of columns per table for which approx_stats is
    # called.  Caps cost on wide tables (e.g. 200-column staging tables).
    # Only the first N enum-candidate / low-cardinality columns are sampled.
    db_index_stats_max_columns: int = 20
    # DBIDX-D9: row-sample cap passed to connectors that support approximate
    # counting (MongoDB $sample, ClickHouse SAMPLE).  SQL connectors ignore
    # this value (COUNT(DISTINCT …) already scans the full column efficiently).
    db_index_stats_sample_cap: int = 100_000
    # DBIDX-D15: cap on the number of tables that receive a full LLM analysis
    # call during db-indexing.  Tables beyond the cap (sorted by row_count desc,
    # then alphabetically) receive the deterministic _fallback_analysis instead
    # of an LLM call, preventing runaway cost on schemas with 500+ tables.
    db_index_max_tables_analyzed: int = 500
    # DBIDX-D16: maximum number of columns listed per-table in the LLM analysis
    # prompt.  When a table has more columns than this cap, the excess columns
    # are replaced with a "(… N more columns)" note so the prompt stays bounded
    # while still conveying that extra columns exist.
    db_index_max_prompt_columns: int = 100
    # R4-2: credit exposed learnings as "applied" when a result passes
    # validation (not only on a rare thumbs-up), so times_applied / the decay
    # and ranking signals derived from it stay live in production.
    learning_apply_on_validation_enabled: bool = True
    # R5-6: when the post-timeout answer validator errors, treat the answer as
    # unverified (frame it as a continuable partial result with the "Continue
    # analysis" CTA) rather than silently presenting it as a verified final
    # answer. Set False to restore the lenient length-heuristic fallback.
    answer_validator_fail_closed: bool = True

    # R5-7: auto-route suspicious SQL results to the investigation ("Wrong
    # Data") agent. When the orchestrator's result gate spends its full
    # correction budget and the result still looks wrong (failed validation or
    # an unexplained empty set), the response is flagged ``suspicious_result``.
    # With this enabled, the chat layer kicks off a background investigation on
    # that flagged result automatically instead of waiting for a manual user
    # thumbs-down. Default ON (F-ARCH-6 decision, 2026-06): the LLM cost is
    # now bounded by per-user token budgets (entitlements / USER_*_TOKEN_LIMIT)
    # and the AgentLimiter, and the quality win on suspicious results outweighs
    # the marginal spend. Set False to make investigations manual-only.
    orchestrator_auto_investigate_enabled: bool = True
    # When True (default), auto-investigation enforces the project owner's token
    # budget before spawning: it skips if the owner is over budget AND skips when
    # the owner cannot be resolved (no unbilled, unattributed background spend).
    # Set False to allow auto-investigation regardless of budget/owner resolution.
    auto_investigate_budget_enforcement_enabled: bool = True

    # Batch query execution (T19). ``batch_max_concurrency`` caps the
    # number of concurrent queries inside one batch; ``batch_result_row_cap``
    # is the per-query soft row cap we persist as part of the batch result.
    batch_max_concurrency: int = 4
    batch_result_row_cap: int = 500

    # Chat router knobs (T25). ``chat_raw_result_row_cap`` bounds the raw
    # tabular payload we serialise back to the client when a SQL block is
    # attached to a chat response. ``chat_sql_explain_cache_max`` caps the
    # in-process LRU cache for ``/explain-sql`` responses.
    chat_raw_result_row_cap: int = 500
    chat_sql_explain_cache_max: int = 100

    # Miscellaneous magic-number knobs lifted from scattered modules (T25).
    tool_preview_max_chars: int = 500
    tool_result_max_chars: int = 500
    # Hard per-result ceiling applied when a FRESH tool result is appended to
    # the loop context (B6). Much larger than tool_result_max_chars (which
    # condenses OLD results during trim) so the model keeps enough of the
    # just-produced data to reason over, while a single pathologically large
    # result can't dominate/blow the context before the next trim.
    tool_result_insert_max_chars: int = 16000
    max_lesson_length: int = 500
    health_check_interval_seconds: int = 300

    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:3100",
        "https://checkmydata.ai",
    ]

    # Agent settings
    # Tool-calling loop safety ceiling. The wall-clock timeout
    # (agent_wall_clock_timeout_seconds) is the real bound on a request; this
    # ceiling just prevents a pathological infinite loop. Reduced from 100 to 20
    # (ORCH-T01: the step lever was inert at 100; 20 is the control target).
    max_orchestrator_iterations: int = 20
    orchestrator_final_synthesis: bool = True
    agent_wall_clock_timeout_seconds: int = 180
    max_parallel_tool_calls: int = 2
    max_sub_agent_retries: int = 2
    max_sql_iterations: int = 10
    #: Consecutive timeout-terminated `execute_query` calls, on one connection and
    #: within one request, before the SQL tool loop stops. A timeout means the
    #: database is not executing; retrying a different query against it costs another
    #: full `query_timeout_seconds` and cannot succeed. Reset by any successful query.
    #: Non-positive is rejected at boot — "0" would read as configured and behave as
    #: absent. Env: SQL_TIMEOUT_BREAKER_THRESHOLD.
    sql_timeout_breaker_threshold: int = 2
    #: Wall-clock budget for the `fetch_samples` step of a `db_index` run, in seconds.
    #:
    #: The step queries the CUSTOMER's database — a sample plus up to
    #: `db_index_stats_max_columns` distinct-value queries plus approximate statistics,
    #: per table, often through an SSH tunnel — and until 2026-09-09 nothing bounded it.
    #: Measured on production: `trigger='auto'` runs of 30 279 s and 23 198 s against the
    #: same 213 tables a scheduled run covers in 1 544 s on average, and every one of
    #: those was started by a person pressing "test connection" or "refresh schema".
    #:
    #: On exhaustion the step keeps what it has and skips the rest by name; the run
    #: completes. A table without statistics is a gap the prompt can work around, and
    #: eight hours against a live database is not.
    db_index_fetch_samples_budget_seconds: int = 1800

    #: Ceiling on `POST /connections/{id}/test` (C-05). The handshakes behind it used to
    #: multiply — tunnel 2 x manager 3 x service 3, at 45 s each — so a test against an
    #: unreachable bastion held the request, and its concurrency slot, for about fourteen
    #: minutes before answering. The retries are one policy at one layer now; this is the
    #: bound that does not depend on getting that arithmetic right. Non-positive raises at
    #: boot: "0" would read as configured and behave as absent.
    connection_test_timeout_seconds: int = 90

    #: Whole-job ceiling for `run_db_index` and `run_code_db_sync` (OPS-06). It used to be
    #: the worker-wide `job_timeout` of 1800 s — **exactly** the value of
    #: `db_index_fetch_samples_budget_seconds`,
    #: the budget of ONE of this job's steps — so arq could cancel the job while that step
    #: was still inside its own allowance and every other step had yet to run. Sized as the
    #: sampling budget plus room for introspection, statistics and the LLM description pass.
    db_index_job_timeout_seconds: int = 5400
    #: Honour the orchestrator's remaining wall clock *inside* the SQL tool loop.
    #: Without it the loop is bounded only by `max_sql_iterations`: the orchestrator
    #: checks its own budget between its iterations, and the entire SQL agent runs
    #: within one of them. Env: SQL_AGENT_DEADLINE_ENABLED.
    sql_agent_deadline_enabled: bool = True
    max_mcp_iterations: int = 5
    # Per-call wall-clock timeout (seconds) for an external MCP tool invocation.
    # External MCP servers are untrusted and may hang; without this a single
    # call can stall the whole orchestrator turn indefinitely.
    mcp_call_timeout_s: float = 30.0
    max_knowledge_iterations: int = 2
    max_investigation_iterations: int = 12
    # cosine distance ≤ 0.45 ⟺ cosine similarity ≥ 0.55 (RET-R5)
    #: Pre-fusion cosine-distance floor on the dense leg. **0 = off, and that is the
    #: default** (RET-01, 2026-09-11). It was 0.45, and `all-MiniLM-L6-v2` is a symmetric
    #: similarity model: measured against this repository's own chunks with the production
    #: chunker and embedder, correct nearest neighbours land at **0.402–0.702**, so the
    #: floor sat inside the answer band and deleted three of five correct hits before RRF
    #: saw them — the "hybrid" retriever ran as BM25-only.
    #:
    #: Raising it to 0.75 was the obvious repair and is the wrong one: it replaces a number
    #: measured against one corpus with another number measured against one corpus. This
    #: codebase already settled that argument when `hybrid_min_score` became
    #: `hybrid_max_rank` — a rank means the same thing at any `rrf_k`, a distance constant
    #: does not survive a new embedder or a new document type. RRF ranks, and
    #: `hybrid_max_rank` bounds the noise the floor was meant to bound.
    #:
    #: The knob stays for an operator who has measured their own corpus and wants it.
    rag_relevance_threshold: float = 0.0
    schema_cache_ttl_seconds: int = 300
    max_pie_categories: int = 20
    viz_timeout_seconds: int = 15

    # Emergency synthesis threshold (fraction of budget used before forced synthesis)
    agent_emergency_synthesis_pct: float = 0.90
    router_model: str = ""  # optional fast model for the router LLM call

    # History tail / load limits (centralized, used across orchestrator + sub-agents)
    history_tail_messages: int = 4
    # Char limit applied to the *latest* user turn sent to the routing LLM. The
    # older history tail stays clipped to ~200 chars; the latest message gets a
    # wider window so long follow-ups ("same cohorts but for Q2 …") are not
    # truncated before the router classifies them (I5).
    router_last_turn_char_limit: int = 800
    history_db_load_limit: int = 20

    # Synthesis budget (fraction of context window used to pack data into final synthesis)
    synthesis_data_token_budget_pct: float = 0.4
    # Minimum length the synthesis answer must reach before we treat it as a real answer
    # (rather than falling back to the static "step_limit_reached" message). 0 disables.

    # Slow query warning threshold (post-validator)

    # Knowledge-lifecycle maintenance loop interval (hours). Drives learning /
    # session-note confidence decay and insight TTL/decay on a fixed cadence,
    # decoupled from the backup cron so decay runs even when backups are off.
    maintenance_interval_hours: int = 24

    # --- Phase 2: Event-driven smart ingestion ---------------------------------
    # All triggers are OFF by default so existing deployments keep their manual
    # POST /index behaviour; flip individually to opt into automation.
    #
    # Git push webhook (POST /api/repos/{id}/webhook). When enabled, a verified
    # push event enqueues a (debounced) repo re-index.
    git_webhook_enabled: bool = False
    #: RETIRED and read by nothing (AUTH-05). It was one process-wide HMAC secret,
    #: and a signature made with it proved "someone holds the deployment's secret",
    #: never "someone controls THIS project's repository" — so any tenant given the
    #: string to configure GitHub could sign a body for another tenant's project id
    #: and drive their memory-constrained worker into `generate_docs` on demand.
    #: Each repository now carries its own, minted by
    #: `POST /api/repos/repositories/{repo_id}/webhook-secret`. The field is kept so
    #: an existing `.env` does not fail to parse; there is deliberately no fallback
    #: to it, because a fallback would leave the hole open for exactly the projects
    #: that have not been migrated.
    git_webhook_secret: str = ""
    # Collapse a burst of pushes into a single re-index: a new trigger within this
    # window after the last one is ignored (the running/queued index already
    # covers it).
    webhook_debounce_seconds: int = 30

    # Cron poll fallback for repos without a webhook: the periodic loop runs
    # ``git fetch`` for each project's repo and enqueues a re-index when the
    # remote HEAD has advanced. ``0`` disables.
    git_poll_enabled: bool = False
    git_poll_interval_minutes: int = 15

    # Auto-chain code↔DB sync after a successful repo index completes.
    #
    # DEFAULT ON, and moved out of the ingestion-automation group above (2026-08-27).
    # It sat there under the house rule "nothing calls out on a schedule unasked", and
    # that rule has no claim on it: measured against `code_db_sync_pipeline.py`, the sync
    # has zero references to `adapter`, `connector`, `execute_query`, `introspect`,
    # `httpx` or `aiohttp`. It opens no connection to anything. Its inputs are the stored
    # `DbIndex` and the code knowledge — both already local — and its output is the
    # code↔DB map, which is *what a repo index produces*, not a separate ingestion.
    #
    # The grouping had a consequence. Unset in production on 2026-08-25 with eight
    # genuine ingestion flags, it meant a full re-index on 2026-08-27 rebuilt the graph
    # (25 491 symbols, 2 134 edges) and left the map carrying the previous night's
    # `updated_at`. For a product whose value is that map's freshness, "the index ran and
    # the map did not" is the wrong default.
    #
    # The flag stays, because a switch does earn its place — for a reason the old grouping
    # never named. The sync runs an LLM (`CodeDbSyncAnalyzer.analyze_table`,
    # `analyze_table_batch`, `generate_summary`), so it costs TOKENS per run. An operator
    # who wants that off now turns off a cost, not a phantom outward call.
    auto_sync_after_index: bool = True

    # FreshnessReconciler: when stale knowledge crosses the staleness threshold,
    # enqueue a background re-index instead of waiting for a user. Runs inside the
    # maintenance loop. ``0`` disables.
    freshness_reconciler_enabled: bool = False

    # DailyKnowledgeSync: forced nightly repo index → DB index → code↔DB sync for
    # every eligible project. Runs at ``daily_knowledge_sync_hour`` in
    # ``daily_knowledge_sync_timezone`` (default Europe/Berlin = 00:00 CET/CEST).
    daily_knowledge_sync_enabled: bool = False
    daily_knowledge_sync_hour: int = 0
    daily_knowledge_sync_timezone: str = "Europe/Berlin"
    daily_knowledge_sync_job_timeout_seconds: int = 7200
    # PRJ-07 S-08 (T07d): on a project with MORE than one connection, each connection's
    # db index + code↔DB sync runs as its own ARQ job with this ceiling, one after
    # another, instead of all of them inside the parent's 7 200 s. Measured on production
    # 2026-09-23..25: db index 1 673–1 743 s + sync 542–657 s per connection, so four
    # connections (~9 400 s) could not fit one shared night. A single-connection project
    # keeps the in-job path, so this ceiling does not apply to it.
    daily_sync_connection_job_timeout_seconds: int = 7200

    # ----- Analytics sources (GA4 / App Store / Google Play), spec §4 ---------
    # Hourly collection wave for analytics connections. OFF by default: it calls
    # third-party APIs on a schedule, which must be an explicit opt-in, and the
    # per-connection ``collection_hour`` decides which hour a connection runs in
    # (local to ``daily_knowledge_sync_timezone``, shared so both crons agree on
    # what "3 a.m." means).
    analytics_collect_enabled: bool = False
    # How far back a fresh connection backfills, in periods of the report's
    # grain, ending yesterday — today is always partial at the vendor. Overridden
    # per connection by ``source_config_json.backfill_days``.
    analytics_backfill_days: int = 30
    # How many of the most recent periods are refetched even when already
    # collected. Vendors revise recent data (GA4 settles within ~48 h), so a
    # period that is merely "done" is not necessarily final.
    analytics_refetch_tail_periods: int = 2
    # Wall-clock budget for one connection's collection job. Registered on the
    # ARQ function (arq has no per-enqueue timeout) and passed to the in-process
    # fallback for parity.
    # AUD-0819-20: the repo index is the longest job in the system and was the only
    # one without a configurable ceiling — it inherited ARQ's class-level
    # `job_timeout = 1800` while its two newer siblings read their own settings.
    # Production hit exactly that on 2026-08-19: `1800.09s ! run_repo_index failed,
    # TimeoutError` with `code_symbol_embed` still running after 29 minutes over
    # 8,552 files. It got a knob and the default was left at 1800 — the value that
    # had just been measured as too small.
    #
    # Raised to 3600 on 2026-08-27 and that was still too small; corrected to 16200
    # the same day, after a full rebuild was measured to the end for the first time.
    #
    # The first raise rested on a mis-reading worth recording, because it is easy to
    # repeat: the cron's 42.4-minute `completed` run was read as a full rebuild. It
    # is not. `daily_knowledge_sync_service._run_repo_index` passes
    # `force_full=False, chain_sync=False` — an incremental index with the code↔DB
    # chain off, because the cron runs that sync itself as a separate step. The two
    # ceilings therefore cover different work, and "the same work under two
    # ceilings" was wrong.
    #
    # What a full rebuild costs, summed from measured segments of the run that
    # reached `pipeline_end` at 15:51:39 (9 981 files, 758 documents):
    #
    #       151 s  setup + ast_parse + graph_build
    #      2300 s  code_symbol_embed
    #       144 s  analyze_files + cross_file_analysis + graph_db_bridge
    #      9375 s  generate_docs, 758 docs at ~4.8/min
    #        69 s  embed_and_store + bm25 + the chained sync
    #     12039 s  = 3.34 h
    #
    # 2026-08-28: the store moved to pgvector and that number moved with it. The same
    # rebuild measured 15 051 s end to end (15:52 -> 20:02, chained sync included),
    # because `code_symbol_embed` went 38 min -> 65 min — the write batch was tied to
    # the embed batch, paying a fixed ~167 ms per statement 3 196 times. Fixed via
    # `pgvector_write_batch_size` (4.7x on the database path, measured), but not yet
    # re-measured end to end, so this is sized from the number that WAS measured:
    # 21600 s leaves 43 % over 15 051. Both dominant steps scale with repository size
    # rather than with a clock, so the headroom is not decoration.
    #
    # It cut off three runs before it was sized: 1800.02 s inside `code_symbol_embed`,
    # 3600.00 s inside `generate_docs` at document 80 of 758, and once more at a
    # deploy. Raising the ceiling was never the whole fix — until 2026-08-27 a resume
    # re-ran `code_symbol_embed` (38 min) because nothing read its recorded
    # completion, so attempt N+1 reached no further than attempt N. That gate is in
    # `pipeline_runner.py`; this number only decides whether one attempt suffices.
    #
    # The old note said raising this only helps when the worker is not swapping.
    # That precondition is now met and measured: the dyno is Standard-2X and a full
    # rebuild logged zero R14 and zero R15 (CB-OPS1, 2026-08-27). What is left of
    # that caution is the opposite lesson — the same day's memory fix cut
    # `EMBEDDING_UPSERT_BATCH_SIZE` from 200 to 8 and bought ~552 MiB with ~17 % more
    # wall clock, spent inside the very step this ceiling was cutting off.
    #
    # NOT tied to `daily_knowledge_sync_job_timeout_seconds`, and that is the whole
    # point (OPS-12). This comment used to claim the opposite — "Invariant, asserted
    # in `tests/unit/services/test_repo_index_ceiling.py`: this stays below
    # `daily_knowledge_sync_job_timeout_seconds`" — which is arithmetically false
    # (21 600 is not below 7 200) and names a test that deliberately DELETED that
    # assertion on 2026-08-27, because tying them capped the manual path below what a
    # full rebuild needs. A comment asserting a false relation and citing a check that
    # was consciously removed is the exact "two ceilings tied together" error the test
    # file exists to stop anybody repeating.
    #
    # The two cover different work: this job carries the FULL rebuild
    # (`force_full=True` plus the chained code↔DB sync); the cron runs the same
    # pipeline with `force_full=False, chain_sync=False` under its own 7 200 s.
    repo_index_job_timeout_seconds: int = 21600

    # F-SCHED-07: how long a `running` batch may sit before another attempt may take
    # its claim. `run_batch` inherits ARQ's class-level `job_timeout` (1800 s), so past
    # that the previous attempt is provably dead — arq cancelled it. Matching the two
    # is the point: a shorter value could double-run a live batch, and a longer one
    # strands a crashed one, because the stale-run reaper covers IndexingRun and does
    # not know about `batch_queries`.
    batch_stale_claim_seconds: int = 1800

    # F-PROJ-04: how long a project invitation stays acceptable. An invite used to be
    # `pending` forever, so `auto_accept_for_user` would take it whenever that address
    # eventually registered — years later, after the person left. Email verification
    # (F-PROJ-01) does not cover this: a re-registered address verifies perfectly well,
    # because verification proves control of the mailbox today, not that the invitation
    # was meant for whoever controls it now. Two weeks is long enough for a colleague
    # on holiday and short enough that a forgotten invite dies.
    invite_expiry_days: int = 14
    analytics_collect_job_timeout_seconds: int = 1800
    # Attempts per vendor HTTP call before it is reported as transient. Only
    # transient/quota failures are retried — auth and permission never are.
    analytics_http_attempts: int = 3
    # Retention for the ``analytics_imports`` journal (REQ-015). A little over a
    # year so year-over-year backfills still see their own history.
    analytics_journal_retention_days: int = 400

    # Stale-run reaper (P0): heartbeat-based recovery of stuck 'running' statuses
    # after a hard worker crash (OOM/SIGKILL/dyno cycle) where the job's finally
    # block never ran. Reaper runs in both web and worker; idempotent.
    reaper_enabled: bool = True
    heartbeat_interval_seconds: int = 30
    reaper_interval_seconds: int = 60
    stale_running_heartbeat_timeout_seconds: int = 300

    #: Re-enqueue an `index_repo` run the reaper had to kill.
    #:
    #: Only that kind, and the asymmetry is the point. `reconcile_embeddings` advances
    #: the `embedding_fingerprint` marker on ENQUEUE, so a deploy that restarts the
    #: worker mid-rebuild leaves a marker claiming the rebuild happened — and the
    #: nightly cron runs `force_full=False`, which cannot rebuild what only a clean run
    #: rebuilds. That loss is invisible and permanent. `db_index` and `code_db_sync` are
    #: short and the nightly sync covers them.
    #:
    #: Off switches a real cost, not a phantom one: `run_repo_index` runs `generate_docs`
    #: through an LLM, so every re-enqueue is tokens.
    reaper_requeue_enabled: bool = True
    #: How many times one project's repo index may be reaped-and-retried inside the
    #: window before the reaper stops paying for it. A run dying for its own reasons
    #: rather than a deploy must not loop.
    reaper_requeue_max_attempts: int = 2
    #: The window the attempt bound counts over.
    reaper_requeue_window_hours: int = 6

    # Telemetry retention (run-event journal + error catalog). Swept by the
    # maintenance cron.
    indexing_run_events_ttl_days: int = 30
    indexing_run_events_max_per_run: int = 500
    error_log_ttl_days: int = 90

    # Diagnostics capture — persist failed/recovered query executions (full SQL,
    # raw DB error, classified type, repair-attempt history) to query_failures for
    # post-hoc diagnosis. Best-effort, off the request path; set False to disable.
    diagnostics_capture_enabled: bool = True
    diagnostics_attempt_history_max: int = 20
    diagnostics_raw_error_max_chars: int = 8000

    # Pipeline settings
    pipeline_run_ttl_days: int = 7
    max_stage_retries: int = 2
    max_pipeline_replans: int = 2
    # Maximum stages run concurrently in one DAG level. Set to 1 to disable
    # parallel stage execution.
    pipeline_max_parallel_stages: int = 3
    # Per-pipeline wall-clock budget (seconds) for one StageExecutor.execute
    # run. Bounds the compounded retry surface (per-stage × validation ×
    # data-gate) by stopping the DAG scheduler before dispatching a new batch
    # once the budget is spent. 0 → fall back to agent_wall_clock_timeout_seconds.
    pipeline_max_wall_seconds: int = 0

    # SQL agent
    # Number of result rows surfaced to the LLM when summarizing a query
    # result. Too small and the model reasons over a truncated view of the
    # data; the value is configurable so wide/large results can be tuned
    # without code changes.
    llm_result_preview_rows: int = 50

    # Answer quality validator (LLM-based, optional). Falls back to length
    # heuristic when disabled or when the validator call fails.
    answer_validator_enabled: bool = True
    # Minimum length for the legacy length-based fallback used when the
    # LLM validator is disabled or errors (T12). Deliberately small — this
    # is a *fallback*, not the primary signal.
    answer_validator_min_chars: int = 80
    # Threshold for auto-selecting pipeline vs. single_query strategy (T12).
    # Kept as a tunable knob so environments with very wide schemas can
    # adjust without code changes; future work will route this through the
    # planner LLM instead of table count alone.
    orchestrator_pipeline_table_threshold: int = 3

    # Tool-call deduplication (T13). ``semantic_dedup_threshold`` is the
    # cosine-similarity cutoff used by the embedding-based dedup path when a
    # sentence-transformer model is available. ``semantic_dedup_word_overlap``
    # is the Jaccard fallback when embeddings are unavailable.
    tool_dedup_semantic_threshold: float = 0.85
    tool_dedup_word_overlap_threshold: float = 0.8
    # If empty, dedup falls back to word-overlap. Reuse of the ChromaDB
    # embedding model is encouraged; keep this as a separate knob so it can
    # be tuned (e.g. to a smaller model) without affecting RAG quality.
    tool_dedup_embedding_model: str = ""

    # Knowledge / learnings
    learning_weight_confidence: float = 0.4
    learning_weight_confirmed: float = 0.4
    learning_weight_applied: float = 0.2

    # Learning analyzer mode (D10):
    #   "heuristic"  — only the legacy `_detect_*` rules (kept as fast fallback)
    #   "hybrid"     — run heuristics first; fall back to LLMAnalyzer when empty
    #   "llm_first"  — always run LLMAnalyzer first; heuristics fill any gaps
    # Default is "llm_first" (T06): the product is AI-first by policy; the
    # legacy `_detect_*` regex rules remain only as a zero-cost fallback when
    # the LLM is unavailable or in cooldown.
    learning_analyzer_mode: str = "llm_first"

    # Insight memory TTL (days). 0 = never expire.
    insight_ttl_days_low: int = 7
    insight_ttl_days_warning: int = 30
    insight_ttl_days_critical: int = 0  # never expire

    # Subject blocklist (extends built-in list)
    learning_subject_blocklist_extra: list[str] = []

    # C2 (v1.13.0) — generate_docs failure tolerance. When ``generate_docs``
    # is processing many files per indexing run, a single transient LLM error
    # should not abort the entire run. We tolerate up to this ratio of failed
    # docs per run (default 30%); above that the step fails so an operator
    # sees the problem before it becomes silent KB drift.
    generate_docs_max_failure_ratio: float = 0.3
    #: Per-`doc_type` model override for `generate_docs`, as a JSON object
    #: (``INDEXING_LLM_MODEL_BY_DOC_TYPE='{"migration": "<cheap-model>"}'``).
    #:
    #: Empty by default, which means the project's own `indexing_llm_model` is used for
    #: everything — today's behaviour, unchanged. The axis exists because doc types are
    #: not equally hard: 535 of the one real project's 758 documents describe database
    #: migrations, a mechanical `CREATE TABLE` restated in prose, and paying a frontier
    #: model for each is what makes a rebuild cost 1.7–2.0M tokens.
    #:
    #: An unknown key is harmless (no doc of that type exists); an unknown MODEL is not,
    #: so turning this on in production is a config change that belongs in the
    #: `DELIBERATE` map with the rest.
    indexing_llm_model_by_doc_type: dict[str, str] = {}

    # Cross-connection learning injection (V1, vision §7 #4).
    # When False (default), `compile_prompt` skips sibling-connection and
    # promoted-global-pattern sections — every connection's prompt contains only
    # its own learnings. This restores vision invariant "learning is per-connection,
    # not global; knowledge about one database never leaks into or corrupts
    # queries against another." Opt-in to `True` only if you explicitly want
    # cross-pollination across sibling connections in the same project.
    cross_connection_learnings_enabled: bool = False

    # ----- Code intelligence pipeline (M1–M6) ---------------------------------
    # F-ARCH-6 rollout decision (2026-06):
    #   * Read-path retrieval flags (hybrid_retrieval, schema_retrieval) are ON
    #     by default — they are fail-safe (dense-only / safety-net fallbacks)
    #     and need no extra dependencies.
    #   * Index-path flags (code_graph, lineage, clustering) stay OFF by
    #     default — they add significant CPU cost to repo indexing and lineage
    #     depends on the graph; enable per-deployment once indexing cost is
    #     validated on production-sized repos.
    # Master flag: enables tree-sitter AST parsing + code knowledge graph.
    # When False, the legacy regex-based entity_extractor path runs.
    code_graph_enabled: bool = True  # W6: flipped ON after graph-quality benchmark passed (spec §9)
    # Concurrency for AST parsing (CPU-bound, bounded by semaphore).
    ast_parse_concurrency: int = 4
    # Files larger than this are skipped (binary/minified/generated).
    ast_max_file_bytes: int = 2_097_152  # 2 MB
    # Tolerated ratio of ERROR nodes per file before we drop the parse result.
    ast_parse_error_ratio: float = 0.3
    # Hard cap on graph size; above this, private/underscore symbols are pruned.
    code_graph_max_symbols: int = 50_000
    # Minimum confidence for keeping a CALLS edge in the graph.
    code_graph_call_confidence_threshold: float = 0.3

    # M3: hybrid retrieval (BM25 + Chroma fused via RRF). Default ON: falls
    # back to dense-only when a project has no BM25 snapshot yet, so it is
    # safe across projects indexed before the feature existed.
    hybrid_retrieval_enabled: bool = True
    bm25_data_dir: str = "./data/bm25"
    hybrid_rrf_k: int = 60
    # A floor on the FUSED score, and it cannot express a rank cut-off. RRF gives a
    # document 1/(rrf_k + rank) per leg it was found in, so the most a single-leg hit
    # can ever score is 1/(rrf_k + 1) = 0.0164. Setting this to 0.03 to sit above a
    # rank-30 contribution (1/90 ≈ 0.011) therefore sat above every single-leg hit
    # there is, rank 1 included: hybrid retrieval became an AND-gate requiring both
    # legs within about rank 6 (2/66 passes, 2/67 does not). Default 0.0 — the rank
    # cut-off RET-R5 wanted is `hybrid_max_rank` below, which is a rank cut-off.
    # `_validate_numeric_ranges` refuses any value at or above 1/(rrf_k + 1).
    hybrid_min_score: float = 0.0
    # Drop a document whose best rank in EITHER leg is worse than this (0 = off).
    hybrid_max_rank: int = 30
    hybrid_k: int = 20

    # Phase 3's cross-encoder reranking was removed in 2026-09. `reranker_enabled`,
    # `reranker_model` and `reranker_candidates` lived here; the flag defaulted to
    # True until the 2026-08-10 correction while `sentence-transformers` had never
    # been in any dependency list, so the stage degraded to a no-op in every
    # deployment that ever ran, and it was off for the month after. Nothing measured
    # it because nothing could: it never executed. Deleted rather than kept as dead
    # scaffolding — CHANGELOG names what would have to come back with it.

    # M4: question-aware schema retrieval (BM25 + embeddings over DbIndex).
    # Default ON: retrieved tables are unioned with the legacy relevance-score
    # safety net and any retriever failure degrades to the old behaviour.
    schema_retrieval_enabled: bool = True
    sql_agent_max_context_tables: int = 15
    # RET-R10: minimum relevance_score for safety-net tables to be included in
    # context.  Tables below this floor are omitted so retrieved/FK-expanded
    # tables are not crowded out by low-signal entries.  Raise to 4 to be more
    # aggressive; lower to 2 to restore legacy behaviour.
    sql_agent_safety_net_min_relevance: int = 3

    # M5: graph-driven code→DB lineage (replaces regex `used_in_files`).
    # ON by default — requires code_graph_enabled (see F-ARCH-6 note above).
    lineage_enabled: bool = True  # W6: flipped ON with code_graph (benchmark-gated, spec §9)
    lineage_max_depth: int = 5

    # M6: functional clustering (Louvain) + LLM-labeled cluster names.
    clustering_enabled: bool = False
    cluster_llm_label_enabled: bool = True

    # Phase 4: orchestrator Context Planner. When enabled, the orchestrator
    # plans which knowledge categories to load (query-aware lazy loading) and
    # assembles a single traceable ContextPack instead of 6+ eager loads.
    # ON by default as of W2 (gated on the retrieval eval).
    # mode: "heuristic" (zero-cost) or "llm".
    context_planner_enabled: bool = True
    context_planner_mode: str = "heuristic"
    context_planner_budget_tokens: int = 8000

    # Phase 5: proactive schema-drift alerts. When enabled, a DB re-index that
    # detects added/removed/changed tables vs the last fingerprint stores a
    # `schema_change` insight (surfaced + actionable). OFF by default.
    schema_change_alerts_enabled: bool = False

    # Streaming settings
    stream_timeout_seconds: int = 360
    stream_safety_margin_seconds: int = 120
    #: Ceiling on one `/api/workflows/events` SSE connection, in seconds (API-02).
    #: The route carries no rate limit and its loop was `while True`, so a caller
    #: decided how long the server held a connection — and FastAPI does not close a
    #: streaming request's dependencies until the generator finishes. An EventSource
    #: reconnects by itself, so the client sees a reconnect rather than an end.
    #: Non-positive raises at boot: 0 would read as configured and behave as absent.
    sse_max_stream_seconds: int = 3600
    #: How often each process re-checks that its local BM25 snapshot still matches the
    #: documents in Postgres, in seconds (RET-06). `web` and `worker` have separate
    #: filesystems, every snapshot writer runs in the worker, and the boot reconcile
    #: rebuilds missing snapshots only — so without this the web dyno's lexical leg was
    #: frozen at its first read for the life of the process. Two aggregates per project
    #: per pass; no document body is read. Clamped to a 60 s floor.
    bm25_refresh_interval_seconds: int = 900
    #: How long alert notifications and scheduled-run history are kept, in days
    #: (COR-07). Neither table had a TTL, a prune, or a delete endpoint, while the
    #: same maintenance pass already pruned three other journals. `0` disables the
    #: prune — unbounded growth, which is what this setting exists to end, so it is
    #: a deliberate choice rather than the default.
    unattended_history_retention_days: int = 90
    #: How many proxies sit in front of this app (API-05). `1` on Heroku, which is
    #: the router. Used to pick the caller's address out of `X-Forwarded-For` by
    #: counting in from the RIGHT — each proxy appends what it saw, so the entries a
    #: caller can forge are the left-hand ones. `0` ignores the header entirely and
    #: uses the peer address, which is correct for a direct-to-internet deployment
    #: and is the safe default: it can over-count a shared address, never under-count
    #: a forged one.
    trusted_proxy_hops: int = 1
    # Idle timeout (seconds) for a chat WebSocket waiting on the next client
    # message; the connection is closed when exceeded so abandoned sockets don't
    # hold server resources. 0 disables the idle timeout.
    ws_idle_timeout_seconds: int = 300

    # F-CHAT-03. The WebSocket event relay used a hardcoded `timeout=60` and **exited**
    # when it expired, so a step that legitimately takes longer than a minute — a large
    # `ast_parse`, a slow warehouse query — ended the event stream while the run carried
    # on. An unnamed number, five times tighter than the `ws_idle_timeout_seconds`
    # beside it. The relay now polls and continues, exactly as the SSE relay in the same
    # file already did; `ws_event_relay_poll_seconds` is how often it wakes to check the
    # deadline, and `ws_event_relay_timeout_seconds` is the overall ceiling on a run that
    # never reaches `pipeline_end`.
    ws_event_relay_poll_seconds: float = 0.5
    ws_event_relay_timeout_seconds: int = 900

    # Backup settings
    backup_enabled: bool = True
    backup_hour: int = 0
    backup_retention_days: int = 7
    backup_dir: str = "./data/backups"

    # Context window budget
    max_context_tokens: int = 32000

    # Session rotation (auto-summarize and start new session near context limit)
    session_rotation_enabled: bool = True
    session_rotation_threshold_pct: int = 95
    session_rotation_summary_max_tokens: int = 500

    # Request limits
    max_request_body_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_concurrent_agent_calls: int = 3
    max_agent_calls_per_hour: int = 100

    # Security headers (T-SEC-6). CSP is configurable so the frontend's inline
    # scripts, analytics, Google Identity, and the Swagger UI CDN can be
    # allowlisted without code changes. Report-only mode lets the policy be
    # rolled out and observed before it is enforced.
    security_csp_enabled: bool = True
    security_csp_report_only: bool = False
    security_csp: str = (
        "default-src 'self'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "img-src 'self' data: https:; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "script-src 'self' https://accounts.google.com https://apis.google.com "
        "https://cdn.jsdelivr.net; "
        "connect-src 'self' https://accounts.google.com; "
        "frame-src https://accounts.google.com; "
        "worker-src 'self' blob:; "
        "form-action 'self'"
    )
    # HSTS — only emitted over HTTPS; max-age in seconds (default 1 year).
    security_hsts_enabled: bool = True
    security_hsts_max_age: int = 31_536_000
    security_hsts_include_subdomains: bool = True
    security_hsts_preload: bool = False

    # Redis (enables shared cache + ARQ task queue; empty = in-process fallback)
    redis_url: str = ""

    # ------------------------------------------------------------------
    # Sentry error tracking (T-OBS-1). Off unless ``SENTRY_DSN`` is set.
    # PII is scrubbed before send (no request bodies/headers/cookies, no
    # default PII); only user *id* is attached for correlation.
    # ------------------------------------------------------------------
    sentry_dsn: str = ""
    sentry_environment: str = ""  # defaults to ``environment`` when empty
    sentry_traces_sample_rate: float = 0.0  # performance tracing off by default
    sentry_profiles_sample_rate: float = 0.0

    # MCP server (T-SEC-1). Off by default: the network-exposed MCP surface
    # must not run until a credential is configured. ``mcp_api_key_user_id``
    # binds the server's API key to a real platform user so MCP tool calls are
    # scoped/authorized exactly like that user's HTTP requests.
    mcp_enabled: bool = False
    mcp_api_key_user_id: str = ""

    # MCP HTTP mount (remote multi-tenant). Gated SEPARATELY from mcp_enabled so
    # turning on the stdio MCP surface does not auto-expose the remote HTTP
    # endpoint. The mount requires BOTH mcp_enabled and mcp_mount_enabled.
    mcp_mount_enabled: bool = False
    mcp_mount_path: str = "/mcp"

    # Host allow-list for the mounted MCP HTTP endpoint's DNS-rebinding
    # protection (TransportSecuritySettings.allowed_hosts). Empty = protection
    # disabled (permissive, backwards-compatible default).
    #
    # F-MCP-04. This MUST name the host the API is *served on* — the value of the
    # `Host` header an MCP client sends, e.g. `api.checkmydata.ai`. It is deliberately
    # NOT derived from `cors_origins`: those are browser origins for the SPA, and on
    # this deployment they are `checkmydata.ai` and the web dyno's herokuapp domain —
    # neither of which is the API host. Deriving from them would switch protection ON
    # with a list that excludes the real host and reject every legitimate MCP call.
    # A guess that breaks the endpoint is worse than a documented gap.
    #
    # Example: ["api.checkmydata.ai", "localhost:8000"]
    mcp_allowed_hosts: list[str] = []

    # GeoIP cache settings
    geoip_cache_enabled: bool = True
    geoip_cache_dir: str = "./data"
    geoip_memory_cache_size: int = 100_000

    # DataGate — data-quality gate thresholds (T07). Previously hard-coded
    # in :mod:`app.agents.data_gate`; now centrally tunable.
    data_gate_max_sample: int = 200
    data_gate_high_null_ratio: float = 0.5
    data_gate_high_duplicate_ratio: float = 0.9
    # C4 (v1.13.0). When True (default), the gate's unambiguous "data is
    # wrong" checks (out-of-range percent, out-of-range date) call
    # ``outcome.fail()`` instead of ``warn()``. This triggers a stage retry
    # via ``StageExecutor._retry_failed_data_gate`` so the LLM has a chance
    # to fix the query before returning bogus values to the user. Set to
    # False to revert to the v1.12.x warn-only behavior.
    data_gate_hard_checks_enabled: bool = True
    # Max rows the value-range hard check scans for impossible values (negative
    # counts, >100% bounded percentages, impossible dates). The per-cell numeric
    # comparison is cheap and short-circuits per column on the first hit, and
    # missing even one impossible value defeats the gate — so 0 (default) scans
    # the FULL in-memory result. Set a positive value only to bound the scan.
    data_gate_value_range_sample: int = 0
    # Floor for "bounded percent" columns — the only place this is read. F-DG-05: the
    # interval was tightened on one side only. The upper bound got its own setting
    # (`data_gate_percent_bounded_max = 100.5`, a rounding tolerance) while this stayed
    # at -1.0, so a `conversion_pct` of -0.9 passed a check whose whole premise is that
    # the column is a 0..100 share. A negative share is exactly as impossible as 150%,
    # so the tolerance is now symmetric: 0.5 below zero, 0.5 above one hundred.
    data_gate_percent_min: float = -0.5
    # Loose upper bound for "rate"-kind columns (rate/ratio/growth) which can
    # legitimately exceed 100% (e.g. 150% YoY growth).
    data_gate_percent_max: float = 200.0
    # Strict upper bound for "bounded percent" columns whose name implies a
    # 0..100 share (conversion, completion, ctr, occupancy, retention, churn,
    # *_pct, *percentage*). 100.5 leaves a small tolerance for rounding while
    # still flagging impossible values like 150%. (F-DG hard-check domain.)
    data_gate_percent_bounded_max: float = 100.5
    data_gate_year_min: int = 1900
    data_gate_year_max: int = 2100
    data_gate_common_limits: list[int] = [100, 500, 1000, 5000, 10000, 50000]
    data_gate_cartesian_multiplier: int = 100
    # When True, DataGate asks the LLM to classify column semantic type
    # (percentage / date / amount / id) instead of the legacy keyword
    # heuristic. Off by default to keep the gate cheap & predictable.
    data_gate_llm_semantics: bool = False

    # F-FIN-1: per-user LLM token budgets enforced at the chat entry points
    # (/ask, /ask/stream, WS). 0 = unlimited. Use the
    # ``USER_DAILY_TOKEN_LIMIT`` / ``USER_MONTHLY_TOKEN_LIMIT`` env vars to
    # cap runaway LLM spend per user until plan-based entitlements land.
    user_daily_token_limit: int = 0
    user_monthly_token_limit: int = 0

    # Owner rule, 2026-11-28 (Observatory remediation, CEO request abab6d00): an
    # account that has paid nothing spends at most USD 1 of LLM a day on the hosted
    # service. Applies ONLY with ``billing_enabled`` (the hosted service, where the
    # operator's key pays); a self-hosted install with billing off pays its own
    # provider bill and is untouched. ``NO_PLAN_*`` covers an account with no plan
    # (none, canceled, unpaid, a plan the catalogue lost) and the lookup-failure
    # fallback in ``UsageService.check_token_budget``; ``TRIAL_*`` caps a ``trialing``
    # subscription below its plan's ceiling. 0 = no ceiling; negative refuses to boot.
    no_plan_daily_cost_limit_usd: float = 1.0
    trial_daily_cost_limit_usd: float = 1.0

    # ------------------------------------------------------------------
    # Billing / Stripe (T-BILL-1..9). Disabled by default: with
    # ``billing_enabled=False`` all billing routes 404 and entitlements
    # fall back to the global token limits above.
    # ------------------------------------------------------------------
    billing_enabled: bool = False
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    # Map of plan slug -> Stripe price id; set via env, e.g.
    # STRIPE_PRICE_PRO=price_xxx, STRIPE_PRICE_TEAM=price_yyy
    #: Per-plan Stripe price ids, read by `_price_id_for` when the `plans` row carries
    #: none. The env is what separates live from test: one column cannot hold both, and
    #: `resource_missing` from a mode mismatch reads as "product deleted" rather than as
    #: the configuration error it is.
    stripe_price_base: str = ""
    stripe_price_scale: str = ""
    #: Retired 2026-08-31 with the free/pro/team catalogue. Kept because a subscription
    #: sold under one still resolves its price through here.
    stripe_price_pro: str = ""
    stripe_price_team: str = ""
    #: The one-time price for a credit top-up. `custom_unit_amount` on the Stripe side, so
    #: the customer names the sum — which is what makes "no markup on tokens" literally
    #: true rather than true of a pack size we chose.
    stripe_price_credit_topup: str = ""
    # Where Stripe redirects after Checkout / Portal (frontend URLs).
    billing_success_path: str = "/dashboard?billing=success"
    billing_cancel_path: str = "/pricing?billing=canceled"

    # External service settings
    model_cache_ttl_seconds: int = 3600
    health_degraded_latency_ms: int = 3000
    ssh_connect_timeout: int = 30
    ssh_command_timeout: int = 60

    # R1-2 / F-SEC-4: SSH host-key verification policy.
    #   "tofu"      — trust-on-first-use: pin the host key on first connect into
    #                 ``ssh_known_hosts_path`` and verify against it thereafter
    #                 (a *changed* key is then rejected)
    #   "strict"    — verify against ``ssh_known_hosts_path`` only; reject unknown hosts
    #   "disabled"  — known_hosts=None (no verification; MITM-exposed; explicit,
    #                 logged, non-production-only override)
    # Use the ``SSH_HOST_KEY_POLICY`` env var to override.
    #
    # AUD-0819-06 — the guarantee above is only as durable as the store. "tofu"
    # rejects a changed key only while the pin from the previous connect still
    # exists; on a host whose ``ssh_known_hosts_path`` is emptied between
    # restarts, first use runs again every boot and no rejection can occur. That
    # is the case on Heroku with the default path below, so ``tofu`` is NOT a
    # secure default there — it degrades to "verified within one dyno lifetime".
    # ``connect_with_policy`` says so once per process; a durable store is
    # docs/adr/0002-ssh-host-key-store.md.
    ssh_host_key_policy: str = "tofu"
    # Where TOFU/strict host keys are stored (writable path). ``/tmp`` is chosen
    # because it is the only reliably writable location on the deploy target —
    # not because it is durable. Point this at real storage where one exists.
    ssh_known_hosts_path: str = "/tmp/checkmydata_known_hosts"
    # F-SEC-5: restrict ssh_pre_commands to a safe allowlist (export/source/cd)
    # and reject shell metacharacters. Disable only as an emergency escape hatch.
    ssh_pre_command_allowlist_enabled: bool = True

    # Admin emails — users with these emails get access to admin-only endpoints
    # (manual backup trigger, cluster-wide metrics, etc.). Use the
    # ``ADMIN_EMAILS`` env var (JSON list, e.g. ``["alice@x.com","bob@x.com"]``).
    admin_emails: list[str] = []

    # Comped plans, reconciled at boot by ``app/ops/plan_grant_reconcile.py``. Each entry
    # is ``email=plan_id``; the plan must exist in ``plan_catalogue.PAID_TIERS`` or the
    # grant is refused rather than guessed. JSON list, e.g.
    # ``PLAN_GRANTS='["owner@example.com=enterprise"]'``.
    #
    # This exists because the scheduled-work gate (SCN-146) withholds unattended work
    # from any account with no plan, and on a deployment with `BILLING_ENABLED=true` and
    # no Stripe key that is every account — there is nothing to buy a plan from. Removing
    # an entry returns the account to no-plan at the next boot, which stops its schedule.
    plan_grants: list[str] = []

    def is_admin_email(self, email: str | None) -> bool:
        """Return True when the given email is configured as admin."""
        if not email:
            return False
        target = email.strip().lower()
        return any(e.strip().lower() == target for e in self.admin_emails if e)

    @property
    def agent(self) -> AgentSettingsView:
        """Typed view over agent-related thresholds (X1)."""
        return AgentSettingsView(
            max_orchestrator_iterations=self.max_orchestrator_iterations,
            agent_wall_clock_timeout_seconds=self.agent_wall_clock_timeout_seconds,
            max_parallel_tool_calls=self.max_parallel_tool_calls,
            max_sub_agent_retries=self.max_sub_agent_retries,
            max_sql_iterations=self.max_sql_iterations,
            max_mcp_iterations=self.max_mcp_iterations,
            max_knowledge_iterations=self.max_knowledge_iterations,
            max_investigation_iterations=self.max_investigation_iterations,
            agent_emergency_synthesis_pct=self.agent_emergency_synthesis_pct,
            history_tail_messages=self.history_tail_messages,
            router_last_turn_char_limit=self.router_last_turn_char_limit,
            history_db_load_limit=self.history_db_load_limit,
            synthesis_data_token_budget_pct=self.synthesis_data_token_budget_pct,
            pipeline_run_ttl_days=self.pipeline_run_ttl_days,
            max_stage_retries=self.max_stage_retries,
            max_pipeline_replans=self.max_pipeline_replans,
            pipeline_max_parallel_stages=self.pipeline_max_parallel_stages,
            pipeline_max_wall_seconds=self.pipeline_max_wall_seconds,
            llm_result_preview_rows=self.llm_result_preview_rows,
            answer_validator_enabled=self.answer_validator_enabled,
            learning_weight_confidence=self.learning_weight_confidence,
            learning_weight_confirmed=self.learning_weight_confirmed,
            learning_weight_applied=self.learning_weight_applied,
            insight_ttl_days_low=self.insight_ttl_days_low,
            insight_ttl_days_warning=self.insight_ttl_days_warning,
            insight_ttl_days_critical=self.insight_ttl_days_critical,
        )

    @model_validator(mode="after")
    def _validate_unpaid_spend_ceilings(self) -> "Settings":
        """A negative dollar ceiling would read as configured and behave as absent."""
        for name in ("no_plan_daily_cost_limit_usd", "trial_daily_cost_limit_usd"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name.upper()} must be >= 0 (0 = no ceiling)")
        return self

    @model_validator(mode="after")
    def _validate_sql_loop_bounds(self) -> "Settings":
        """A bound that silently means "never" is worse than no bound at all."""
        if self.db_connection_ceiling > 0:
            per_process = worst_case_connections_per_process(
                pool_size=self.db_pool_size, overflow=self.db_pool_overflow
            )
            # Two process types (`web`, `worker`) plus one reserved for a human: the
            # saturation on 2026-09-09 was found by a `psql` session failing, and a budget
            # that fills the pooler exactly leaves nobody able to look at the database
            # while it is busy — which is exactly when somebody needs to.
            needed = per_process * 2 + 1
            if needed > self.db_connection_ceiling:
                raise ValueError(
                    f"DB_CONNECTION_CEILING is {self.db_connection_ceiling} but this "
                    f"configuration can hold {per_process} connections per process "
                    f"(db_pool_size={self.db_pool_size} + "
                    f"db_pool_overflow={self.db_pool_overflow} + "
                    f"{_pgvector_pool_size(self.db_pool_size)} for the vector store), "
                    f"which is {needed} across web + worker + one reserved for an "
                    "operator. Either raise the pooler's limit or lower the pools; do not "
                    "leave them disagreeing, which is how this reached 34 against 15."
                )
        if self.db_index_fetch_samples_budget_seconds <= 0:
            raise ValueError(
                "DB_INDEX_FETCH_SAMPLES_BUDGET_SECONDS must be positive (got "
                f"{self.db_index_fetch_samples_budget_seconds}). Not clamped: a `0` that "
                "reads as configured and behaves as absent is how this step came to be "
                "unbounded in the first place."
            )
        if self.connection_test_timeout_seconds <= 0:
            raise ValueError(
                "CONNECTION_TEST_TIMEOUT_SECONDS must be positive (got "
                f"{self.connection_test_timeout_seconds}). A non-positive value reads as "
                "configured and behaves as absent, which is the state C-05 measured at "
                "roughly fourteen minutes per test."
            )
        if self.sql_timeout_breaker_threshold < 1:
            raise ValueError(
                "SQL_TIMEOUT_BREAKER_THRESHOLD must be >= 1 "
                f"(got {self.sql_timeout_breaker_threshold}). A non-positive value "
                "would disable the breaker while still reading as configured."
            )
        if self.sse_max_stream_seconds <= 0:
            raise ValueError(
                "SSE_MAX_STREAM_SECONDS must be positive (got "
                f"{self.sse_max_stream_seconds}). Unbounded is what API-02 was: a route "
                "with no rate limit deciding how long the server holds a pooled "
                "connection."
            )
        return self

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        """Prevent insecure defaults from being used in production.

        Fail closed (F-AUTH-11): treat *any* environment as production unless it is
        an explicit dev/test name, so a missing/mistyped ENVIRONMENT can't silently
        boot with the default JWT secret.
        """
        is_prod = self.environment.strip().lower() not in _SAFE_ENVIRONMENTS
        if not is_prod:
            return self
        if self.jwt_secret == "change-me-in-production":
            raise ValueError(
                "JWT_SECRET must be set to a secure value in production. "
                "Do not use the default 'change-me-in-production'."
            )
        if len(self.jwt_secret) < 32:
            raise ValueError(
                "JWT_SECRET must be at least 32 chars in production. "
                'Generate one with: python -c "import secrets; '
                'print(secrets.token_urlsafe(32))"'
            )
        if not self.master_encryption_key:
            raise ValueError(
                "MASTER_ENCRYPTION_KEY must be set in production. "
                "Generate one with: python -c "
                '"from cryptography.fernet import Fernet; '
                'print(Fernet.generate_key().decode())"'
            )
        if self.debug:
            raise ValueError("DEBUG must be false in production.")
        if "*" in self.cors_origins:
            raise ValueError(
                "CORS_ORIGINS may not contain '*' in production. List concrete origins instead."
            )
        return self

    @model_validator(mode="after")
    def _warn_split_domain_cookie(self) -> "Settings":
        """Warn when the CSRF cookie will be unreadable across subdomains.

        The double-submit CSRF token (T-SEC-3) requires the SPA's JavaScript to
        read the ``cmd_csrf`` cookie and echo it in a header. A host-only cookie
        (empty ``auth_cookie_domain``) set by, e.g., ``api.example.com`` cannot
        be read by a SPA on ``example.com``, which silently breaks every
        cookie-authenticated mutation. This guardrail surfaces that exact
        misconfiguration (the cause of the split-domain login outage) at startup
        without affecting single-host local dev.
        """
        if not (self.auth_cookie_enabled and self.auth_cookie_secure):
            return self
        if self.auth_cookie_domain:
            return self
        remote_hosts = []
        for origin in self.cors_origins:
            parsed = urlparse(origin)
            host = (parsed.hostname or "").lower()
            if parsed.scheme != "https" or not host:
                continue
            if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost"):
                continue
            remote_hosts.append(host)
        if remote_hosts:
            _config_logger.warning(
                "AUTH_COOKIE_DOMAIN is empty while serving cross-origin SPA origins %s. "
                "The CSRF cookie will be host-only and unreadable by a SPA on a different "
                "subdomain, breaking cookie-authenticated mutations. Set AUTH_COOKIE_DOMAIN "
                "to the shared parent domain (e.g. '.example.com').",
                remote_hosts,
            )
        return self

    @model_validator(mode="after")
    def _validate_numeric_ranges(self) -> "Settings":
        """Catch obvious mis-configurations early, regardless of environment."""
        if self.jwt_expire_minutes <= 0:
            raise ValueError("JWT_EXPIRE_MINUTES must be positive.")
        if self.max_orchestrator_iterations <= 0:
            raise ValueError("MAX_ORCHESTRATOR_ITERATIONS must be positive.")
        if not 0.0 < self.agent_emergency_synthesis_pct <= 1.0:
            raise ValueError("AGENT_EMERGENCY_SYNTHESIS_PCT must be in (0, 1].")
        if not 0.0 < self.synthesis_data_token_budget_pct <= 1.0:
            raise ValueError("SYNTHESIS_DATA_TOKEN_BUDGET_PCT must be in (0, 1].")
        if self.session_rotation_threshold_pct <= 0 or self.session_rotation_threshold_pct > 100:
            raise ValueError("SESSION_ROTATION_THRESHOLD_PCT must be in (0, 100].")
        if not 0.0 <= self.tool_dedup_semantic_threshold <= 1.0:
            raise ValueError("TOOL_DEDUP_SEMANTIC_THRESHOLD must be in [0, 1].")
        if not 0.0 <= self.tool_dedup_word_overlap_threshold <= 1.0:
            raise ValueError("TOOL_DEDUP_WORD_OVERLAP_THRESHOLD must be in [0, 1].")
        if self.learning_analyzer_mode not in {"heuristic", "hybrid", "llm_first"}:
            raise ValueError("LEARNING_ANALYZER_MODE must be one of: heuristic, hybrid, llm_first")
        if self.default_llm_provider not in {"openai", "anthropic", "openrouter"}:
            raise ValueError("DEFAULT_LLM_PROVIDER must be one of: openai, anthropic, openrouter")
        if self.default_llm_model_reasoning not in {"default", "off"}:
            raise ValueError(
                "DEFAULT_LLM_MODEL_REASONING must be 'default' or 'off', got "
                f"{self.default_llm_model_reasoning!r}."
            )
        if "/" in self.default_llm_model and self.default_llm_provider != "openrouter":
            raise ValueError(
                "DEFAULT_LLM_MODEL looks like an OpenRouter id "
                f"({self.default_llm_model!r}) but DEFAULT_LLM_PROVIDER is "
                f"{self.default_llm_provider!r} — a native adapter would 404 on it."
            )
        # R1-2: reject unknown SSH host-key policies early so a typo can't
        # silently fall back to the insecure "disabled" behavior at runtime.
        if self.ssh_host_key_policy not in {"disabled", "tofu", "strict"}:
            raise ValueError("SSH_HOST_KEY_POLICY must be one of: disabled, tofu, strict")
        # R5-3: the result-gate correction budget must be non-negative (0 = gate
        # validates but never issues a correction directive).
        if self.orchestrator_max_result_corrections < 0:
            raise ValueError("ORCHESTRATOR_MAX_RESULT_CORRECTIONS must be >= 0.")
        # F-AUTH-08: browsers reject SameSite=None cookies that aren't also Secure,
        # which silently drops the session/CSRF cookies and breaks login. Fail closed.
        if self.auth_cookie_samesite.strip().lower() == "none" and not self.auth_cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE=none requires AUTH_COOKIE_SECURE=true "
                "(browsers drop non-Secure SameSite=None cookies)."
            )
        if self.mcp_token_default_expiry_days < 0:
            raise ValueError("MCP_TOKEN_DEFAULT_EXPIRY_DAYS must be >= 0 (0 = never).")
        # Analytics collection: a zero/negative window would make the collector
        # silently idle (nothing "expected", so nothing ever pending) instead of
        # failing — the exact silent-no-data mode this module exists to prevent.
        # A fused-score floor at or above 1/(rrf_k + 1) discards every document found
        # by only one leg — the dense leg's entire purpose — however well it ranked.
        # It reads as a relevance threshold and behaves as an AND-gate, so it is
        # refused rather than clamped: the operator meant something, and the value
        # cannot deliver it.
        if self.hybrid_min_score >= 1.0 / (max(1, self.hybrid_rrf_k) + 1):
            raise ValueError(
                f"HYBRID_MIN_SCORE={self.hybrid_min_score} is at or above "
                f"1/(HYBRID_RRF_K+1)={1.0 / (max(1, self.hybrid_rrf_k) + 1):.5f}, the most a "
                "document found by one retrieval leg can score. At this value hybrid "
                "retrieval is an AND-gate: single-leg hits are always discarded. Use "
                "HYBRID_MAX_RANK for a rank cut-off."
            )
        if self.hybrid_max_rank < 0:
            raise ValueError("HYBRID_MAX_RANK must be >= 0 (0 = no rank cut-off).")
        if self.analytics_backfill_days <= 0:
            raise ValueError("ANALYTICS_BACKFILL_DAYS must be positive.")
        if self.analytics_refetch_tail_periods < 0:
            raise ValueError("ANALYTICS_REFETCH_TAIL_PERIODS must be >= 0 (0 = no tail).")
        if self.analytics_collect_job_timeout_seconds <= 0:
            raise ValueError("ANALYTICS_COLLECT_JOB_TIMEOUT_SECONDS must be positive.")
        if self.analytics_http_attempts < 1:
            raise ValueError("ANALYTICS_HTTP_ATTEMPTS must be >= 1.")
        if self.analytics_journal_retention_days < 1:
            raise ValueError("ANALYTICS_JOURNAL_RETENTION_DAYS must be >= 1.")
        if self.embedding_upsert_batch_size < 1:
            raise ValueError("EMBEDDING_UPSERT_BATCH_SIZE must be >= 1.")
        if self.daily_sync_connection_job_timeout_seconds <= 0:
            raise ValueError("DAILY_SYNC_CONNECTION_JOB_TIMEOUT_SECONDS must be positive.")
        if self.repo_index_job_timeout_seconds <= 0:
            raise ValueError("REPO_INDEX_JOB_TIMEOUT_SECONDS must be positive.")
        if self.batch_stale_claim_seconds <= 0:
            raise ValueError("BATCH_STALE_CLAIM_SECONDS must be positive.")
        if self.invite_expiry_days <= 0:
            raise ValueError("INVITE_EXPIRY_DAYS must be positive.")
        return self


settings = Settings()

if settings.jwt_secret == "change-me-in-production":
    _config_logger.warning(
        "JWT_SECRET is using the insecure default. Set JWT_SECRET env var for production."
    )
if not settings.master_encryption_key:
    _config_logger.warning("MASTER_ENCRYPTION_KEY is empty. Credential encryption will not work.")
elif settings.master_encryption_key:
    try:
        _raw = base64.urlsafe_b64decode(settings.master_encryption_key)
        if len(_raw) != 32:
            raise ValueError(f"decoded key is {len(_raw)} bytes, expected 32")
    except Exception as _e:
        _config_logger.error(
            "MASTER_ENCRYPTION_KEY is not a valid Fernet key (%s). "
            'Generate one with: python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"',
            _e,
        )
        raise SystemExit(1) from _e
if not (settings.cloudflare_email_api_token and settings.cloudflare_email_account_id):
    _config_logger.warning(
        "CLOUDFLARE_EMAIL_API_TOKEN or CLOUDFLARE_EMAIL_ACCOUNT_ID is empty. "
        "Transactional emails will be skipped."
    )
