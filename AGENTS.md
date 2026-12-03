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

## 2. Mapa Completo do Código-Fonte

### Backend Python (Raiz do Projeto)
| Arquivo | Responsabilidade |
|---|---|
| `web_gemini_server.py` | Ponto de entrada principal da aplicação (`ultron.spec` / `INICIAR-ULTRON.cmd`). Inicializa o backend, logging de falhas (`faulthandler`) e a janela dedicada da interface. |
| `elo_desktop_app.py` | Orquestrador desktop que gerencia os servidores locais, abre a janela dedicada do Chrome/Edge/Chromium em modo `--app` e encerra processos filhos ao fechar. |
| `ws_server.py` | Coração da comunicação: servidor HTTP/REST (`13000` / `8765`), proxy WebSocket do Gemini Live (`18765` / `8766`) e barramento WebSocket de eventos holográficos (`18766` / `8767`). Conecta os callbacks de HUD de `elo_tools.py` para enviar eventos JSON em tempo real ao frontend. |
| `elo_tools.py` | Registro central de mais de 85 ferramentas (`TOOL_REGISTRY` e `get_all_tools()`) que o Elo e a Jinx podem chamar durante a conversa por voz ou texto (incluindo `computer_move_window`, previsão meteorológica multi-dias, Mapa Planetário 3D + Satélite e `open_chrome_chatgpt_extension`). |
| `tool_policy.py` | Camada de autorização e segurança por categoria de permissão (`files`, `internet`, `browser`, `computer`, `terminal`, `media`) e validação de pastas permitidas (`allowed_paths`). |
| `elo_config.py` | Leitura/gravação atômica de `config.json`, migração automática de modelos, validação de localização, teste real de chave e cota (`test_api_key`) e classificação amigável de erros da API (`classify_provider_error`). |
| `elo_agenda.py` & `elo_google_bridge.py` | Agenda Interna compartilhada entre Elo & Jinx + ponte OAuth 2.0 Loopback com PKCE para Google Calendar. |
| `elo_doctor.py` & `elo_manual.py` | Sistema de autodiagnóstico (Elo Doctor) e índice interativo do Manual do Usuário. |
| `elo_quota_sentinel.py` & `elo_subagent_engine.py` | Sentinela inteligente de cotas/chaves Gemini e motor de orquestração de subagentes (`specs/`). |
| `elo_heartbeat.py`, `elo_checkpoints.py` e `elo_daemon_24h.py` | Coleta autônoma opcional, checkpoints SQLite com TTL e daemon separado com limite de cota e aprovação humana. |
| `elo_whatsapp_bridge.py` & `elo_meta_bridge.py` | Webhooks externos opcionais para Evolution API e Meta; autenticados e conectados ao checkpoint de aprovação. |
| `espn_scores.py` & `elo_sports_tool.py` | Consulta ESPN e integração da ferramenta de placares com Google grounding e HUD, reexportada por `elo_tools.py`. |
| `elo_preference_cards.py` & `elo_process_watchdog.py` | Cartões de preferências do usuário e watchdog de processos em segundo plano. |
| `elo_music.py` | Motor musical local (`AC DC - Highway to Hell.mp3`, indexação de pastas) e controle universal de mídia do Windows. |
| `elo_memory.py` | Memória persistente separada por persona (`elo` / `jinx`), recuperação de contexto e auto-compactação com Gemini. |
| `elo_diary.py` | Gerenciamento do Diário Pessoal em Markdown por persona (criação, listagem e busca de notas). |
| `elo_conatus.py` | Motor de estado vital, humor e energia (Conatus) do agente. |
| `holographic.py` | Controle do espaço de trabalho holográfico e projeções de partículas 3D (`projection_catalog.json`). |
| `met_weather.py` & `weather_agent.py` | Integração meteorológica multi-dias (hoje, amanhã, fim de semana, próximos 7 dias e probabilidade horária de chuva) combinando MET Norway, Open-Meteo e Google Weather Grounding. |
| `espn_scores.py` | Busca de placares e jogos esportivos em tempo real na API da ESPN. |
| `mcp_runtime.py` | Cliente Model Context Protocol para listar e invocar ferramentas de servidores MCP externos configurados pelo usuário. |
| `mcp_presets.py` | Catálogo curado e verificado do Marketplace MCP (20 presets: npm `npx`, binário oficial e presets próprios do ULTRON), com downloads idempotentes para `%TEMP%\Ultron\mcp\bin` e contagem de ferramentas medida ao vivo. |
| `personas.py` | Definição das personas (`elo` e `jinx`), vozes padrão e roteamento por caminho/comando. |
| `secret_store.py` | Cofre criptografado nativo (Windows DPAPI / Linux & macOS Keyring). |
| `commercial_paths.py` | Resolve o diretório de dados do usuário (`%LOCALAPPDATA%\EloCommercial` ou `ELO_DATA_DIR`). |
| `tools/computer-use/` | Motor nativo de visão e automação desktop no Windows (`SendInput`, UI Automation, `SetWindowPos`, captura DWM). |
| `tools/browser-agent/` | Ponte de automação do navegador Google Chrome via extensão ChatGPT / Codex (`hehggadaopoacecdllhhajmbjkdcmajg`). |
| `tools/codex-bridge/` | Servidor MCP de integração direta com o OpenAI Codex CLI / Desktop. |
| `ultron.spec` & `packaging/ultron.iss` | Especificações do PyInstaller (`dist/ULTRON/ULTRON.exe`) e Inno Setup. `installer.iss` na raiz é legado. |

### Frontend TypeScript / Three.js (`frontend/`)
| Arquivo | Responsabilidade |
|---|---|
| `frontend/index.html` | Estrutura DOM principal: canvas 3D (`#orb-canvas`), containers dos HUDs holográficos, gaveta do diário, painel de chat e modal completo de configurações (`#settings-modal`). |
| `frontend/src/main.ts` | Orquestrador do frontend: conexão WebSocket com as portas `8766` (Live Audio PCM 16kHz/24kHz) e `8767` (Eventos HUD), captura de microfone/câmera/tela, renderização de todos os HUDs holográficos (Pesquisa, Clima, Esportes, Música, Buscador de Pastas, Lousa, Documentos, Imagens, Conatus, Guardião, Relógio, Diário) e limpeza de recursos (`teardownEloClient`). |
| `frontend/src/orb.ts` | Motor 3D Three.js/WebGL: partículas do orbe, reação espectral ao áudio, transições de cor Elo/Jinx, morfagem para busto 3D e sistema solar. |
| `frontend/src/settings.ts` | Lógica do Painel de Controle: abas Geral & Chave, Vozes (Elo & Jinx), Localização & Clima, SOUL do Agente e Conexões MCP (cartões visuais, repositório oficial e editor JSON). |
| `frontend/src/style.css` | Estilos gerais da interface e de todos os cartões e HUDs holográficos. |
| `frontend/src/settings.css` | Estilos do Painel de Controle, botões e cartões MCP. |

---

## 3. Portas Locais (Loopback `127.0.0.1`)

No modo desktop padrão (`elo_desktop_app.py` / `ws_server.py`):
- **`127.0.0.1:8765` (HTTP & API REST):** Serve a interface (`frontend/dist`) e as rotas `/api/config`, `/api/status`, `/api/chat`, `/api/diary/*`, `/api/memory/*`, `/api/music/*`, `/api/app/client-closed`.
- **`127.0.0.1:8766` (WebSocket Gemini Live):** Streaming de áudio PCM bidirecional, visão (frames JPEG de câmera/tela) e execução de `tool_call` em tempo real.
- **`127.0.0.1:8767` (WebSocket de Eventos Holográficos):** Canal push instantâneo do backend Python para o frontend TypeScript abrir/atualizar HUDs holográficos na tela.

---

## 4. Receitas Passo a Passo para a IA Criar Novas Funcionalidades

### Receita A: Como Adicionar uma Nova Ferramenta (Tool) para o Elo Usar por Voz ou Texto

1. **Crie a função tipada e com docstring clara em [`elo_tools.py`](./elo_tools.py):**
   - O SDK `google-genai` lê a assinatura de tipos Python (`str`, `int`, `bool`, `float`) e a docstring da função para ensinar ao Gemini quando e como chamá-la.
   ```python
   @_tool_hook
   def minha_nova_ferramenta(consulta: str, limite: int = 5) -> str:
       """Descreva claramente para o Gemini o que esta ferramenta faz e quando usá-la.

       Args:
           consulta: O termo ou comando que o usuário pediu.
           limite: Quantidade máxima de itens para retornar.
       """
       # Sua lógica aqui
       return f"Resultado processado para {consulta} (limite={limite})."
   ```
2. **Registre a função no dicionário `TOOL_REGISTRY` no final de [`elo_tools.py`](./elo_tools.py):**
   ```python
   TOOL_REGISTRY["minha_nova_ferramenta"] = minha_nova_ferramenta
   ```
3. **Defina a permissão em [`tool_policy.py`](./tool_policy.py):**
   - Se a ferramenta for segura e não acessar arquivos privados nem comandos de sistema (ex.: cálculo, relógio, humor, HUD visual), adicione o nome dela ao conjunto `SAFE_TOOLS` em `tool_policy.py`.
   - Se ela acessar internet externa, coloque em `CATEGORY_TOOLS['internet']`; se manipular arquivos locais, coloque em `CATEGORY_TOOLS['files']`.

### Receita B: Como Projetar um Novo Card / HUD Holográfico na Tela

1. **No Backend ([`elo_tools.py`](./elo_tools.py) e [`ws_server.py`](./ws_server.py)):**
   - Em `ws_server.py`, a função `_broadcast_event_sync({"type": "meu_novo_hud", "data": {...}})` envia qualquer payload JSON em tempo real para o WebSocket `8767` do frontend.
   - Você pode registrar um callback em `elo_tools.py` (seguindo o padrão de `_on_weather_hud`, `_on_music_hud`, `_on_blackboard_hud`) e conectá-lo em `ws_server.py`.
2. **No Frontend ([`frontend/src/main.ts`](./frontend/src/main.ts) e [`frontend/src/style.css`](./frontend/src/style.css)):**
   - No listener do WebSocket de eventos em `frontend/src/main.ts`, adicione o tratamento para `msg.type === "meu_novo_hud"`.
   - Sempre sanitize textos dinâmicos com `escapeHtml(...)` ou `textContent` para manter a segurança contra XSS (verifique os testes em `tests/frontend-*.test.mjs`).
   - Recompile o frontend:
     ```powershell
     cd frontend
     npm run build
     cd ..
     ```

### Receita C: Como Alterar a Personalidade Padrão do Elo ou da Jinx
- Edite [`ELO_SOUL.md`](./ELO_SOUL.md) (para o Elo) ou [`JINX_SOUL.md`](./JINX_SOUL.md) (para a Jinx).
- Se o usuário já tiver um perfil salvo em `%LOCALAPPDATA%\EloCommercial\ELO_SOUL.md`, ele também pode clicar em **Restaurar Padrão** na aba **SOUL do Agente** do Painel de Controle para carregar o novo arquivo padrão do código-fonte.

---

## 5. Checklist de Verificação Obrigatória Após Qualquer Mudança

Sempre que concluir uma alteração no código-fonte, execute na ordem:

```powershell
# 1. Se alterou arquivos em frontend/, compile o bundle de produção:
cd frontend
npm run build
cd ..

# 2. Rode todos os testes unitários e de integração do Backend Python:
# Inclui testes de chaveamento de personas (test_live_persona_switch.py), telemetria de hardware HUD (test_hardware_telemetry_hud.py) e roteamento de música local (test_music_player_disambiguation.py):
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"

# 3. Rode todos os testes de segurança e interface do Frontend:
node --test tests/*.test.mjs

# 4. (Se o usuário pedir para atualizar o executável):
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean ultron.spec
```

O daemon autônomo é opt-in e separado do desktop; consulte [`docs/DAEMON-24H.md`](docs/DAEMON-24H.md) antes de habilitar serviços ou webhooks. Não configure credenciais reais em arquivos versionados.
