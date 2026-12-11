# Inventário de capacidades

Legenda de uso: **Claude** = exclusivo do Claude Code · **Codex** = exclusivo do Codex · **Ambos** = compartilhado.
Levantamento feito em 2026-12-11 nesta máquina (DESKTOP-J62KT60). Versões não verificadas aparecem como "n/d".

## Skills de colaboração (projeto)

| Item | Origem | Local | Para quê | Uso |
|---|---|---|---|---|
| `handoff` | criada neste projeto | `.claude/skills/handoff/`, `.agents/skills/handoff/` | atualizar HANDOFF, CHANGELOG, DECISOES | Ambos |
| `retomar` | criada neste projeto | `.claude/skills/retomar/`, `.agents/skills/retomar/` | resumo "onde paramos" e próxima ação | Ambos |

## Skills do produto ULTRON (não são dos agentes de desenvolvimento)

`skills/` na raiz: conexao-direta-aparelhos, conversa-natural, delegate-skills, document-to-action-items, grounded-citations, humanizer, learned, mantes-revisao-defensiva, meeting-action-items, planning-with-files, rtk-terminal, skill-retrieval, weekly-review-planning. Carregadas pelo próprio aplicativo; os agentes só as editam se a tarefa pedir.

## Claude Code

- Versão/CLI: n/d (comando `claude` não está no PATH desta sessão de levantamento).
- Hook `Stop` em `.claude/settings.json` (projeto): chama `scripts/handoff-check.ps1 -Lembrete`. **Claude**.
- Sem plugins, MCPs ou skills de usuário (`~/.claude`) encontrados. Verificar no Claude Code com `/plugin`, `/mcp` e `/hooks`.

## Codex (`~/.codex/config.toml`)

- Modelo `gpt-6.1-sol`, reasoning `high`, sandbox `elevated`; projeto marcado `trusted`. **Codex**.
- Plugins ativos (marketplaces `openai-primary-runtime` e `openai-bundled`): documents, pdf, spreadsheets, presentations, template-creator, codex-app-tools, browser, unified-computer-use, chrome, computer-use, visualize. **Codex**.
- MCP: `node_repl` (runtime Node do Codex). **Codex**.
- Skills de usuário: apenas `.system`. `~/.agents/skills` não existe.
- Atenção: `~/.codex/auth.json` contém credenciais; nunca copiar nem documentar.

## Ferramentas do repositório (Ambos)

Python 3.12 (`.venv`), Node (v26.14.0 nesta máquina), Git 2.56.1, Gradle/JDK 17 para Android, PyInstaller. Comandos em `AGENTS.md`.

## MCP compartilhado

Nenhum servidor MCP de projeto configurado (`.mcp.json` não existe). Quando houver, registrar aqui:
- Claude Code: entrada em `.mcp.json` (`mcpServers`).
- Codex: bloco `[mcp_servers.<nome>]` em `~/.codex/config.toml` com o mesmo `command`/`args`.
- Observação: o ULTRON tem seu próprio gerenciador de MCP (`mcp_registry.py`, `mcp_presets.py`, `docs/GUIA-MCP.md`), separado do dos agentes.

## Verificar na próxima sessão

Versão do Claude Code; se lê `AGENTS.md` direto (por isso o `@AGENTS.md`); caminhos do Codex no Windows.
