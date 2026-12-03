# Núcleo do agente 24h

O núcleo de manutenção é iniciado junto com o servidor local do ULTRON. Ele grava um heartbeat a cada 30 segundos, expira aprovações vencidas e marca como falhas as execuções que foram interrompidas por uma reinicialização, sem repeti-las. Para manter o heartbeat ativo sem a interface desktop, execute o daemon com o mesmo usuário e diretório de dados:

```powershell
.\.venv\Scripts\python.exe -m elo_agent_daemon
```

O daemon usa um lock do sistema operacional para impedir duas instâncias independentes. Um serviço Windows (NSSM) ou Linux (systemd) pode iniciar esse comando após o login/boot. O serviço deve rodar com a conta do usuário do ULTRON para manter acesso ao cofre DPAPI/keyring e aos dados locais.

## Aprovações e controles do Telegram

Os comandos abaixo só respondem a IDs já incluídos na allowlist criptografada do gateway:

- `/status` — estado ativo/pausado, dry-run e contagem de checkpoints.
- `/pause [motivo]` e `/resume` — kill switch persistente; pausa impede novas execuções aprovadas.
- `/pending` — mostra destinatário e conteúdo integral de cada rascunho pendente.
- `/approve ID`, `/reject ID` e `/cancel ID` — registra uma decisão humana sobre o checkpoint.

O banco fica em `agent/agent.sqlite3`, dentro do diretório de dados do ULTRON. Ele usa SQLite WAL, deduplica pelo par canal/ID do evento e guarda uma trilha de auditoria encadeada por SHA-256. O conteúdo dos rascunhos não é copiado para a trilha; ela registra hashes do conteúdo e dos resultados.

Defina `ELO_DRY_RUN=1` para marcar aprovações como dry-run sem enviar mensagens. No modo autônomo, `run_command`, `run_powershell`, `run_python_code` e ferramentas fora da allowlist de leitura são bloqueadas.

## Limite desta etapa

Esta entrega prepara o runtime, os controles humanos e a persistência. O repositório ainda não recebe eventos de Meta/Evolution nem envia respostas para esses canais; `/approve` registra a decisão, mas não envia mensagens externas. Esses conectores precisam ser implementados e configurados com app secret, token de verificação, credenciais de envio, allowlist de remetentes e URL pública protegida antes de ativar as fases WhatsApp/Meta.
