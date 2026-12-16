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

## Dependências e diagnóstico

- O build usa TypeScript e Vite. Os tipos de Three.js e Leaflet participam da
  compilação. O globo usa Three.js e a visão de rua carrega Leaflet sob demanda.
  Os testes de DOM dependem de jsdom. Manter o lock do npm junto com o manifesto.
- Em diretório novo, executar `npm.cmd --prefix frontend ci` e depois
  `npm.cmd --prefix frontend ls --depth=0`. ENOTCACHED em modo offline indica
  cache incompleto. Repetir com acesso ao registro antes de alterar versões.
- No ambiente Python, rodar `python -m pip check`. A integração facial é opcional.
  O pacote dlib-bin pode fornecer o módulo dlib sem satisfazer os metadados de
  face-recognition. Verificar o import separadamente e testar a câmera antes
  de declarar o recurso disponível. Evitar instalar duas distribuições do módulo.
- Validar o empacotamento com PyInstaller e Inno Setup em uma cópia limpa.
  O manifesto nativo é gerado na máquina de destino. O certificado público
  de certifi precisa permanecer no pacote para as conexões HTTPS.
