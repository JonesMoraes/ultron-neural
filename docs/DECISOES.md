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


## D-004 – 2026-12-11 – Validar conteúdo e data declarada do HANDOFF

- **Decisão:** exigir metadados e seções com conteúdo; interpretar `Data/hora` no formato local `AAAA-MM-DD HH:MM` e compará-la ao commit com precisão de minuto. O hook Stop também informa erros estruturais e avisos em JSON, sem bloquear a saída.
- **Alternativas descartadas:** procurar somente títulos (aceitava campos vazios); usar apenas a data de modificação do arquivo (uma cópia/checkout mascarava contexto antigo).
- **Motivo:** o estado declarado deve ser verificável mesmo depois de alternar agente ou checkout. Os casos inválidos foram reproduzidos antes da correção e cobertos nos validadores PowerShell e Python.
- **Status:** ativa.

## D-005 – 2026-12-11 – Reutilizar infraestrutura e distinguir cache de capacidades ativas

- **Decisão:** preservar a estrutura existente; manter inventário por pacote/versão/origem e distinguir TOML ativo, cache e capacidades da sessão. Não acrescentar MCP ou instalar plugins para o fluxo de handoff, pois shell e Git já o atendem.
- **Alternativas descartadas:** recriar regras/documentos já versionados; tratar todo pacote em cache como conectado; instalar integrações sem necessidade concreta.
- **Motivo:** cumprir a colaboração com mudanças mínimas e sem depender de contas externas. Hook Git pre-commit continua opcional e depende de aprovação específica.
- **Status:** ativa.

## D-006 – 2026-12-14 – Anexos não autorizam configuração MCP

- **Decisão:** process_chat_attachment trata arquivos como dados, inclusive JSON com mcpServers/mcp_servers. Não cadastra, substitui nem habilita servidores; configuração continua no fluxo explícito do painel.
- **Alternativas descartadas:** habilitar automaticamente ou importar silenciosamente como disabled, pois ambas alteram configuração durante análise de conteúdo.
- **Motivo:** correção S4-R07 autorizada pelo usuário. Um documento pode conter comandos de terceiro e IDs já existentes; anexar/analisar não deve conceder execução ou sobrescrita.
- **Status:** ativa.

## D-007 – 2026-12-18 – Testes Node em tests/js/, testes Python em tests/

- **Decisão:** os testes Node (`*.test.mjs` e os helpers `hud-test-utils.mjs` e `frontend-module.mjs`) ficam em `tests/js/`. Os testes Python continuam em `tests/`. Os módulos Python seguem na raiz.
- **Alternativas descartadas:** dividir em `tests/py/` e `tests/js/` (69 arquivos Python calculam a raiz com `parents[1]` ou `.parent.parent`); mover os módulos Python para `ultron_core/` (ver `docs/arquitetura/PLANO-REFATORACAO.md`).
- **Motivo:** separar os dois tipos de teste editando só os `.mjs`, com uma regra uniforme de caminho (um `../` a mais). A suíte Node deu 326 aprovados antes e depois.
- **Status:** ativa.
