# ULTRON — Ponte Android–Windows Autorizada — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Encaminhar do Android ao ULTRON Windows apenas ações remotas previamente autorizadas, com confirmação local, expiração, idempotência e auditoria.

**Architecture:** O Windows inicia uma conexão autenticada de saída para receber pedidos assinados/escopados da conta. `ws_server.py` entrega a solicitação a um dispatcher local allowlist; cada ação com efeito lateral exige confirmação no PC. O Android continua operando sem o PC.

**Tech Stack:** Python (`ws_server.py`, `elo_tools.py`, `tool_policy.py`), Worker/D1 do plano Cloud, WebSocket/HTTPS autenticado, Kotlin Sync/RemoteAction client.

**Spec:** `docs/superpowers/specs/2026-12-04-ultron-android-independent-design-v4.md`; roadmap em `docs/superpowers/plans/2026-12-04-ultron-android-independent-roadmap.md`.

## Global Constraints

- Sem shell, comando arbitrário, apagar arquivo, enviar arquivos, mudar configuração do sistema ou instalar software.
- Lista positiva inicial: ler apps em execução; abrir URL com confirmação no PC; mostrar notificação com confirmação no PC e opção de desativar; criar nota de texto numa pasta escolhida com confirmação; consultar estado/último sync.
- Pedido inclui ID idempotente, conta/aparelho emissor, escopo, conteúdo exato e expiração de 10 minutos.
- Pedido expirado, repetido, origem revogada, payload não válido ou ação fora da allowlist é recusado; fila vencida nunca roda ao reconectar.
- A integração é parte do ciclo de vida de `ws_server.py`; não criar processo residente órfão.

## Review Focus

- Android offline ou PC desligado: recurso remoto indica indisponibilidade e demais funções não são bloqueadas. Teste de desconexão.
- Solicitação duplicada/replay: executar no máximo uma vez e retornar resultado existente. Teste idempotente.
- Solicitação expirada/revogada/fora da allowlist: recusar e auditar, sem chamar ferramenta. Teste dispatcher.
- URL/pasta/conteúdo malformado: rejeitar antes de mostrar aprovação. Teste de validação.
- App fechado durante confirmação: cancelar solicitação; não executar no retorno sem nova aprovação. Teste de ciclo de vida.

---

### Task 1: Criar contrato de ações remotas e validador local

**Files:**
- Create: `remote_actions.py`, `tests/test_remote_actions.py`
- Modify: `tool_policy.py` para categoria/autorizações locais, mantendo privilégios atuais

**Interfaces:** `RemoteActionRequest(id: str, account_id: str, device_id: str, action: str, payload: dict, created_at: int, expires_at: int)`; `validate_remote_action(request, now, revoked_devices) -> ValidationResult`.

- [ ] Testar IDs inválidos/duplicados, validade de exatamente 10 minutos, clock skew, aparelho revogado e nome de ação fora da allowlist.
- [ ] Implementar schema versionado estrito por ação; rejeitar campos adicionais para evitar interpretação ambígua.
- [ ] Registrar chave idempotente e resultado para não executar novamente o mesmo pedido.

### Task 2: Implementar dispatcher Windows e confirmação do usuário

**Files:**
- Create: `remote_action_dispatcher.py`, adaptador/UI de aprovação no frontend desktop
- Modify: `ws_server.py`, `elo_tools.py`, `frontend/src/main.ts`, `frontend/src/style.css`
- Test: `tests/test_remote_action_dispatcher.py`, `tests/frontend-remote-action-approval.test.mjs`

**Interfaces:** `dispatch_remote_action(request) -> PendingApproval | ReadOnlyResult | Rejected`; `approve_remote_action(request_id, approved_by_local_user) -> ActionResult`.

- [ ] Implementar somente leitura de apps em execução e estado do agente sem confirmação.
- [ ] Implementar abrir URL, notificação opt-in e criação de nota na pasta configurada; apresentar ação e dados exatos para confirmação local antes da execução.
- [ ] Testar cancelamento, recusa, app fechado, pasta fora da seleção e payload malicioso; nenhuma execução sem confirmação.
- [ ] Gravar trilha de auditoria mínima (ID, ação, conta/aparelho, decisão, horário e resultado), sem tokens ou segredo.

### Task 3: Conectar ciclo de vida Windows ao canal autorizado

**Files:**
- Create: `remote_connection.py`, testes de canal
- Modify: `web_gemini_server.py`, `ws_server.py`, configuração Windows local
- Test: `tests/test_remote_connection_lifecycle.py`

- [ ] Adicionar conexão autenticada iniciada pelo PC, vinculada a credencial revogável do dispositivo e à identidade do plano Cloud.
- [ ] Iniciar/parar o componente com o servidor existente; provar limpeza em fechamento normal, erro e encerramento forçado compatível.
- [ ] Adicionar heartbeat/estado sem segredo; recuperar após reconexão consultando validade, sem drenar pedidos expirados.
- [ ] Testar que desligar Cloud ou perder rede não afeta servidor/API local nem causa processo adicional.

### Task 4: Integrar o Android e validar limites funcionais

**Files:**
- Modify: `android/app/src/main/kotlin/br/com/jonesmoraes/ultron/platform/RemoteWindowsCapability.kt`, UI de capacidades/estado
- Test: `RemoteWindowsCapabilityTest.kt`, teste integrado Android–Worker–Windows

- [ ] Listar o PC vinculado e última sincronização; mostrar offline/online sem prometer execução enquanto PC está desligado.
- [ ] Enviar somente solicitações permitidas e exibir estado: aguardando confirmação, aprovado, recusado, expirado ou concluído.
- [ ] Implementar cancelamento pelo Android quando ainda pendente; não cancelar uma ação já concluída silenciosamente.
- [ ] Validar cada ação positiva ponta a ponta; tentar explicitamente ações proibidas e confirmar recusa auditada.

---

## Review Focus tests

- PCs não vinculados ou tokens revogados não recebem pedidos.
- O mesmo ID executa no máximo uma vez, inclusive após reabertura/reconexão.
- A confirmação no PC mostra exatamente os parâmetros executados e pode ser cancelada.
- A fila Android pode existir sem conexão, mas pedidos com mais de 10 minutos são descartados/expirados e jamais executados ao voltar.
- Ferramentas Windows existentes e o desligamento automático do `ws_server.py` continuam com comportamento atual quando ponte está desligada.
