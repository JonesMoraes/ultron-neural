# HANDOFF - estado atual

- **Data/hora:** 2026-12-18 18:05
- **Agente:** Claude
- **Dono da tarefa agora:** ninguém
- **Branch / commit:** main / base 2c19198 (organização já mesclada; tag de backup backup-pre-organizacao-2026-12-18 aponta para 7ef2e78)

## Objetivo da tarefa
Organizar a pasta do projeto sem alterar código nem contratos. Antes: concluir os blocos do plano de refatoração do backend (Codex, 2026-12-15).

## Estado atual
- Feito. Execução MCP e distribuição de eventos do HUD extraídas. As etapas estão descritas em docs/arquitetura/PLANO-REFATORACAO.md.
- Feito (organização, fases 0 a 3). Caches removidos, previews do frontend em frontend/previews/, docs/ em subpastas (arquitetura, guias, operacao, historico) com índice em docs/README.md, AMBIENTE-ANDROID.txt em docs/guias/. Links de README.md, AGENTS.md e este arquivo ajustados.
- Pendente. Acompanhar a CI da publicação, especialmente o teste de encerramento no Linux.
- Feito (organização, fechamento). GIT-SYNC.cmd, ATIVAR-HIPERVISOR.cmd e TESTAR-ANDROID.cmd foram para scripts/ (caminhos %~dp0 ajustados). docs/ESTRUTURA.md mapeia pastas e os 76 módulos Python por domínio.
- Decisão (organização). Os módulos Python permanecem na raiz. Mover para ultron_core/ com shims manteria os 76 arquivos na raiz, e mover sem shims exige ajustar 13 módulos que usam __file__, launchers, ultron.spec, CI e 115 arquivos de teste. Tests/ também fica como está.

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
