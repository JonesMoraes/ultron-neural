# Daemon ULTRON 24h (experimental e opt-in)

O daemon é um processo separado do aplicativo desktop. Ele coleta tarefas locais pendentes e compromissos próximos, compara um snapshot persistente, faz triagem apenas quando o snapshot muda e pede aprovação antes de ações externas ou que não estejam na lista de leitura segura. Nenhuma rotina autônoma é habilitada ao iniciar o desktop.

## Requisitos e primeiro início

Use o mesmo Python/venv do projeto e instale `requirements.txt`. Configure no cofre do ULTRON um bot Telegram e ao menos um ID numérico autorizado. O daemon lê os dados do cofre; variáveis de ambiente podem substituir o token/IDs para um serviço. Evite colocar tokens em arquivos versionados ou na linha de comando.

Variáveis opcionais:

| Variável | Padrão | Uso |
|---|---|---|
| `ELO_HEARTBEAT_MINUTES` | `15` | Intervalo normal, mínimo de 1 minuto. |
| `ELO_HEARTBEAT_QUIET_START` / `ELO_HEARTBEAT_QUIET_END` | `0` / `7` | Janela no horário de Brasília em que o intervalo quadruplica. |
| `ELO_AUTONOMOUS_DAILY_CAP` | `300000` | Teto de tokens estimados/registrados da nuvem para o daemon. |
| `OLLAMA_HOST` | `http://localhost:11434` | API local Ollama; se indisponível, a triagem usa o Gemini configurado. |
| `ELO_CLOUD_TRIAGE_MODEL` / `ELO_CLOUD_EXEC_MODEL` | modelos centrais | Sobrescritas aceitas apenas para IDs listados em `gemini_models.py`. |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_ALLOWED_USER_ID` | cofre | Substituições de serviço; IDs numéricos separados por vírgula. |

O diretório de dados usa `ELO_DATA_DIR` quando definido ou o diretório comercial padrão do ULTRON. Checkpoints, deduplicação e uso diário ficam em SQLite ali. Inicie manualmente:

```powershell
.\.venv\Scripts\python.exe .\elo_daemon_24h.py
```

No Linux:

```bash
.venv/bin/python -u elo_daemon_24h.py
```

Use `/status`, `/aprovar <id>` e `/recusar <id>` no Telegram ou os botões da solicitação. O processo desktop e o daemon não podem fazer polling simultâneo com o mesmo token: pare o gateway Telegram do desktop antes de iniciar o daemon.

## Smoke test local sem provedores

O teste automatizado `tests/test_daemon_dispatch.py` usa SQLite temporário, respostas de modelo simuladas, um notifier falso e um handler registrado em memória. Ele cria um checkpoint, aprova uma única vez e confirma que apenas o handler registrado é chamado. Isso não usa Gemini, Ollama, Telegram, Evolution ou Meta.

Para uma conferência manual sem enviar nada externo, deixe as integrações externas desativadas e rode os testes focados abaixo. O primeiro teste real via Telegram só deve ser feito depois de configurar o bot e confirmar que o chat permitido é seu.

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_autonomous_approval_checkpoints tests.test_autonomous_quota tests.test_elo_heartbeat tests.test_daemon_dispatch tests.test_telegram_gateway tests.test_whatsapp_bridge tests.test_meta_bridge
```

## Telegram, Evolution/WhatsApp e Meta

Telegram usa o token e a allowlist do cofre. Para Evolution, configure todas estas variáveis ou nenhuma: `EVOLUTION_API_URL`, `EVOLUTION_API_KEY`, `EVOLUTION_INSTANCE`, `WHATSAPP_ALLOWED_NUM` e `EVOLUTION_WEBHOOK_SECRET` (mínimo 16 caracteres). O webhook fica em `/webhook/evolution`; use o cabeçalho `x-webhook-secret` e habilite apenas `MESSAGES_UPSERT`. O número é normalizado para dígitos e mensagens de grupos, listas de transmissão, remetentes diferentes e eventos enviados pelo próprio bot são ignorados.

O arquivo opcional `packaging/evolution.compose.yml` sobe Evolution API com PostgreSQL e Redis, seguindo o [Compose oficial do projeto](https://github.com/evolution-foundation/evolution-api/blob/main/docker-compose.yaml). Crie `.env.evolution` local com `SERVER_URL=http://localhost:8080`, `EVOLUTION_API_KEY=<chave longa aleatória>` e `POSTGRES_PASSWORD=<senha alfanumérica longa>`; mantenha o arquivo fora do Git (ele é ignorado) e não reutilize senhas. A senha é interpolada na URI PostgreSQL, então prefira caracteres alfanuméricos gerados por um gerenciador de senhas. Suba com `docker compose --env-file .env.evolution -f packaging/evolution.compose.yml up -d`. A imagem está fixada em uma versão, em vez de `latest`; consulte as notas do projeto antes de atualizar. A porta da API é publicada apenas em loopback. Para enviar callbacks ao daemon a partir do container, configure `http://host.docker.internal:18768/webhook/evolution` e o header `x-webhook-secret`; no Docker Desktop esse nome deve resolver no host.

Para Meta, configure `META_PAGE_ACCESS_TOKEN`, `META_PAGE_ID`, `META_WEBHOOK_VERIFY_TOKEN`, `META_APP_SECRET` e opcionalmente `META_IG_USER_ID`. A versão pode ser definida por `META_GRAPH_API_VERSION` (padrão `v27.0`). A conta Instagram precisa ser profissional e vinculada à Página; contas configuradas somente com Instagram Login não são cobertas por este adapter. Meta exige endpoint HTTPS publicamente acessível: mantenha o uvicorn em loopback e coloque um proxy/túnel HTTPS autenticado à frente. Configure GET e POST em `/webhook/meta` e habilite os campos necessários no painel da Meta. O POST valida `X-Hub-Signature-256` com o App Secret, conforme a [documentação oficial de webhooks da Meta](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/).

DMs, respostas a comentários e publicações Meta são operações distintas e ficam em checkpoints de aprovação. DMs só são enviadas dentro da janela de resposta registrada desde a última mensagem recebida; esse registro é volátil e o envio falha fechado depois que o daemon reinicia. O bot não lê conteúdo histórico da plataforma.

## Serviço Linux (systemd)

Copie e edite `packaging/ultron-daemon.service`, ajuste usuário/diretório e defina as credenciais por um `EnvironmentFile` protegido (`chmod 600`). A conta do serviço precisa ter permissão de escrita no diretório de dados do ULTRON. Não grave valores reais no template versionado.

```bash
sudo cp packaging/ultron-daemon.service /etc/systemd/system/ultron-daemon.service
sudo systemctl daemon-reload
sudo systemctl enable --now ultron-daemon
sudo systemctl status ultron-daemon
journalctl -u ultron-daemon -f
```

Para parar: `sudo systemctl disable --now ultron-daemon`. O unit reinicia o processo depois de uma falha e recebe SIGTERM para fechar o polling, o servidor HTTP e os clientes.

## Serviço Windows (NSSM)

Instale NSSM pelo canal de software aprovado na máquina. Em PowerShell elevado, ajuste os caminhos e configure `AppDirectory`, `AppStdout` e `AppStderr`. Prefira usar o cofre local e evite digitar tokens reais em comandos que ficam no histórico do PowerShell.

```powershell
$dir = 'C:\ultron-neural'
New-Item -ItemType Directory -Force -Path "$dir\logs"
nssm install UltronDaemon "$dir\.venv\Scripts\python.exe" "-u `"$dir\elo_daemon_24h.py`""
nssm set UltronDaemon AppDirectory $dir
nssm set UltronDaemon DisplayName 'ULTRON Neural Daemon 24h'
nssm set UltronDaemon Start SERVICE_AUTO_START
nssm set UltronDaemon AppRestartDelay 10000
nssm set UltronDaemon AppStdout "$dir\logs\daemon_out.log"
nssm set UltronDaemon AppStderr "$dir\logs\daemon_err.log"
nssm start UltronDaemon
```

Configure `TELEGRAM_BOT_TOKEN` e `TELEGRAM_ALLOWED_USER_ID` por `AppEnvironmentExtra` somente em sessão administrativa segura, ou use o cofre existente. Quando usar o cofre DPAPI, configure o serviço para entrar com a mesma conta Windows que salvou as credenciais (em `services.msc` → propriedades → Log On); `LocalSystem` não consegue ler o cofre do usuário. Pare com `nssm stop UltronDaemon`; remova com `nssm remove UltronDaemon confirm`.

## Limites atuais

- O daemon é opt-in e não está conectado ao scheduler desktop.
- O snapshot não usa MCP: o runtime atual não expõe uma API de notificações/eventos.
- O plano de heartbeat está restrito a propostas de notificação; novas ferramentas precisam ser adicionadas explicitamente à política, aos handlers e aos testes.
- Estimativas de tokens limitam chamadas concorrentes, mas o teto é aproximado quando o provedor não retorna metadados de uso.
- A aprovação é at-most-once: o checkpoint é reivindicado antes da ação; uma queda durante a execução exige revisão manual e não dispara repetição automática.
- O smoke test é simulado. Telegram, Gemini, Evolution e Meta ponta a ponta ainda precisam de credenciais e configuração real.
