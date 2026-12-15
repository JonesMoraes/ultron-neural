# HANDOFF - estado atual

- **Data/hora:** 2026-12-15 13:27
- **Agente:** Codex
- **Dono da tarefa agora:** ninguém
- **Branch / commit:** main / base remota 8a32f39, HEAD local b89d62d

## Objetivo da tarefa
Separar o ciclo de vida das conexões WebSocket e os pedidos de troca de persona em Live.

## Estado atual
- Feito. O estado de HUD e Live está em ClientSessions. Cada sessão mantém seu próprio PendingPersonaSwitch.
- Pendente. Conferir a CI e revisar a entrega de eventos aos clientes por persona.

## Arquivos alterados
- ws_sessions.py controla conexões, encerramento e troca pendente. ws_server.py conserva as interfaces públicas, o lock e a comunicação.
- tests/test_ws_contracts.py cobre clientes simultâneos, reconexão, cancelamento e consumo único das trocas.
- docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md registram o lote.

## Comandos rodados e resultado
- Oito testes de contrato aprovados. unittest discover com ELO_DATA_DIR temporário. 46 testes Python focados aprovados. A revisão automática interrompeu a suíte Python completa por risco de envio de dados a um buscador externo. Node serial com 290 aprovados.
- Ruff E9, F811 e F821 passou nos três arquivos Python. Sem alteração de frontend ou Android.

## Decisões e hipóteses
O servidor continua validando os pedidos de troca. A sessão entrega o destino no fim do turno, em interrupção ou ao receber uma mensagem após o limite de oito segundos. A troca de uma sessão não consome o pedido de outra.

## O que foi tentado e NÃO funcionou
O ambiente restringe a escrita em .git. A publicação usa a integração GitHub e a verificação da árvore por hash.

## Riscos e pontos de atenção
O histórico local está atrasado e pode mostrar alterações já publicadas. Preservar o manifesto do navegador, Ultron/ e os arquivos temporários. Não incluir dados de execução nos commits.

## PRÓXIMA AÇÃO
Conferir a CI e separar a entrega de eventos do HUD mantendo o isolamento entre personas.

## Perguntas em aberto
Nenhuma.
