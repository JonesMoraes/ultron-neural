# AGENTS.md — Guia Técnico de Arquitetura para IA Evoluir o ULTRON Neural v2.8.1

Este documento é a **fonte de verdade técnica** para qualquer assistente de IA (Antigravity, Cursor, Claude Code, Codex, Windsurf, Copilot) que receba a missão de manter, corrigir ou adicionar novas funcionalidades ao **ULTRON Neural v2.8.1**.

---

## 1. Regras de Ouro (Invariantes que a IA NUNCA Deve Quebrar)

1. **Modelos Google Gemini e Versão da API (`v1beta`):**
   - **Voz em Tempo Real (Live WebSocket `bidiGenerateContent`):** Use **sempre `gemini-3.8-live`** (centralizado em `gemini_models.py`; exposto por `elo_config.py` e usado em `ws_server.py`) com `http_options={'api_version': 'v1beta'}`.
   - **Chamadas HTTP de Texto (`generateContent`):** Use os IDs definidos em `gemini_models.py`: **`gemini-3.8-flash`** como primário e fallback automático para **`gemini-3.6-flash`**. O endpoint `gemini-3.8-live` é exclusivo para WebSocket `bidiGenerateContent` e não deve ser usado em `generateContent` HTTP.
   - **Verificação de modelos:** Antes de cada release, confira os IDs e o estado dos modelos na [lista oficial da Gemini API](https://ai.google.dev/gemini-api/docs/models) e atualize `gemini_models.py`, os testes e esta regra juntos. Última conferência: 2026-12-03. A lista atual não apresenta Gemini 3.7 Flash; mantenha IDs fora dela apenas durante migração explícita.
   - **NUNCA utilize modelos legados abaixo de 3.6** (como `gemini-3.5-*`, `gemini-2.5-*`, `gemini-2.0-*` ou `gemini-1.5-*`). Os modelos adotados pelo ULTRON são 3.6 Flash, 3.8 Flash e 3.8 Live; confira a lista oficial antes de cada release.
2. **Fluxo de Trabalho (Código-Fonte Primeiro):**
   - Sempre edite os arquivos do código-fonte primeiro (`*.py` na raiz e `frontend/src/*.ts` / `frontend/src/*.css`).
   - Sempre que alterar qualquer arquivo dentro de `frontend/src/` ou `frontend/index.html`, execute `cd frontend && npm run build` para atualizar `frontend/dist/`, pois o servidor Python (`ws_server.py`) e o executável (`ultron.spec`) servem os arquivos compilados de `frontend/dist/`.
- Sempre que alterar arquivos em `android/`, compile com `cd android && gradlew.bat assembleDebug` (ou `assembleRelease` / `bundleRelease`) e atualize `docs/ANDROID-APK.md`.
3. **Leveza Gráfica e Zero Vazamento de Memória / Processos:**
   - Mantenha os efeitos de transparência (`backdrop-filter: blur(...)`) leves (`<= 6px` em painéis principais e `3px–4px` em cartões) para não sobrecarregar a GPU integrada do usuário.
   - Preserve o ciclo de encerramento limpo em `elo_desktop_app.py` (`terminate_profile_browser_processes`, `--disable-background-mode`), `ws_server.py` (`/api/app/client-closed`, `should_auto_shutdown`) e `frontend/src/main.ts` (`teardownEloClient` em `pagehide`/`beforeunload`, desconexão de nós WebAudio em `onended`).
4. **Segurança e Cofre de Credenciais:**
   - A chave de API do usuário é salva criptografada via DPAPI no Windows (`%LOCALAPPDATA%\EloCommercial\secrets.dpapi`) ou `keyring` no Linux/macOS por `secret_store.py`. Nunca grave chaves reais do usuário em arquivos versionados no código-fonte.
   - Respeite a política de permissões em `tool_policy.py` (`files`, `internet`, `browser`, `computer`, `terminal`, `media`).

---

## Regras de implementação e verificação

- Ferramentas: função tipada com docstring e `@_tool_hook` em `elo_tools.py`, registro em `TOOL_REGISTRY` e permissão em `tool_policy.py` (`SAFE_LOCAL` para funções locais seguras, ou o conjunto adequado em `GROUPS`; ferramenta fora de ambos é bloqueada).
- HUDs: sanitize textos dinâmicos com `escapeHtml(...)` ou `textContent` contra XSS.
- Após mudar código-fonte, execute na ordem: build do frontend se afetado, todos os testes Python e todos os testes Node; os comandos estão em `docs/DEVELOPMENT.md`.
- Recompile o executável com PyInstaller somente quando o usuário pedir.
- O daemon autônomo (`elo_daemon_24h.py`) é opt-in e separado do desktop; consulte [`docs/operacao/DAEMON-24H.md`](docs/operacao/DAEMON-24H.md) antes de habilitar serviços ou webhooks (`elo_whatsapp_bridge.py`, `elo_meta_bridge.py`). Não configure credenciais reais em arquivos versionados.

## Leitura condicional

- Leia [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) apenas se a tarefa tocar responsabilidades dos componentes, integração entre módulos ou portas/comunicação local.
- Leia [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) apenas se a tarefa tocar código-fonte, ferramentas, HUDs, personalidade ou empacotamento; contém receitas e o checklist obrigatório.
- Leia [docs/PROMPT_TEMPLATE.md](docs/PROMPT_TEMPLATE.md) apenas se a tarefa tocar a elaboração de um pedido de implementação.
- Leia [docs/CODEX_ECONOMY.md](docs/CODEX_ECONOMY.md) apenas se a tarefa tocar configuração de modelo ou MCPs do Codex.

## Modo econômico

- Ler somente os arquivos citados na tarefa e os documentos exigidos pelos ponteiros condicionais acima; nunca varrer o repositório inteiro.
- Entregar diff mínimo, sem explicações, salvo pedido explícito.
- Rodar testes/lint localmente e reportar apenas falhas relevantes; preservar o checklist obrigatório para mudanças de código-fonte.
- Sugerir `/compact` em sessões longas e `/new` ao trocar de tarefa.

## Comandos de build, teste e execução

- Dependências Python: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` (Windows) ou `./.venv/bin/pip install -r requirements.txt` (Linux/macOS).
- Build do frontend (`frontend/dist`): `cd frontend && npm run build && cd ..`
- Iniciar o ULTRON: `.\.venv\Scripts\python.exe elo_desktop_app.py` (ou `INICIAR-ULTRON.cmd`).
- Testes Python: `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` (usar `ELO_DATA_DIR` temporário).
- Testes Node: `node --test --test-concurrency=1 tests/js/*.test.mjs` (não rodar junto do build Android).
- Android: `cd android && gradlew.bat assembleDebug` (JDK 17).
- Executável: `.\.venv\Scripts\pyinstaller.exe --noconfirm --clean ultron.spec` (só quando o usuário pedir).
- Lint: não há configurado neste projeto.

## Não mexer sem pedido explícito

`.venv/`, `frontend/node_modules/`, `frontend/dist/` (só via build), `*.dpapi`, cofres de credenciais, `musicas/`, `tools/browser-agent/native-host/com.openai.codexextension.json` (específico desta máquina).

## Colaboração entre agentes (Claude Code ↔ Codex)

Este arquivo é a **fonte única das regras**. `CLAUDE.md` apenas o importa. Contexto compartilhado em `docs/`:
`HANDOFF.md` (estado atual), `CHANGELOG_AGENTES.md` (diário append-only), `DECISOES.md` (decisões), `CAPACIDADES.md` (plugins/skills/MCPs). O histórico antigo está em `docs/HANDOFF_ARQUIVO.md`; o `HANDOFF.md` da raiz só aponta para `docs/HANDOFF.md`.

### Antes de começar qualquer tarefa
1. Ler `docs/HANDOFF.md`, as últimas entradas de `docs/CHANGELOG_AGENTES.md` e `docs/DECISOES.md`.
2. Rodar `git status` e `git log -n 10`.
3. Resumir em 5 linhas o que entendeu e só então agir (skill `retomar`).

### Durante
- Registrar decisões importantes em `docs/DECISOES.md` e tentativas que falharam no HANDOFF, para o outro agente não repetir.
- Um único agente "dono" por tarefa: antes de editar, marcar o dono no HANDOFF. Trabalho paralelo exige branches ou `git worktree` separados.

### Ao terminar (ou antes de pausa/limite de contexto/cota)
- Atualizar `docs/HANDOFF.md` e acrescentar uma entrada em `docs/CHANGELOG_AGENTES.md` (skill `handoff`).
- Validar com `scripts/handoff-check.ps1`.

### Regras de ouro do contexto
- Nunca apagar entradas antigas do CHANGELOG. Nunca reescrever decisões: adicionar uma nova que substitua a antiga.
- Nenhum segredo, token ou senha nesses arquivos.
- Sem commits, instalações globais ou exclusões sem aprovação do usuário.
- Escopo mínimo (projeto legado): alterar só o necessário; sem refatorar fora do escopo nem atualizar dependências sem autorização.
- Formato do HANDOFF e do CHANGELOG: ver os modelos dentro dos próprios arquivos em `docs/`.
- Skills `handoff` e `retomar` existem em `.claude/skills/` e `.agents/skills/` (cópias idênticas; sincronizar com `scripts/sync-agents.ps1`).
