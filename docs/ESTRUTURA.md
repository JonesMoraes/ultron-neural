# Estrutura do projeto

O backend Python usa layout plano de propósito: os módulos ficam na raiz e se importam pelo nome (`import elo_tools`). Os testes, o `ultron.spec`, o instalador e os launchers dependem disso, e vários módulos calculam caminhos a partir de `__file__`. Não mova módulos sem antes ler `docs/arquitetura/PLANO-REFATORACAO.md`.

## Pastas

| Pasta | Conteúdo |
|---|---|
| `frontend/` | HUD em TypeScript (Vite). `src/`, `public/`, `tests/`, `previews/`. `dist/` e `node_modules/` são gerados. |
| `android/` | App Android nativo (Gradle). |
| `tools/` | Ferramentas auxiliares: `browser-agent`, `codex-bridge`, `computer-use`, `remote-access`. |
| `ultron_core/` | Camada de serviços compartilhada (`integrations/`). |
| `skills/` | Skills do assistente. |
| `tests/` | Testes Python (`test_*.py`) na raiz da pasta e testes Node (`*.test.mjs`) em `tests/js/`. |
| `scripts/` | Scripts de apoio: handoff, Android, firewall, preparação do instalador, `GIT-SYNC.cmd`. |
| `packaging/`, `Assets/` | Instalador e recursos de empacotamento. |
| `docs/` | Documentação. Veja `docs/README.md`. |

## Módulos Python da raiz, por domínio

**Servidor e interface:** `ws_server`, `ws_http_routes`, `ws_sessions`, `ws_hud`, `web_gemini_server`, `elo_desktop_app`, `holographic`, `launch_support`, `startup_welcome`, `remote_access`.

**Registro central e políticas de ferramentas:** `elo_tools` (registro), `tool_policy`, `elo_file_guard`.

**Ferramentas por domínio:** `elo_file_tools`, `elo_command_tools`, `elo_window_tools`, `elo_document_tools`, `elo_image_tools`, `elo_map_tools`, `elo_search_tools`, `elo_integration_tools`, `elo_agenda_tools`, `elo_diary_tools`, `elo_media_tools`, `elo_browser_tools`, `elo_mcp_tools`, `elo_sports_tool`.

**Agentes e autonomia:** `elo_agent_runtime`, `elo_agent_daemon`, `elo_daemon_24h`, `elo_subagent_engine`, `elo_task_queue`, `elo_cron`, `elo_heartbeat`, `elo_checkpoints`, `elo_process_watchdog`, `elo_quota_sentinel`, `elo_learning_loop`, `elo_reasoning`, `elo_conatus`.

**Modelos, persona e memória:** `chatbot_gemini_text`, `gemini_models`, `personas`, `extra_skills`, `elo_memory`, `elo_diary`, `elo_preference_cards`, `elo_notion_brain`, `elo_agenda`.

**Mídia:** `elo_music`, `elo_youtube`, `elo_video_editor`, `elo_presentation`, `elo_photo_library`, `elo_face_db`.

**Integrações e MCP:** `elo_google_bridge`, `elo_meta_bridge`, `elo_whatsapp_bridge`, `elo_telegram_bot`, `mcp_registry`, `mcp_runtime`, `mcp_presets`, `mcp_hud`.

**Clima, esportes e documentos Office:** `met_weather`, `weather_agent`, `espn_scores`, `office_extractor`, `office_workflows`.

**Configuração, segredos e manutenção:** `elo_config`, `commercial_paths`, `secret_store`, `dependency_manager`, `elo_updater`, `elo_doctor`, `elo_manual`, `installer_packaging`.

## Arquivos que precisam ficar na raiz

- Launcher único: `ultron.py` (prepara o ambiente, abre o app, encerra serviços e cria o atalho).
- Build e instalador: `GERAR-ULTRON.ps1`, `GERAR-EXECUTAVEL-LINUX.sh`, `ultron.spec`, `packaging/ultron.iss`, `docs/operacao/MCP-BUNDLE.md`, `LEIA-ME_PRIMEIROS_PASSOS.txt`, `MANUAL_DO_USUARIO_ULTRON.pdf`.
- Identidade do assistente, lida pelo código e pelo build Android: `ULTRON_SOUL.md`, `JINX_SOUL.md`.
- Dependências e contexto de agentes: `requirements*.txt`, `AGENTS.md`, `CLAUDE.md`, `HANDOFF.md`.
