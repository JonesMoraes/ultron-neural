# ULTRON Maintenance and 24h Daemon Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Correct the repository's maintenance gaps and add an opt-in 24h daemon with deduplicated heartbeat checks, persistent approvals, quota limits, and authenticated messaging bridges.

**Architecture:** Preserve current desktop and Telegram gateway behavior. Extend existing modules behind additive APIs, keep daemon state in `commercial_paths.get_data_dir()`, and use the repository's model chain and encrypted credential store. External bridges remain opt-in; every mutation is denied, blocked, or checkpointed for explicit approval before dispatch.

**Tech Stack:** Python 3.12, asyncio, SQLite, existing `python-telegram-bot`, FastAPI/uvicorn/httpx, Ollama HTTP tags API, Gemini API, GitHub Actions, Ruff.

**Spec:** User-provided six-point repository review and 24h daemon design in the conversation; repository rules in `AGENTS.md`.

## Global Constraints

- Keep Gemini Live on `gemini-3.8-live` with `v1beta`; use supported text models from `gemini_models.py` and never use Gemini models below 3.6 for chat.
- Store Telegram and Meta credentials in `secret_store.py`; never commit real tokens or example secrets.
- Preserve the existing Telegram gateway, Git rollback checkpoints, task queue, agenda, and desktop shutdown APIs.
- Bind the optional webhook server to loopback by default; authenticate Evolution and Meta callbacks and enforce sender allowlists.
- Do not install services or contact real providers as part of verification; use local tests and simulated end-to-end dispatch unless credentials and provider setup are explicitly available.
- Keep `ultron.ico` tracked because the PyInstaller spec and installers consume it; keep manuals tracked until a release asset workflow can replace those runtime references without breaking offline installs.
- Keep existing user changes in `INICIAR-ULTRON.cmd`, `INICIAR-ULTRON.vbs`, and `launcher_bootstrap.py` untouched.

## Review Focus

- Repeated identical snapshots make no AI call; a changed snapshot calls triage once and records state only after a successful response.
- Expired, already-decided, unauthorized, and concurrently approved checkpoints never execute.
- Unknown autonomous tools require approval; explicitly destructive tools are blocked.
- Missing Ollama, invalid Telegram configuration, unavailable model quota, and bridge shutdown fail closed without exposing secrets.
- Invalid Evolution sender numbers, webhook secrets, Meta signatures, and Meta verification tokens are rejected before processing.

## Task 1: Repository Accuracy, Models, and CI

**Files:** `CLAUDE.md`, `README.md`, `AGENTS.md`, `.github/workflows/ci.yml`, `gemini_models.py`, text model callers and tests.

**Interfaces:** Keep `gemini_models.TEXT_MODELS`, `LIVE_MODEL`, and `text_model_chain(primary)` as the single source of supported conversational model IDs. Keep the Git history unchanged; this checkout is already not shallow.

- [x] Add/update tests proving all text callers use the central model chain and the Live model remains `gemini-3.8-live`.
- [x] Correct stale root-level filenames and executable names in `CLAUDE.md` and `AGENTS.md`.
- [x] Explain that `/mcp-bundle/` is generated/untracked and give the supported restore/build route in `README.md`.
- [x] Check Google’s current model list and update the text-chain order; cite the official model documentation in the repository docs.
- [x] Add a Ruff CI job for fatal errors and a Linux backend job, keeping the Windows backend and frontend jobs.
- [ ] Run focused model/document checks and the repository verification commands.

## Task 2: Measured Module Extraction

**Files:** `elo_tools.py`, `ws_server.py`, new focused domain modules selected from an AST/import/test-reference inventory, and tests that patch legacy module paths.

**Interfaces:** Move one low-coupling domain at a time. Keep `TOOL_REGISTRY`, `get_all_tools()`, and the names imported or patched as `elo_tools.<name>` compatible through explicit re-exports. Keep `ws_server` entrypoints stable. Do not make a wholesale rewrite.

- [x] Record current line/function counts and identify the smallest coherent domain with direct tests and few cross-domain references.
- [x] Add compatibility tests for public imports and existing `patch("elo_tools.…")` usage.
- [x] Extract the sports adapter to `elo_sports_tool.py` and keep its public tool wrapper in `elo_tools.py`.
- [x] Verify the extracted domain's tests and then measure both modules again.
- [x] Document remaining extraction order and coupling in `docs/PLANO-REFATORACAO.md`.

## Task 3: 24h State and Heartbeat Core

**Files:** Add `elo_heartbeat.py`; add approval-store functionality to `elo_checkpoints.py`; add an autonomous quota/model-discovery API to `elo_quota_sentinel.py`; minimally extend `elo_task_queue.py` and `elo_agenda.py` only where read-only snapshots need a stable API; create focused tests.

**Interfaces:**

- `ApprovalCheckpointStore.save_pending(tool_name, args, summary, ttl_seconds=1800) -> ApprovalCheckpoint`
- `ApprovalCheckpointStore.get(id) -> ApprovalCheckpoint | None`
- `ApprovalCheckpointStore.decide(id, decision, now=None) -> ApprovalCheckpoint | None` (atomic pending-only transition, expires stale rows)
- `ApprovalCheckpointStore.list_pending(now=None) -> list[ApprovalCheckpoint]`
- `build_adaptive_models(ollama_url=None, max_triage_size_gb=5.0) -> list[ModelSpec]`
- `run_heartbeat(state, sources, triage, notifier, ...) -> HeartbeatResult`

- [x] Test SQLite persistence, TTL, single-decision concurrency, and bounded JSON arguments.
- [x] Test Ollama discovery sorting/size cap, timeout/offline behavior, and cloud-only fallback using allowed IDs from `gemini_models.py`.
- [x] Test deterministic snapshot hashing, unchanged-state early return, quiet hours, daily autonomous cloud cap, and triage JSON validation.
- [x] Implement read-only sources using the actual queue/agenda APIs; do not treat MCP tool listings as notifications. Add MCP notifications only if the current runtime exposes a real notification API.
- [x] Ensure a triage result cannot invoke a tool directly; all planned side effects become pending checkpoints.

## Task 4: Approval Dispatch and Messaging Bridges

**Files:** Extend `elo_telegram_bot.py` without adding a second polling app; extend `tool_policy.py` with an autonomous risk decision API; add `elo_whatsapp_bridge.py`, `elo_meta_bridge.py`, and focused tests; update `requirements.txt` only for direct dependencies.

**Interfaces:**

- Reuse the existing Telegram `Application` and allowlist; add `/status`, `/aprovar <id>`, `/recusar <id>`, and inline buttons.
- `evaluate_autonomous_tool(tool_name, args) -> RiskLevel`, with explicit safe/approval/blocked outcomes and unknown tools defaulting to approval.
- Evolution webhook: process only authenticated direct messages from the configured number; support status and approve/reject commands.
- Meta webhook: verify subscription challenge and `X-Hub-Signature-256`; allow only explicitly configured page/account identifiers; expose approved outbound operations through named handlers.
- [x] Test unauthorized users/senders, duplicate and expired decisions, missing configuration, invalid HMAC/signatures, and network shutdown.
- [x] Test no bridge can run a mutation before an approved, unexpired checkpoint has been atomically claimed.
- [x] Add the optional local-only Evolution Compose file with required secret interpolation and document Evolution/Meta setup without real credentials.

## Task 5: Daemon Lifecycle, Status, and Operator Docs

**Files:** Add `elo_daemon_24h.py`, a systemd unit template, `docs/DAEMON-24H.md`, and smoke tests.

**Interfaces:** Start Telegram, optional webhook server, and heartbeat as managed asyncio tasks; handle SIGINT/SIGTERM; shut down all clients/tasks cleanly. Default heartbeat interval is 15 minutes, with a configurable quiet window and a hard autonomous cloud token cap. Bind webhook host to `127.0.0.1` unless explicitly configured.

- [x] Test missing credentials exits before starting network services, signal-driven shutdown, and service task cleanup.
- [x] Add a simulated end-to-end smoke test that creates a checkpoint, receives an approval via a fake notifier, and invokes only a registered test handler.
- [x] Document Windows NSSM and Linux systemd installation, environment variables, status checks, and how to stop the desktop Telegram gateway before running the standalone daemon with the same bot token.
- [ ] Run the full Python and frontend suites, Ruff, and inspect the final diff. Report that real Telegram/Evolution/Meta E2E remains unverified unless credentials and provider setup are available.

## Execution Notes

- Work in the current checkout without resetting or staging unrelated user edits.
- Implement tasks in order, keeping each public API additive and independently verifiable.
- Do not install a Windows/Linux service, launch Docker, register webhooks, or send real messages during implementation.
- A commit or patch can be prepared after implementation if requested; do not rewrite repository history.
