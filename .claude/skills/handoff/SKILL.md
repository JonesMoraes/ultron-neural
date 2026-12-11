---
name: handoff
description: Encerra ou pausa uma sessão passando o contexto ao próximo agente (Claude Code ou Codex). Use ao terminar uma etapa, perto do limite de contexto/cota, ou quando o usuário pedir pausa ou troca de agente. Atualiza docs/HANDOFF.md, docs/CHANGELOG_AGENTES.md e docs/DECISOES.md.
---

# Skill: handoff

Responda e escreva em português do Brasil. Não inclua segredos, tokens ou senhas em nenhum arquivo.

## Passos
1. Rode `git status`, `git branch --show-current` e `git rev-parse --short HEAD`.
2. Reescreva `docs/HANDOFF.md` mantendo EXATAMENTE as seções do modelo atual: data/hora, agente (Claude ou Codex), dono da tarefa, branch e hash; objetivo; estado (feito / em andamento / pendente); arquivos alterados (caminho + motivo); comandos rodados e resultado (testes, build, lint — diga se passaram ou falharam); decisões e hipóteses com o raciocínio; o que foi tentado e NÃO funcionou; riscos; PRÓXIMA AÇÃO (uma linha clara); perguntas em aberto.
3. Acrescente NO FIM de `docs/CHANGELOG_AGENTES.md` uma entrada `## AAAA-MM-DD HH:MM – [Claude|Codex] – título` com resumo, arquivos tocados, motivo, como validar e commit relacionado. Nunca edite nem apague entradas antigas.
4. Se houve decisão nova, acrescente no FIM de `docs/DECISOES.md` (`D-NNN`). Para mudar uma decisão, crie outra que a substitua; nunca reescreva a antiga.
5. Libere o dono da tarefa no HANDOFF (ou registre quem fica com ela).
6. Rode `powershell -File scripts/handoff-check.ps1` e corrija o que for apontado.
7. Responda ao usuário com 5 linhas: o que foi feito, o que falta, próxima ação, riscos, e o prompt para o outro agente retomar.

Não faça commit sem aprovação do usuário.
