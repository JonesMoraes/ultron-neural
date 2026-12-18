# HANDOFF - estado atual

- **Data/hora:** 2026-12-18 17:05
- **Agente:** Claude
- **Dono da tarefa agora:** ninguém
- **Branch / commit:** chore/organizar-pasta / base main 7ef2e78 (tag backup-pre-organizacao-2026-12-18)

## Objetivo da tarefa
Organizar a pasta do projeto sem alterar código nem contratos. Antes: concluir os blocos do plano de refatoração do backend (Codex, 2026-12-15).

## Estado atual
- Feito. Execução MCP e distribuição de eventos do HUD extraídas. As etapas estão descritas em docs/arquitetura/PLANO-REFATORACAO.md.
- Feito (organização, fases 0 a 3). Caches removidos, previews do frontend em frontend/previews/, docs/ em subpastas (arquitetura, guias, operacao, historico) com índice em docs/README.md, AMBIENTE-ANDROID.txt em docs/guias/. Links de README.md, AGENTS.md e este arquivo ajustados.
- Pendente. Acompanhar a CI da publicação, especialmente o teste de encerramento no Linux.
- Pendente (organização). Fases 4 e 5 do plano: separar tests/ em py e js e mover módulos Python para ultron_core/. Exigem ajuste de CI, ultron.spec, instaladores e shims de reexport.

## Arquivos alterados
- elo_tools.py e elo_mcp_tools.py preservam registro e encerramento do runtime. ws_server.py e ws_hud.py separam callbacks e distribuição.
- Testes de ferramentas, contratos WebSocket, projeção, buscas e daemon. Plano, registro de alterações e contexto atualizados.

## Comandos rodados e resultado
- Python unittest discover em ambiente temporário com busca externa desativada e conexões Python limitadas a loopback. Dos 829 testes, 825 passaram e quatro foram ignorados. Node serial com 290 aprovados.
- Ruff E9, F811 e F821 aprovado. Sem mudança de frontend ou Android.

## Decisões e hipóteses
A origem do evento é capturada antes do agendamento. A lista de destinatários é filtrada no momento da entrega. Estado e mudo continuam compartilhados. O teste do daemon simula o sinal no loop ativo, inclusive quando a implementação Unix sobrescreve o método de registro.

## O que foi tentado e NÃO funcionou
O ambiente restringe a escrita em .git. A publicação usa a integração GitHub e a verificação da árvore por hash.

## Riscos e pontos de atenção
O histórico local está atrasado e pode mostrar alterações já publicadas. Preservar o manifesto do navegador, Ultron/ e os arquivos temporários. Não incluir dados de execução nos commits.

## PRÓXIMA AÇÃO
Conferir o resultado da CI do commit de encerramento e verificar o histórico local antes de uma nova publicação.

## Perguntas em aberto
Nenhuma.
