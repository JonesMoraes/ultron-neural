# Diário dos agentes (append-only)

Regras: nunca apagar nem editar entradas antigas; acrescentar no FIM do arquivo, uma entrada por sessão/alteração.

Formato:
`## AAAA-MM-DD HH:MM – [Claude|Codex] – título` + resumo, arquivos tocados, motivo, como validar, commit relacionado.

---

## 2026-12-11 15:46 – [Claude] – Infraestrutura de colaboração Claude Code ↔ Codex

- **Resumo:** criada a estrutura compartilhada de contexto (`docs/HANDOFF.md`, `CHANGELOG_AGENTES.md`, `DECISOES.md`, `CAPACIDADES.md`), skills `handoff` e `retomar`, scripts de verificação e sincronização, hook Stop.
- **Arquivos tocados:** `AGENTS.md` (mesclado), `CLAUDE.md` (adaptador fino), `HANDOFF.md` da raiz (agora ponteiro), `docs/HANDOFF_ARQUIVO.md` (histórico antigo), `docs/*.md` novos, `.claude/`, `.agents/`, `scripts/`, `.gitignore`.
- **Motivo:** permitir que Claude e Codex alternem no mesmo repositório sem perder raciocínio.
- **Como validar:** `powershell -File scripts/handoff-check.ps1` e `powershell -File scripts/sync-agents.ps1 -Check`.
- **Commit relacionado:** nenhum ainda (aguardando aprovação do usuário). Backups em `.agent-backup/`.


## 2026-12-11 16:05 – [Claude] – Validação e commit da infraestrutura de colaboração

- **Resumo:** rodados `handoff-check.ps1`, `handoff-check.py` e `sync-agents.ps1 -Check` (todos OK, exit 0); varredura de segredos nos arquivos de contexto sem achados; commit feito só com os arquivos da infraestrutura.
- **Arquivos tocados:** nenhum código-fonte; apenas `docs/CHANGELOG_AGENTES.md` e `docs/HANDOFF.md`.
- **Motivo:** usuário autorizou ("faça tudo que você acha de melhor"). Ficaram FORA do commit `docs/ANDROID-APK.md` e `tools/browser-agent/native-host/com.openai.codexextension.json`, que já estavam modificados antes por outra causa.
- **Como validar:** `git log -n 1` (commit "Adiciona infraestrutura de handoff Claude/Codex") e os scripts acima.
- **Commit relacionado:** ver `git log -n 1`. Hook `pre-commit` e plugins NÃO instalados (dependem de decisão do usuário).


## 2026-12-11 16:57 – [Codex] – Conclusão e verificação da colaboração Claude/Codex

- **Resumo:** infraestrutura existente revisada após aprovação da Etapa 1; inventário ampliado com pacotes/versões/skills e distinção entre cache e ativos; uso diário documentado; retomada isolada mantida somente de leitura; skills sincronizadas. Validadores agora rejeitam campos vazios/datas inválidas e conferem a data declarada; hook informa erros/avisos em JSON. Simulação H-SIM-001 concluída em cópia local isolada (papéis simulados, sem CLI Claude).
- **Arquivos tocados:** `docs/HANDOFF.md`, `docs/CAPACIDADES.md`, `docs/CHANGELOG_AGENTES.md`, `docs/DECISOES.md`; skills handoff/retomar em `.claude/` e `.agents/`; `scripts/handoff-check.ps1`, `scripts/handoff-check.py`; novo `tests/test_handoff_validation.py`.
- **Motivo:** concluir o pedido preservando regras e histórico e corrigir lacunas comprovadas nos validadores. D-004/D-005 acrescentadas. Backups em `.agent-backup/codex-20261211-164911/`.
- **Como validar:** `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/handoff-check.ps1`, `.\.venv\Scripts\python.exe scripts/handoff-check.py` e `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sync-agents.ps1 -Check`. Sete testes de regressão passaram; suíte Python completa: 748 testes, OK, um ignorado; Node: 231 passaram, zero falhas. `ELO_DATA_DIR` temporário usado no Python. Build não se aplica às áreas alteradas; lint não configurado.
- **Limites/pendências:** hook automático no Claude Code não testado (CLI fora do PATH); pre-commit opcional não instalado; nenhum plugin/MCP novo instalado/configurado. Os dois arquivos preexistentes fora do escopo foram preservados. Nos fixtures de teste foi necessário remover a herança de PSMODULEPATH para o Windows PowerShell usar seus módulos padrão.
- **Commit relacionado:** base `338c6d8`; sem commit nesta sessão.


## 2026-12-11 17:02 – [Codex] – Conferência final: marcador TODO e suites completas

- **Resumo:** a validação do HANDOFF final revelou que a palavra portuguesa “todo” era confundida com o marcador TODO pelo PowerShell. A comparação agora diferencia maiúsculas/minúsculas, como a versão Python. O caso foi reproduzido antes da correção; também foi reforçada a asserção de que valores de segredos não aparecem nas mensagens de diagnóstico.
- **Arquivos tocados:** `scripts/handoff-check.ps1`, `tests/test_handoff_validation.py` e `docs/HANDOFF.md`; esta entrada foi acrescentada ao diário.
- **Motivo:** eliminar falso positivo em texto português e concluir a validação após o último ajuste.
- **Como validar:** oito cenários de regressão passaram. Suítes completas repetidas, em ordem: Python com ELO_DATA_DIR temporário — 749 testes, OK, um ignorado; Node — 231 passaram, zero falhas. Logs locais em `.agent-backup/collab-python-final.log` e `collab-node-final.log`. Validadores e sincronização conferidos novamente após o HANDOFF final.
- **Commit relacionado:** base `338c6d8`; sem commit nesta sessão. Pendentes apenas disparo automático no Claude Code real e decisões opcionais registradas no HANDOFF.


## 2026-12-14 18:40 – [Claude] – Lote 1 dos reparos da auditoria (S4-P01, S4-R08)

- **Resumo:** browser-agent deixa de ler/retornar valores de campos protegidos; fallback de abertura de URL não passa mais por `cmd.exe` e neutraliza aspas/controles.
- **Arquivos tocados:** `tools/browser-agent/src/bridge.mjs`, `elo_tools.py`, dois testes novos, `docs/HANDOFF.md` e este diário.
- **Motivo:** usuário pediu para iniciar os reparos por etapas.
- **Como validar:** Python 754 testes OK (um ignorado); Node 233 passaram.
- **Commit relacionado:** base `259e4b1`; sem commit.

## 2026-12-14 19:15 – [Codex] – Autocomplete protegido e regressões de snapshot/digitação

- **Resumo:** corrigida a separação de tokens autocomplete por whitespace, preservando a proteção anterior do Claude. As expressões geradas de snap/type são executadas em JSDOM, com getter que denuncia leitura sensível e validação do preenchimento real pelo setter.
- **Arquivos tocados:** tools/browser-agent/src/bridge.mjs, tests/test_snapshot_protected_fields.test.mjs, docs/HANDOFF.md e esta entrada append-only.
- **Motivo:** usuário autorizou corrigir a pendência da revisão e executar testes, sem commit.
- **Como validar:** 55 regressões específicas passaram após reproduzir a falha no código antigo; Python completo com ELO_DATA_DIR temporário: 754 testes, OK, um ignorado; Node completo com concorrência 1: 286 passaram, zero falhas. git diff --check sem erros. Builds não aplicáveis; validadores de contexto executados ao encerrar.
- **Limites:** sem navegador real; sem reiniciar browser-agent; alterações anteriores preservadas. Backup do HANDOFF anterior em .agent-backup/codex-autocomplete-handoff-20261214-1915.md.
- **Commit relacionado:** main / 259e4b1; nenhum commit realizado ou autorizado nesta sessão.

## 2026-12-14 20:25 – [Codex] – Anexos MCP inertes e HTML seguro nos HUDs

- **Resumo:** removidos cadastro/habilitação MCP por anexos e avisos de ativação. Lousa escapa texto antes do Markdown; subagentes escapam textos/atributos nas fases iniciais/atualizadas e limitam percentual. D-006 acrescentada.
- **Arquivos tocados:** chatbot_gemini_text.py, frontend/src/main.ts, tests/test_capabilities_and_attachments.py, tests/frontend-blackboard-subagent-security.test.mjs, docs/HANDOFF.md, docs/CHANGELOG_AGENTES.md e docs/DECISOES.md. frontend/dist atualizado somente via build.
- **Motivo:** usuário autorizou corrigir S4-R07/S4-F01 e rodar testes, sem commit.
- **Como validar:** oito testes específicos Python e quatro Node aprovados; build frontend OK; suíte Python com ELO_DATA_DIR temporário: 755 testes, OK, um ignorado; suíte Node concorrência 1: 290 passaram. Diff e validadores de contexto conferidos ao encerrar.
- **Limites:** sem navegador real ou reinício do backend; nenhuma alteração nas permissões ou servidores existentes. Lotes anteriores preservados. Próxima prioridade proposta: S4-R02.
- **Commit relacionado:** main / 259e4b1; nenhum commit nesta sessão.

## 2026-12-14 20:34 – [Codex] – Publicação autorizada dos lotes de segurança

- **Resumo:** usuário autorizou commit e push dos lotes concluídos de browser-agent/navegação, autocomplete, anexos MCP e HTML dos HUDs.
- **Arquivos tocados:** contexto de publicação no HANDOFF e esta entrada; fontes/testes permanecem na versão já validada.
- **Como validar:** build frontend OK; Python 755 testes, um ignorado; Node 290 aprovados. Fetch confirmou HEAD e origin/main alinhados antes do commit; diff e validadores de contexto conferidos. Resultado de commit/push conferido no Git ao finalizar, sem antecipar sucesso remoto.
- **Commit relacionado:** base 259e4b1; consultar o commit desta entrega em git log. Não incluir backups ou arquivos gerados ignorados.
- **Pendência preservada:** próxima prioridade proposta S4-R02, que depende de nova autorização para implementação.

## 2026-12-15 02:53 — [Claude] — Merge de melhorias/pontos-de-atencao concluído e publicado

- **Resumo:** concluído o merge pendente de `melhorias/pontos-de-atencao` (daemon 24h, WhatsApp bridge, Meta bridge, heartbeat, sports tool). Corrigidos três erros de teste: restaurada a cadeia de modelos de texto `gemini-3.8-flash` → `gemini-3.6-flash` (edições soltas haviam reintroduzido `gemini-3.7-flash`, hoje descontinuado e roteado pelo Google para 3.8), padrão de `chatbot_gemini_text.py` de volta a `gemini-3.8-flash` e `tests/test_live_attachment_routing.py` sem assumir três modelos.
- **Arquivos tocados:** gemini_models.py, chatbot_gemini_text.py, tests/test_live_attachment_routing.py, docs/HANDOFF.md e esta entrada.
- **Motivo:** usuário pediu atualizar o código-fonte e resolver falhas; depois autorizou concluir o merge e fazer o push. Conferido na documentação oficial do Google (deprecations/changelog) em 2026-12-15.
- **Como validar:** Python completo com ELO_DATA_DIR temporário: 788 testes, OK, um ignorado; Node com concorrência 1: 290 aprovados; `git diff --check` limpo. Build do frontend não aplicável (sem alterações em frontend/).
- **Limites:** não houve atualização de dependências. Ficaram fora do commit: manifesto do navegador (específico da máquina), pasta Ultron/ e os arquivos merge_out.txt, unittest_merge.txt e diff_check.txt. Esta documentação ainda não foi commitada.
- **Commit relacionado:** b89d62d (merge) em main, enviado a origin/main. O push aciona a CI/publicação Windows.
## 2026-12-15 03:18 - [Codex] - Etapa 0 da refatoração

- **Resumo:** criada refactor/ultron-etapa-0. Backend isolado com medianas de 1,529 s até prontidão e 80,40 MiB RSS. CI Linux ainda em execução na consulta.
- **Arquivos tocados:** docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md. Build gerado em frontend/dist.
- **Motivo:** estabelecer uma referência reproduzível antes de modularizar.
- **Como validar:** build frontend, unittest discover com temporários isolados (788, 4 ignorados, zero falhas), Node serial (290 aprovados). Timeout MCP passou também em cinco repetições. Método de medição no HANDOFF.
- **Commit relacionado:** b89d62d, sem novo commit. S4-R02 já consta em 237e010 em outra branch.

## 2026-12-15 03:32 - [Codex] - Etapa 1, autorização de arquivos locais

- **Resumo:** aplicada S4-R02 de 237e010 e estendida a caminhos diretos, pastas, arquivos recentes e URLs file:. A deduplicação considera mudanças na política de arquivos.
- **Arquivos tocados:** elo_tools.py, tests/test_app_launcher_and_fs.py, docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md.
- **Motivo:** validar o destino resolvido antes da abertura e evitar reutilizar respostas de uma política anterior.
- **Como validar:** 18 testes específicos e 8 de handoff aprovados. Suíte Python com diretórios temporários externos, 795 testes, quatro ignorados e zero falhas. Node com concorrência 1, 290 aprovados. Sem mudanças de frontend.
- **Limites:** não altera o cofre nem o isolamento de processos MCP. A primeira suíte detectou título duplicado no HANDOFF da etapa 0, corrigido antes da repetição.
- **Commit relacionado:** entrega sobre b89d62d em main, com commit e push autorizados.

## 2026-12-15 12:22 - Codex - Diário e memória

- **Resumo:** sete ferramentas extraídas de elo_tools.py para elo_diary_tools.py. As funções públicas e os aliases de navegação foram preservados.
- **Arquivos tocados:** elo_tools.py, elo_diary_tools.py, tests/test_tool_modules.py, docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md.
- **Motivo:** separar o comportamento do diário e da memória do registro central e dos callbacks do HUD.
- **Como validar:** unittest discover com dados temporários e Node com concorrência 1. Python com 817 testes, quatro ignorados e zero falhas. Node serial com 290 aprovados.
- **Commit relacionado:** base remota 256f1af.

## 2026-12-15 13:15 - Codex - Roteamento HTTP e contratos do servidor

- **Resumo:** ws_http_routes.py centraliza as regras GET e POST duplicadas em ws_server.py. As rotas exclusivas de cada modo continuam nos respectivos handlers.
- **Arquivos tocados:** ws_server.py, ws_http_routes.py, tests/test_ws_contracts.py, docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md.
- **Motivo:** reduzir duplicação mantendo as interfaces de HTTP, Live e HUD.
- **Como validar:** unittest discover com dados temporários e Node com concorrência 1. Python com 821 testes, quatro ignorados e zero falhas. Node serial com 290 aprovados.
- **Commit relacionado:** base remota c180632.

## 2026-12-15 13:27 - Codex - Sessões WebSocket e troca de persona

- **Resumo:** estado das conexões e das trocas pendentes extraído de ws_server.py para ws_sessions.py.
- **Arquivos tocados:** ws_server.py, ws_sessions.py, tests/test_ws_contracts.py, docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md.
- **Motivo:** isolar o ciclo de vida dos clientes e testar os limites de tempo sem acessar provedores.
- **Como validar:** unittest discover com dados temporários e Node com concorrência 1. 46 testes Python focados aprovados. A revisão automática interrompeu a suíte Python completa por risco de envio de dados a um buscador externo. Node serial com 290 aprovados.
- **Commit relacionado:** base remota 8a32f39.

## 2026-12-15 19:41 - Codex - Encerramento da refatoração do backend

- **Resumo:** separação de MCP e HUD, testes de isolamento e correção da simulação de encerramento no loop ativo.
- **Arquivos tocados:** elo_tools.py, elo_mcp_tools.py, ws_server.py, ws_hud.py, testes de contrato, buscas e daemon, plano e contexto.
- **Motivo:** concluir as extrações sem alterar contratos públicos, evitar pesquisas reais nos testes e limitar a espera pelo encerramento do daemon.
- **Como validar:** Python unittest discover em ambiente temporário com busca externa desativada e conexões Python limitadas a loopback. Dos 829 testes, 825 passaram e quatro foram ignorados. Node serial com 290 aprovados.
- **Commit relacionado:** base remota 1992eea.

## 2026-12-18 19:32 - Claude - Organização de docs/ e testes Node

- **Resumo:** RECONHECIMENTO-FACIAL.md e RECUPERACAO.md foram para docs/guias/ e docs/operacao/. Os testes Node de tests/ foram para tests/js/.
- **Arquivos tocados:** GERAR-ULTRON.ps1, README.md, elo_face_db.py, .github/workflows/ci.yml, AGENTS.md, docs/README.md, docs/DEVELOPMENT.md, docs/ESTRUTURA.md, docs/arquitetura/FASE-2.md, docs/guias/BIBLIOTECA-FOTOS-LOCAL.md, os 60 arquivos .mjs, docs/HANDOFF.md, docs/DECISOES.md e esta entrada.
- **Motivo:** concluir a organização sem alterar contratos, mantendo os testes Python e os módulos da raiz como estavam.
- **Como validar:** `node --test --test-concurrency=1 tests/js/*.test.mjs` (326 aprovados, 0 falhas, igual à linha de base anterior). Testes test_face_db, test_packaging_privacy e test_handoff_validation aprovados.
- **Commit relacionado:** 4fe9cba e 1c33aa7.
