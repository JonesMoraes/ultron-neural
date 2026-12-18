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

## Módulos e validação

O servidor importa a fachada `elo_integration_tools.py`. As implementações em
`ultron_core/integrations` não devem importar o registro de ferramentas.
Na interface, `frontend/src/main.ts` conecta eventos aos cartões de `hud/`.
Navegação musical, preferências do microfone e avisos ficam em
`music-navigation.ts`, `mic-preferences.ts` e `notice.ts`.
O controlador em `planetary-map-hud.ts` libera o renderizador e os eventos
quando o cartão fecha ou sai do DOM.

Em um clone limpo no Windows, com Python 3.12 e Node 22, execute os comandos
na raiz em uma sessão PowerShell dedicada. Pare na primeira falha.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
$env:ELO_DATA_DIR = Join-Path $env:TEMP ("ultron-qa-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $env:ELO_DATA_DIR | Out-Null
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'
node --test --test-concurrency=1 tests/js/*.test.mjs
git diff --check
```

Use dados de teste e provedores simulados. A pasta temporária não bloqueia
a rede. Não rode o build Android simultaneamente aos testes Node.
Confira as duas personas, reconexão, permissões e áudio em 1280 × 720 e
390 × 844. Antes da distribuição, valide a instalação e a atualização em
Windows limpo. Confira se as preferências permanecem após a atualização.

## Reversão

Em uma árvore limpa, crie uma branch de correção com `git switch -c fix/retorno`.
Use `git revert <hash>` no commit causador. Se várias alterações dependerem
umas das outras, reverta primeiro a mais recente. Repita a validação acima.
Para voltar ao aplicativo anterior, preserve os dados locais separadamente
e use o último instalador validado. Não envie o perfil junto com o código.
