# HANDOFF — estado atual

> Sobrescrever a cada handoff (o histórico fica no `CHANGELOG_AGENTES.md`). Histórico antigo: `docs/HANDOFF_ARQUIVO.md`.

- **Data/hora:** 2026-12-11 16:05
- **Agente:** Claude (sessão de chat com Desktop Commander; não é o Claude Code CLI)
- **Dono da tarefa agora:** ninguém (livre para o próximo agente assumir; marcar aqui ao começar)
- **Branch / commit:** `main` / base `3778b8b`; a infraestrutura foi commitada logo depois (ver `git log -n 1`). Ficaram fora do commit, por já estarem modificados antes: `docs/ANDROID-APK.md` e `tools/browser-agent/native-host/com.openai.codexextension.json`.

## Objetivo da tarefa
Montar a infraestrutura de colaboração Claude Code ↔ Codex (contexto compartilhado, skills, scripts, hook).

## Estado atual
- **Feito:** `AGENTS.md` mesclado; `CLAUDE.md` adaptador; `docs/` com HANDOFF, CHANGELOG_AGENTES, DECISOES, CAPACIDADES; HANDOFF antigo arquivado; skills `handoff`/`retomar` em `.claude/` e `.agents/`; `scripts/handoff-check.ps1`, `handoff-check.py`, `sync-agents.ps1`; hook Stop; `.gitignore` ajustado; backups em `.agent-backup/`.
- **Em andamento:** nada. Ciclo de handoff validado (scripts OK).
- **Pendente (precisa de decisão do usuário):** hook git `pre-commit`; instalação de plugins sugeridos; teste dos scripts/hook dentro do Claude Code e do Codex reais.

## Arquivos alterados
- `AGENTS.md` — regras mescladas + comandos + protocolo de colaboração (original em `.agent-backup/AGENTS.md.bak`).
- `CLAUDE.md` — reduzido a `@AGENTS.md` + específicos (original em `.agent-backup/`).
- `HANDOFF.md` (raiz) — virou ponteiro; conteúdo antigo em `docs/HANDOFF_ARQUIVO.md`.
- `docs/HANDOFF.md`, `CHANGELOG_AGENTES.md`, `DECISOES.md`, `CAPACIDADES.md` — novos.
- `.claude/skills/{handoff,retomar}`, `.agents/skills/{handoff,retomar}`, `.claude/settings.json` — novos.
- `scripts/handoff-check.ps1`, `scripts/handoff-check.py`, `scripts/sync-agents.ps1` — novos.
- `.gitignore` — acrescentadas entradas locais.
- Já estavam modificados antes (não tocados por mim): `docs/ANDROID-APK.md`, `tools/browser-agent/native-host/com.openai.codexextension.json`.

## Comandos rodados e resultado
- `git status`, `git log`: ok. Resultado de `handoff-check.ps1` e `sync-agents.ps1 -Check`: ver CHANGELOG (executados após a criação).
- Testes/build/lint do produto: NÃO executados (nenhum código-fonte alterado).

## Decisões e hipóteses
- D-001 a D-003 em `docs/DECISOES.md`.
- Hipótese: o Claude Code importa `AGENTS.md` via `@AGENTS.md`; leitura nativa não verificada.

## O que foi tentado e NÃO funcionou
- Nada falhou. Observação: `claude` e `codex` não estão no PATH do PowerShell desta máquina, então as versões não foram obtidas.

## Riscos e pontos de atenção
- Scripts nunca foram rodados por um agente dentro do Claude Code/Codex reais; testar ali.
- Cópias das skills em dois lugares: rodar `scripts/sync-agents.ps1` após editar uma delas.
- `~/.codex/auth.json` tem credenciais: não ler nem copiar.

## PRÓXIMA AÇÃO
Abrir o Claude Code (ou o Codex) neste repositório, rodar a skill `retomar` e confirmar que o hook Stop e os scripts funcionam nesses ambientes; depois decidir sobre o `pre-commit` e os plugins.

## Perguntas em aberto para o usuário
1. Quer instalar o hook git `pre-commit` que avisa se há código sem entrada no CHANGELOG?
2. Quer revisar a lista de plugins/skills sugeridos em `docs/CAPACIDADES.md`?
3. Os dois arquivos que ficaram fora do commit (`docs/ANDROID-APK.md` e o native-host do Codex) devem ser commitados, descartados ou mantidos como estão?
