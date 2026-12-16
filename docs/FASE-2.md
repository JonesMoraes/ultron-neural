# Fase 2 do ULTRON Neural

## Mapa de responsabilidades

| Entrada | Caminho principal | Risco e teste de regressão |
|---|---|---|
| Desktop | elo_desktop_app.py inicia ws_server.py e serve frontend/dist | Validar também ultron.spec, não só o servidor de desenvolvimento |
| Chat | main.ts, rota /api/chat, sessão por persona e histórico | Resposta atrasada após troca de persona. Ver frontend-memory e frontend-events |
| Voz | WebSocket Live, monitor do microfone e fila PCM | Interrupção, cancelamento e áudio parcial. Ver frontend-live-buffer |
| Ferramentas | elo_tools.py, autorização em tool_policy.py e adaptadores específicos | Preservar funções públicas, aliases e recusa por padrão. Ver test_tool_modules |
| Eventos | ws_hud.py, event-connection.ts, filtro de duplicações e cartões | Um evento por ação ao reconectar. Ver frontend-events e testes de HUD |

## Seleção dos pilotos

Na referência c3d0255, main.ts e elo_tools.py mudaram em 8 dos últimos 22 commits cada.
O módulo de integrações tem 58 linhas e cinco operações com imports sob demanda.
O primeiro passo é manter o caminho público e separar as implementações por serviço.
A pasta dos cartões pode mudar de uma vez porque os renderizadores usam um contrato
compartilhado e o consumidor de produção é main.ts. O filtro de eventos fica separado.

A inspeção inicial encontrou 14 testes ou utilitários que mencionam main.ts.
Preservar os testes de interface e migrar os recortes textuais do trecho alterado para
testes diretos de comportamento. A comparação inicial dos imports estáticos de topo
não revelou ciclos. Imports locais em funções e descoberta dinâmica precisam de revisão
específica antes de remover um módulo.
