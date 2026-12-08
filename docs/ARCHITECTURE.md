# Arquitetura e comunicação do ULTRON Neural

## 2. Mapa Completo do Código-Fonte

### Backend Python (Raiz do Projeto)
| Arquivo | Responsabilidade |
|---|---|
| `web_gemini_server.py` | Ponto de entrada principal da aplicação (`ultron.spec` / `INICIAR-ULTRON.cmd`). Inicializa o backend, logging de falhas (`faulthandler`) e a janela dedicada da interface. |
| `elo_desktop_app.py` | Orquestrador desktop que gerencia os servidores locais, abre a janela dedicada do Chrome/Edge/Chromium em modo `--app` e encerra processos filhos ao fechar. |
| `ws_server.py` | Coração da comunicação: servidor HTTP/REST (`13000` / `8765`), proxy WebSocket do Gemini Live (`18765` / `8766`) e barramento WebSocket de eventos holográficos (`18766` / `8767`). Conecta os callbacks de HUD de `elo_tools.py` para enviar eventos JSON em tempo real ao frontend. |
| `elo_tools.py` | Registro central de mais de 150 ferramentas (`get_all_tools()`; o `TOOL_REGISTRY` também guarda aliases, como `navigate_diary`). A contagem atual sai de `tool_policy.get_capability_catalog()`. As ferramentas que o Elo e a Jinx podem chamar durante a conversa por voz ou texto (incluindo `computer_move_window`, previsão meteorológica multi-dias, Mapa Planetário 3D + Satélite e `open_chrome_chatgpt_extension`). |
| `tool_policy.py` | Camada de autorização *fail-closed*: `SAFE_LOCAL` (funções locais sempre disponíveis) e `GROUPS` por categoria de permissão (`files`, `internet`, `browser`, `computer`, `terminal`, `media`); ferramenta fora de ambos é bloqueada. O modo autônomo só aceita `AUTONOMOUS_READ_ONLY`, e `authorize_path` valida as pastas permitidas (`allowed_paths`). |
| `elo_config.py` | Leitura/gravação atômica de `config.json`, migração automática de modelos, validação de localização, teste real de chave e cota (`test_api_key`) e classificação amigável de erros da API (`classify_provider_error`). |
| `elo_agenda.py` & `elo_google_bridge.py` | Agenda Interna compartilhada entre Elo & Jinx + ponte OAuth 2.0 Loopback com PKCE para Google Calendar. |
| `elo_doctor.py` & `elo_manual.py` | Sistema de autodiagnóstico (Elo Doctor) e índice interativo do Manual do Usuário. |
| `elo_quota_sentinel.py` & `elo_subagent_engine.py` | Sentinela inteligente de cotas/chaves Gemini e motor de orquestração de subagentes (`specs/`). |
| `elo_preference_cards.py` & `elo_process_watchdog.py` | Cartões de preferências do usuário e watchdog de processos em segundo plano. |
| `elo_music.py` | Motor musical local, indexação de pastas e controle universal de mídia do Windows. |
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
| `ultron.spec` & `installer.iss` | Especificações do PyInstaller (`Elo.exe`) e Inno Setup (`Instalar_ULTRON_Neural-2.8.1.exe`). |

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

