# AGENTS.md — Guia Técnico de Arquitetura para IA Evoluir o ULTRON Neural v2.8.1

Este documento é a **fonte de verdade técnica** para qualquer assistente de IA (Antigravity, Cursor, Claude Code, Codex, Windsurf, Copilot) que receba a missão de manter, corrigir ou adicionar novas funcionalidades ao **ULTRON Neural v2.8.1**.

---

## 1. Regras de Ouro (Invariantes que a IA NUNCA Deve Quebrar)

1. **Modelos Google Gemini e Versão da API (`v1beta`):**
   - **Voz em Tempo Real (Live WebSocket `bidiGenerateContent`):** Use **sempre `gemini-3.8-live`** (variável `ELO_GEMINI_MODEL` / `live_model` em `elo_config.py` e `ws_server.py`) com `http_options={'api_version': 'v1beta'}`.
   - **Chamadas HTTP de Texto (`generateContent`):** Use **`gemini-3.7-flash`** como primário e fallback automático para **`gemini-3.8-flash`** e **`gemini-3.6-flash`** em `text_model` (`elo_config.py`, `chatbot_gemini_text.py`, `elo_memory.py`). **Nota técnica:** O endpoint `gemini-3.8-live` é exclusivo para WebSocket `bidiGenerateContent` e retorna `404` se chamado em `generateContent` HTTP.
   - **NUNCA utilize modelos legados abaixo de 3.6** (como `gemini-3.5-*`, `gemini-2.5-*`, `gemini-2.0-*` ou `gemini-1.5-*`). Os modelos oficiais e vigentes são estritamente 3.6 Flash, 3.7 Flash, 3.8 Flash e 3.8 Live.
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

## Continuidade e Handoff (Troca de Agente)

- Se existir um arquivo `HANDOFF.md` na raiz do projeto, leia-o antes de qualquer outra ação e continue a partir do próximo passo indicado.
- Ao concluir qualquer etapa, atingir cerca de 80% da cota ou quando o usuário solicitar pausa, atualize o `HANDOFF.md` na raiz com:
  1. Objetivo atual (o que está sendo implementado ou corrigido).
  2. Arquivos alterados (lista exata e motivo de cada mudança).
  3. Build e testes (comandos executados como `npm run build`, `unittest` e `node --test`, e se passaram ou falharam).
  4. Riscos, dependências e abordagens descartadas (para o próximo agente não repetir erros ou quebrar módulos existentes).
  5. Próximo passo exato que o próximo agente deve executar primeiro.
- Regra de escopo mínimo (projeto legado): altere apenas o estritamente necessário para a tarefa atual; é proibido refatorar código antigo fora do escopo ou atualizar dependências sem autorização explícita.
