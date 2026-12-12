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
