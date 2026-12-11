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
