# MCP Registry Discovery in ULTRON

## Intent

Expand the MCP library from the current 26 entries (23 curated presets and 3 first-party integrations) to a searchable directory backed by the official MCP Registry. Users should discover more services without ULTRON suggesting that every registry entry has been reviewed or tested by ULTRON.

## Current State

- `mcp_presets.py` contains 23 curated MCP presets.
- `ws_server.py` adds 3 first-party integrations and exposes the combined list through `/api/mcp/presets`.
- `frontend/src/settings.ts` renders that list in the MCP Marketplace and installs a preset through `/api/mcp/presets/install`.
- ULTRON supports stdio and Streamable HTTP MCP transports. npm installs use a stable ULTRON-managed directory; credentials are persisted through the existing DPAPI-backed config path.
- The Hermes native plugin catalog is a separate extension format. Its plugins cannot be installed as MCP servers by this feature.

## Approaches

1. **Grow a static curated list.** Add a few dozen integrations and manually pin, test, and maintain every entry. This keeps each item predictable but cannot approach the breadth the user asked for and requires frequent catalog edits.
2. **Search the official MCP Registry alongside the curated list (selected).** Keep existing entries as the ULTRON-verified shelf and add live discovery for the much larger registry. Mark registry results as not reviewed by ULTRON, show their transport and required environment variables, and only install formats ULTRON can safely prepare. This provides broad discovery while preserving a clear trust distinction.

## Goals

- Search the official MCP Registry from the existing Conexões MCP screen.
- Keep the curated ULTRON shelf visible and distinguish it from community registry results.
- Show the registry name, description, current version, active/deprecated state, transport, package or remote endpoint, declared environment-variable names, and supported/unsupported status before installation.
- Allow pagination and category/transport filters over search results.
- Support installation of Registry entries that declare a pinned npm package for stdio or a supported Streamable HTTP endpoint. Do not execute arbitrary `command` strings supplied by registry metadata.
- Reuse ULTRON's stable package installation, connection test, secret store, and MCP permission flow where applicable.
- Keep failed installs out of the saved server list; never expose or log secret values.

## Safety and Trust Display

- The curated shelf uses a label such as **Testado pelo ULTRON** only where ULTRON has actually tested the listed server/version.
- Registry entries use **Diretório oficial · não verificado pelo ULTRON**. Presence in the registry is provenance, not an ULTRON security review.
- Show a review step before installing a community entry. It summarizes the package/version or HTTPS endpoint, required environment-variable names, and any unsupported transport/authentication.
- Support only active latest versions. Do not install deprecated, deleted, or superseded versions implicitly.
- Do not enable unsupported package types (for example OCI/Docker or Python packages in this first release); show why they cannot be installed yet.
- For registry-declared HTTP servers, require HTTPS except explicit loopback development entries, and prevent loopback/private/link-local destinations from being used as an arbitrary backend probe.
- Preserve all existing permission checks and store credentials only in the encrypted secret store.

## Proposed UX

1. Conexões MCP keeps a **Curados pelo ULTRON** shelf and adds a **Diretório MCP** shelf.
2. The directory search requires at least three characters, supports next-page navigation, and shows a clear no-results/offline state. The Registry search endpoint matches server names, so filters over descriptions and metadata apply to the returned page rather than claiming a full-text Registry search.
3. Each result card displays source/trust, active latest version, transport, package/endpoint, declared credential names, and whether ULTRON supports installation.
4. Selecting **Instalar** opens a review step. Supported npm/HTTP entries use the existing secure credential capture. Installation is explicit; the server's final enabled state is shown and can be changed in the card.
5. After installation, the normal per-card **Testar** action validates the MCP handshake and reports the live tool count.

## API and Implementation Boundaries

- Add a backend proxy for Registry search/details with a fixed base host `registry.modelcontextprotocol.io`; do not accept an arbitrary upstream URL from the client.
- Use the stable Registry API `/v0.1/servers` with `version=latest`, a bounded page size, `search`, and opaque `metadata.nextCursor`. Retain the same filters when requesting later pages and check the Registry's official active status metadata.
- Normalize Registry metadata into a separate result type; do not mix community results into `mcp_presets.py` or represent them as ULTRON-verified presets.
- Add a separate install path that validates the selected registry record, supported transport/package type, endpoint, command metadata, and environment-variable names before using the existing config and secret-store APIs.
- Keep the first release limited to npm stdio and HTTPS Streamable HTTP; OAuth and other package managers remain visible as unsupported until ULTRON implements those flows.
- Do not add Hermes-native plugin execution or load remote plugin code in the ULTRON process.

## Non-Goals

- Import or execute Hermes plugins.
- Claim that registry publication is a security audit.
- Install every result automatically or expose all discovered tools without the user's existing MCP permissions.
- Mirror the full Registry into a static source file.

## Acceptance Criteria

- A search query of three or more characters returns active latest results and pagination works without duplicating older versions.
- Registry results are visually and textually distinct from ULTRON-tested entries.
- Unsupported transport/package/authentication types cannot be installed and have an actionable explanation.
- A supported npm/HTTP MCP can be installed, credentials remain masked/encrypted, and its normal Testar button completes a handshake or explains the failure.
- Registry outage, HTTP 422 for short query, malformed records, and empty results do not break the existing curated marketplace.
- The ULTRON settings UI is opened at the end for the user to review the resulting marketplace.

## Approval

This is a design proposal. Implementation starts after the user approves it.

## References

- Official Registry API reference: https://github.com/modelcontextprotocol/registry/blob/main/docs/reference/api/official-registry-api.md
- Official Registry project: https://github.com/modelcontextprotocol/registry
- Hermes MCP documentation (MCP catalog separated from the native plugin catalog): https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mcp.md
- Hermes plugin catalog documentation: https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/plugin-catalog.md
