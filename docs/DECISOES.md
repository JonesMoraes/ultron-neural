# Registro de decisões

Regra: nunca reescrever decisões antigas. Para mudar uma, acrescentar uma nova entrada que cite e substitua a anterior (`Substitui: D-00X`).

Formato: `## D-NNN – AAAA-MM-DD – título` com **Decisão**, **Alternativas descartadas**, **Motivo**, **Status** (ativa / substituída por D-NNN).

---

## D-001 – 2026-12-11 – AGENTS.md como fonte única; CLAUDE.md como adaptador

- **Decisão:** regras vivem em `AGENTS.md`; `CLAUDE.md` começa com `@AGENTS.md` e traz só o específico do Claude.
- **Alternativas descartadas:** manter regras duplicadas nos dois arquivos (diverge com o tempo); symlink (exige modo desenvolvedor no Windows).
- **Motivo:** o Codex lê `AGENTS.md`; o import `@` garante que o Claude Code leia o mesmo conteúdo.
- **Status:** ativa.

## D-002 – 2026-12-11 – Handoff oficial em docs/HANDOFF.md

- **Decisão:** `docs/HANDOFF.md` é o estado atual. O antigo `HANDOFF.md` da raiz foi preservado em `docs/HANDOFF_ARQUIVO.md`; a raiz mantém um ponteiro de uma linha.
- **Alternativas descartadas:** manter a raiz como oficial (formato antigo, sem campos de dono/hash/falhas).
- **Motivo:** formato único e rastreável; ponteiro evita quebrar instruções antigas.
- **Status:** ativa. Aprovada pelo usuário.

## D-003 – 2026-12-11 – Skills de colaboração duplicadas por cópia

- **Decisão:** `.claude/skills/` e `.agents/skills/` com cópias idênticas, sincronizadas por `scripts/sync-agents.ps1`.
- **Alternativas descartadas:** symlink (Windows); mover as skills do produto em `skills/` (são do ULTRON, não dos agentes).
- **Motivo:** funcionar no Windows sem privilégios.
- **Status:** ativa.
