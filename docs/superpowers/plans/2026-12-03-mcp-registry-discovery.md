# MCP Registry Discovery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add official MCP Registry discovery and explicit safe installation to ULTRON's existing Conexões MCP screen.

**Architecture:** A separate backend module proxies the fixed official Registry host, normalizes active latest records, and allows only validated npm stdio or HTTPS Streamable HTTP installs. The frontend keeps curated presets intact and adds a clearly unverified, paginated directory shelf.

**Tech Stack:** Python stdlib HTTP/urllib, existing ULTRON config/DPAPI and MCP installer, TypeScript, HTML/CSS, unittest, node:test, npm build.

**Spec:** `docs/superpowers/specs/2026-12-03-mcp-registry-discovery-design.md`

## Global Constraints

- Registry base URL is fixed to `https://registry.modelcontextprotocol.io`.
- Search query must contain at least three Unicode characters; requests use `version=latest` and only `status == active` and `isLatest == true` records are shown.
- Registry entries remain labeled “Diretório oficial · não verificado pelo ULTRON”.
- Install only pinned npm stdio or HTTPS Streamable HTTP; do not execute Registry command strings.
- Never log or return secret values; persist credentials through the existing encrypted config path.
- Frontend effects remain within the repository's existing lightweight styling conventions.

## Review Focus

- Registry short query, malformed JSON, outage, empty result, and cursor continuation: backend tests cover safe errors, fixed filters, and preserved pagination.
- Malformed or inactive/latest flags: normalization tests ensure these cannot appear installable.
- Package names, versions, executable metadata, and environment-variable names: install tests ensure only validated metadata reaches the installer/config.
- Remote URLs including userinfo, HTTP, localhost, private and link-local hosts: validation tests reject them.
- Registry result text containing markup and unsupported package types: frontend tests verify text escaping and disabled install state.

---

### Task 1: Registry search and normalization

**Files:** Create `mcp_registry.py`; create `tests/test_mcp_registry.py`.

**Interfaces:** `search_servers(query: str, cursor: str = "") -> dict` returns normalized `servers`, `next_cursor`, and `error`; it only contacts the fixed official host.

- [x] Test >=3-character query, fixed `version=latest`, active/latest filtering, cursor forwarding, malformed records and upstream failure with mocked `urlopen`.
- [x] Implement bounded request/read timeouts and normalized transport/package/env metadata.
- [x] Run targeted and full Python suites successfully.

### Task 2: Safe Registry install API

**Files:** Modify `ws_server.py`; modify `tests/test_mcp_marketplace.py`.

**Interfaces:** GET `/api/mcp/registry/search?q=&cursor=`; POST `/api/mcp/registry/install` accepts only `name`, `version`, and secret `env` values, then re-fetches the exact Registry detail before installing.

- [x] Test search route, supported npm install path, missing required credential, and rejection of unsupported or untrusted metadata without config changes.
- [x] Implement `urlopen`-mockable detail fetch, strict npm package/version/env validation, safe remote HTTPS URL validation, persistence via `elo_config.save_config`, and public secret masking.
- [x] Run targeted and full Python suites successfully.

### Task 3: Directory shelf UI

**Files:** Modify `frontend/index.html`, `frontend/src/settings.ts`, `frontend/src/settings.css`; modify `tests/frontend-settings.test.mjs`.

- [x] Add separately labeled Registry search controls/results and test short query, pagination, result trust label, and unsupported install state.
- [x] Implement debounced search, next-page navigation, safe text rendering, review/credential dialog, and separate Registry install request.
- [x] Run frontend tests and `cd frontend && npm run build`; confirm both pass.

> The production build copies `frontend/recovered/` into `frontend/dist/`; therefore the active marketplace implementation is in `frontend/recovered/assets/marketplace.js` and `frontend/recovered/index.html`. The parallel `frontend/src/` implementation was also updated to keep the source version aligned.

### Task 4: Full verification and visual review

**Files:** Update this plan ledger only.

- [x] Run `\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` (664 passed).
- [x] Run `node --test tests/*.test.mjs` (189 passed) and `git diff --check`.
- [x] Open ULTRON and leave the MCP marketplace visible for user review; live search for `filesystem` returned official Registry results.

## Workspace and review notes

- Existing checkout was retained because the user asked to implement in the local project. Unrelated pre-existing edits were left untouched; the user-facing cost is that this feature shares the existing working tree and is not isolated in a worktree.
- Self-review was performed without a delegated reviewer. The UI has separate provenance, supported-format state, explicit review before install, and disabled actions for unsupported entries.
