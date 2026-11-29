# ULTRON Hermes Capabilities Implementation Plan

> **For agentic workers:** Implement tasks in order; each phase ends with the repository verification checklist. Preserve all unrelated working-tree changes.

**Goal:** Add Telegram gateway, rollback checkpoints, continuous learning, natural-language schedules, persistent background jobs, and parallel delegation to ULTRON.

**Architecture:** Keep integrations in focused Python modules and reuse `GeminiTextChat.ask()` plus `elo_tools`/`tool_policy` instead of duplicating tool execution. Persist schedules and non-secret settings in config, credentials in `secret_store.py`, and checkpoints in a separate data-directory repository. Add tests for each interface before wiring lifecycle.

**Tech Stack:** Python, `python-telegram-bot`, APScheduler, `google-genai`, asyncio, unittest, Node test runner.

**Spec:** User request, `AGENTS.md`, and Agent Skills specification at https://agentskills.io/specification.

## Global Constraints

- Live WebSocket uses `gemini-3.8-live` with API `v1beta`; text uses `gemini-3.7-flash`, fallback `gemini-3.8-flash` then `gemini-3.6-flash`.
- Change source first; when frontend source changes, run `cd frontend && npm run build`.
- Never persist credentials in `config.json`; use `secret_store.py`.
- Respect `tool_policy.py`, preserve clean shutdown, and retain existing working-tree changes.
- After each phase run Python unittest discovery and `node --test tests/*.test.mjs`; report runtime/tool failures accurately.

## Review Focus

- Telegram update from an unauthorized sender: reject before processing; test allowlist and fail-closed default.
- Missing Telegram token or optional package: service stays disabled and emits safe diagnostics; test no secret leak.
- Rollback path escaping the checkpoint root or uncommitted unrelated files: refuse destructive operation; test isolation.
- Ambiguous natural-language schedule or invalid timezone: request clarification / reject without persisting; test parser boundaries.
- Long-running child with stalled output or cancellation: retain bounded output and accurate status; test lifecycle.

---

### Task 1: Telegram Gateway

**Files:** Create `elo_telegram_bot.py`; modify `elo_process_watchdog.py`, `secret_store.py` integration as needed, `requirements.txt`; create `tests/test_telegram_gateway.py`.

**Interfaces:** Consume `ws_server._get_gemini_chat(persona)` and `GeminiTextChat.ask(user_text, ...)`; expose `start_service()`, `stop_service()`, and `handle_text_message(...)`. Store Telegram token and allowed sender IDs in the encrypted secret store, not config. Reject senders unless explicitly allowlisted. Voice input/output must use supported Gemini models and shared text pipeline; do not call the Live-only model via HTTP generateContent.

- [ ] Test fail-closed sender authorization, missing credentials, persona selection, and chat pipeline delegation.
- [ ] Add optional dependency `python-telegram-bot` and lifecycle-managed background service; avoid blocking the desktop startup if unavailable or unconfigured.
- [ ] Implement voice update handling using supported Gemini APIs and bounded file sizes; do not introduce unsupported TTS model IDs.
- [ ] Run full verification checklist.

### Task 2: Checkpoints and Rollback

**Files:** Create `elo_checkpoints.py`; modify `elo_tools.py`, `tool_policy.py`; create `tests/test_checkpoints.py`.

**Interfaces:** `create_checkpoint(paths: list[str], reason: str) -> str`, `list_checkpoints(limit: int = 50) -> list[dict]`, `rollback_checkpoint(checkpoint_id: str) -> str`. Store isolated Git history under `%LOCALAPPDATA%/EloCommercial/checkpoints/`, maximum 50. Checkpoint before `write_file`, `replace_in_file`, patching, or file-mutating terminal commands; rollback must verify ID and constrained paths.

- [ ] Test checkpoint count cap, rollback identity, and refusal on path escape / missing Git repository.
- [ ] Integrate automatic pre-operation checkpointing without changing command execution semantics; register rollback tool and permissions.
- [ ] Run full verification checklist.

### Task 3: Learning Loop and User Model

**Files:** Create `elo_learning_loop.py`; modify `elo_preference_cards.py`, `extra_skills.py`, `elo_memory.py`; create `skills/learned/README.md` and `tests/test_learning_loop.py`.

**Interfaces:** `extract_lesson(conversation: list[dict]) -> dict | None` uses configured text chain with `gemini-3.7-flash` primary; `save_as_skill(name: str, content: str, triggers: list[str] | None = None) -> Path`; `refine_skill(name: str, feedback: str) -> Path`. Skills use Agent Skills-compatible Markdown frontmatter, slash-command discovery, maximum five stacked skills, and named bundles. Durable preference detection proposes persistence; it does not silently save without user confirmation. Extend user model with projects, decisions, style, and workflows while retaining legacy card compatibility.

- [ ] Test markdown validity, safe names, explicit confirmation gate, max-five stacking, and legacy preference loading.
- [ ] Implement extraction/save/refine and context assembly.
- [ ] Run full verification checklist.

### Task 4: Natural-Language Cron

**Files:** Create `elo_cron.py`; modify `elo_config.py`, `met_weather.py`, `espn_scores.py`, `elo_diary.py`, lifecycle owner; create `tests/test_elo_cron.py`.

**Interfaces:** `parse_schedule(text: str, timezone_name: str | None = None) -> dict`; `add_job(schedule: dict, delivery: str, payload: dict) -> str`; `remove_job(job_id: str) -> bool`. APScheduler jobs persist as sanitized non-secret config data; dispatch to authorized Telegram chat or desktop HUD; compose existing weather/scores/diary functions, never duplicate their fetching logic.

- [ ] Test accepted schedule examples, ambiguity rejection, time zone handling, persistence, and safe delivery routing.
- [ ] Add APScheduler dependency, service lifecycle and bounded task execution.
- [ ] Run full verification checklist.

### Task 5: Background Terminal and Parallel Subagents

**Files:** Modify `elo_process_watchdog.py`, `elo_tools.py`, `elo_subagent_engine.py`, `tool_policy.py`; create tests for jobs and parallel dispatch.

**Interfaces:** `start_background_job(name: str, command: str, cwd: str | None = None) -> str`; `check_background_job(task_id: str) -> dict`; `delegate_task(tasks: list[dict], max_parallel: int = 10) -> list[dict]`. Keep bounded output; use Windows-compatible subprocess pipes/process groups (PTY only where supported, with documented fallback). Subagent context is isolated; return summaries only; cap at 10 concurrent tasks and cancel/clean up on shutdown.

- [ ] Test job status/output bounds, permission enforcement, concurrency cap, isolation, summary-only results, and cleanup.
- [ ] Implement bounded async parallel execution and tools.
- [ ] Run full verification checklist.
