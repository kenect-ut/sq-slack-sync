# sq-slack-sync

Hourly Kubernetes CronJob that syncs Squadcast on-call schedules into Slack user groups, and optionally into Slack channel topics.

**Stack:** Python 3.14 · httpx (async) · pydantic v2 · Docker · GKE CronJob (`ops` namespace) · **no CI**

## Project Structure

Flat single-package Python app — there are no build modules and no `pyproject.toml`.

- **`main.py`** — entry point and orchestration; `asyncio.run(main())`
- **`squadcast_client.py`** — Squadcast GraphQL client and the pydantic models for `whoIsOncall`
- **`slack_client.py`** — Slack Web API client and its user models
- **`config.py`** — loads `config.json` over a `DEFAULT_CONFIG` baseline
- **`env.py`** — environment access; loads `.env` if present
- **`setup.py`** — packaging; reads `requirements.txt` into `install_requires`
- **`tests/`** — medium tests, fixtures, shared setup
- **`deployment/`** — CronJob manifest and Secret template (namespace `ops`)
- **`manifests/`** — Slack app manifests (declarative app config, not deployed by us)

## Build, Test & Run

There is **no CI in this repo** — no `.github/workflows`, no CircleCI config. Nothing validates a PR
automatically, so every change must be validated locally and the evidence stated in the PR.

```bash
# Setup (dev deps include runtime deps via -r requirements.txt)
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt

# Test and lint
pytest                      # NOT `python -m pytest` — see Anti-Patterns
ruff check .

# Build the runtime image (installs requirements.txt only)
docker build -t sq-slack-sync .

# Run locally: requires SQUADCAST_REFRESH_TOKEN, SQUADCAST_TEAM_ID, SLACK_BOT_TOKEN
python main.py
docker compose up           # reads the same vars from the environment or .env
```

Runtime image is ~169MB. If it jumps by tens of MB, something test-only leaked into
`requirements.txt`.

## Upstream Fork Policy

This repo is a **public fork of `SquadcastHub/sq-slack-sync`**. Both remotes are usually configured
locally: `origin` = `kenect-ut`, `upstream` = `SquadcastHub`.

- **Always check upstream before making a change.** `git fetch upstream && git log upstream/master`.
  If upstream already fixed it, prefer pulling their change over diverging further.
- Upstream's default branch is **`master`**; ours is **`main`**. They are not the same branch name.
- Upstream has been dormant since July 2025, so expect the check to come back empty — do it anyway
  and say so in the PR, rather than skipping it.
- We deliberately carry local divergence: CODEOWNERS, CVE hardening in the `Dockerfile`, the
  Kubernetes deployment, and the test suite. Do not "clean these up" to match upstream.

## Workflow Rules

**Implementation Process:**

1. Small and KTLO changes (version bumps, adding tests, config edits) may be implemented directly.
2. Structural changes — architecture, the Squadcast/Slack API contracts, deployment shape, adding a
   dependency — require a plan presented and approved before any file is edited.
3. Never commit, push, or open a pull request unless explicitly asked.

**Git Process:**

1. Branch off the current default with the **bare ticket key**: `DEVX-1234` — no prefix, no suffix.
2. Commit subject: `DEVX-1234 Short summary` — ticket, space, no colon.
3. Every commit ends with `ai-usage: <none|some|all>` and, when not `none`, `ai-tool: <claude|cursor|codex>`.
4. `gh` must be given `--repo kenect-ut/sq-slack-sync` on this repo (see Anti-Patterns).
5. One commit per change; follow-ups amend and force-push with `--force-with-lease`.

**Dependencies:**

- DON'T add or upgrade dependencies unless explicitly requested.
- `requirements.txt` = runtime only. `requirements-dev.txt` = test and lint tools; it starts with
  `-r requirements.txt` so one install covers both.

**Code Changes:**

- Follow existing patterns in the file you are editing.
- Keep this file current: when you change a convention, boundary, or dependency documented here,
  update this AGENTS.md in the same change — a stale AGENTS.md misleads every future agent.

## General Coding Standards

- **Async throughout.** Both API clients subclass `httpx.AsyncClient`; call sites use `await`.
- **pydantic v2 models** for every API payload. `Participant.participant` is a discriminated union
  resolved by the `user_or_squad` function, which returns `"squad"` when the payload has `members`.
- **Custom exceptions** wrap transport failures: `SquadcastAPIError` and `SlackAPIError`, each
  carrying a message plus the status/error code and response body. Catch `httpx.HTTPError` and
  re-raise as one of these; never let a raw httpx error escape a client.
- **Slack success is `resp_data["ok"]`**, not the HTTP status. Slack returns 200 on logical failures.
- **Logging** via a module-level `logger = logging.getLogger(__name__)`. Never `print()`.
- **Environment access via `env.get(name, default=None)`**, not `os.getenv`. It exits with code 2 when
  a variable is required and missing.
- **Exit codes** in `main()`: `2` for a missing env var or a Squadcast/Slack API error, `3` for
  anything unexpected. Preserve these — the CronJob's failure semantics depend on them.
- Use `ConfigDict` for new pydantic model config. The existing class-based `class Config:` blocks are
  deprecated and emit `PydanticDeprecatedSince20`; they break at pydantic v3.

## Anti-Patterns

- **Never commit real identifiers.** This is a **public** repo. No real emails, employee names,
  Squadcast schedule names or IDs, team IDs, or Slack usergroup/channel IDs. Fixtures derived from a
  live API response must be scrubbed and generalized first, then grepped to confirm nothing survived.
- **Never validate with `python -m pytest` alone.** That form puts the cwd on `sys.path` and hides
  import-path bugs. Use the bare `pytest` console script — that is what a human and any future CI job
  runs. `pytest.ini` sets `pythonpath = .` precisely so this works; don't remove it.
- **Never put test or lint tools in `requirements.txt`.** The `Dockerfile` and `setup.py` both read
  it, so anything added there ships into the production CronJob image and is declared as a runtime
  dependency of the package. They belong in `requirements-dev.txt`.
- **Never run `gh` here without `--repo kenect-ut/sq-slack-sync`.** On a fork, `gh` resolves to the
  upstream parent, so `gh pr create` targets `SquadcastHub` and fails with a confusing
  "No commits between..." error. The same trap makes `gh repo view` report `master` as the default
  branch when ours is `main`.

**Known traps in the existing code** (not bugs to fix opportunistically, but they will bite you):

- `squadcast_client.py` reads `SQUADCAST_TENANCY` at **module scope**, so the value is frozen by the
  first import. Tests must set it before importing the app — that is what `tests/conftest.py` does.
- `SquadcastClient.__init__` performs a **synchronous** `httpx.get` to exchange the refresh token, so
  merely constructing the client does network I/O and must be mocked.
- `main.py` opens a `logging.FileHandler` at **import time**, writing `squadcast_slack_sync.log` into
  the current directory. It is gitignored via `*.log`, but it will fail on a read-only filesystem.

## Testing Strategy

Medium tests per ADR 019: run the real `main()` end to end and mock only the outbound HTTP boundary.
Assert on what the job **sends to Slack**, never on internal state.

- **`respx`** mocks httpx by URL — no local server, no DI, no TLS setup needed.
- **`tests/conftest.py`** sets env vars at import time (before the app is imported) and exposes
  `AUTH_URL` / `GRAPHQL_URL` / `SLACK_URL` plus the `whoisoncall` fixture.
- **`tests/fixtures/whoisoncall.json`** mirrors a real Squadcast response with identifiers
  generalized. It deliberately includes a schedule with **empty `tags`** (which the job skips), plus a
  squad participant and a `slack-channel-id` tag — the last two do not occur in current production
  data, so they exist only to keep those branches covered.
- **Prove a new test can fail.** Mutate the code it covers, confirm that test goes red, then restore.
  A test that has never failed has not been shown to test anything.
- Close any `httpx.AsyncClient` you construct in a test (`async with`), or it leaks a pool and raises
  `ResourceWarning`.

## Deployment

- `deployment/cronjob.yaml` — CronJob `sq-slack-sync` in namespace `ops`, hourly (`0 * * * *`).
- Credentials come from the Kubernetes Secret `sq-slack-sync` in `ops`.
  `deployment/secrets.yaml` is a **placeholder template**, not real values.
- Image: `us.gcr.io/kenect-service-dev/sq-slack-sync:secure`.
- **The channel-topic feature is currently dormant.** No production schedule carries a
  `slack-channel-id` tag, so `format_channel_topic` / `get_channel_topic` / `set_channel_topic` never
  run in production. They are covered by tests only. Don't assume that path is exercised.

## Module Dependencies

Flat — one package, no submodules.

```
main.py  →  squadcast_client.py, slack_client.py, config.py, env.py
squadcast_client.py  →  env.py
slack_client.py      →  (httpx, pydantic only)
config.py, env.py    →  (stdlib + dotenv only)
```

Key rule: **`slack_client.py` and `squadcast_client.py` MUST NOT import each other or `main`.** Each
owns exactly one external API; orchestration between them belongs in `main.py`.
