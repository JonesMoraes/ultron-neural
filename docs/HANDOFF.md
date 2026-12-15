# HANDOFF - estado atual

- **Data/hora:** 2026-12-15 13:15
- **Agente:** Codex
- **Dono da tarefa agora:** ninguém
- **Branch / commit:** main / base remota c180632, HEAD local b89d62d

## Objetivo da tarefa
Unificar o roteamento HTTP compartilhado e registrar os contratos de Live e HUD.

## Estado atual
- Feito. Os dois modos do servidor usam as mesmas 69 regras de GET e POST. ws_server.py passou de 5.779 para 5.377 linhas.
- Pendente. Acompanhar a CI e ampliar os testes de sessão Live antes de extrair o gerenciamento das conexões.

## Arquivos alterados
- ws_http_routes.py trata os caminhos comuns. ws_server.py mantém segurança local, callbacks, rotas exclusivas e respostas padrão.
- tests/test_ws_contracts.py cobre métodos, consultas, limites de mensagens e entrega por persona.
- docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md registram o lote.

## Comandos rodados e resultado
- Quatro testes de contrato antes e depois. Comparação local de 64 casos GET e 114 POST com os handlers originais sem divergências.
- unittest discover com ELO_DATA_DIR temporário. Python com 821 testes, quatro ignorados e zero falhas. Node serial com 290 aprovados.
- Ruff E9, F811 e F821 passou nos três arquivos Python. Sem alteração de frontend ou Android.

## Decisões e hipóteses
Os handlers recebem o caminho original com a consulta. O roteador compara apenas o caminho e resolve as funções no módulo do servidor durante a chamada para preservar os pontos de substituição nos testes.

## O que foi tentado e NÃO funcionou
O ambiente restringe a escrita em .git. A publicação usa a integração GitHub e a verificação da árvore por hash.

## Riscos e pontos de atenção
O histórico local está atrasado e pode mostrar alterações já publicadas. Preservar o manifesto do navegador, Ultron/ e os arquivos temporários. Não incluir dados de execução nos commits.

## PRÓXIMA AÇÃO
Verificar a CI e cobrir conexão, desconexão e troca de persona antes de extrair o ciclo de vida das sessões.

## Perguntas em aberto
Nenhuma.
