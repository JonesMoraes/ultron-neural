---
name: retomar
description: Retoma o trabalho no projeto lendo o contexto compartilhado e devolvendo um resumo de "onde paramos" e a próxima ação. Use no início de qualquer sessão, ao trocar entre Claude Code e Codex, ou quando o usuário perguntar onde paramos.
---

# Skill: retomar

Responda em português do Brasil. Esta skill só LÊ; encerre após o resumo, sem alterar arquivos.

## Passos
1. Leia `AGENTS.md`, `docs/HANDOFF.md`, as últimas entradas de `docs/CHANGELOG_AGENTES.md` e `docs/DECISOES.md`.
2. Rode `git status` e `git log -n 10 --oneline`.
3. Compare o hash/branch registrados no HANDOFF com o atual. Se houver commits ou mudanças que o HANDOFF não menciona, avise.
4. Devolva em 5 linhas: objetivo, estado, decisões e tentativas que falharam, riscos, e a PRÓXIMA AÇÃO.
5. Se o HANDOFF indicar outro agente como dono da tarefa, pergunte ao usuário antes de assumir.
6. Para executar uma tarefa autorizada após a retomada, o agente deve marcar-se como dono no HANDOFF antes de editar. A leitura isolada desta skill não transfere a tarefa nem altera o contexto.
