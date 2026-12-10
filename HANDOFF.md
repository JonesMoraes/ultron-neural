# Continuidade do ULTRON Neural

## Diagnóstico e reparo das chaves

- Objetivo atual: organizar IA & Provedores e aplicar às chaves o diagnóstico, o reparo e a correção assistida.
- `frontend/index.html` e `frontend/src/settings.css` separam diagnóstico, dados do provedor e cadastro. Resultados por chave e pendências ficam recolhíveis no topo.
- `frontend/src/settings.ts` apresenta os resultados, retesta as falhas e revalida uma reserva antes de substituir uma chave ativa recusada ou sem cota no Gemini, OpenAI ou Anthropic. Os demais casos abrem o formulário ou banco correto.
- `frontend/src/provider-key-bank.js` e `frontend/src/provider-key-bank.d.ts` permitem retestar só falhas no perfil do navegador e mostram o último estado no cartão de cada chave.
- `elo_config.py` e `ws_server.py` validam a troca sob o bloqueio do cofre. A chave reserva precisa estar disponível e o identificador da chave ativa precisa coincidir com o diagnosticado.
- `tests/test_provider_key_bank.py` e `tests/frontend-settings.test.mjs` cobrem a troca conhecida, a proteção contra troca concorrente, a correção assistida e o reteste no perfil.
- `npm run build` passou e atualizou `frontend/dist`. `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'` executou 735 testes com 731 aprovados, 4 pulados e zero falhas. `node --test tests/*.test.mjs` passou com 225 testes.
- Próximo passo, para validar com contas reais: abrir IA & Provedores e acionar Testar todas as chaves. Os testes automatizados usaram credenciais fictícias.

## Correção das seis falhas da suíte Python

- Objetivo atual: eliminar as seis regressões pendentes em checkpoints, captura, Marketplace MCP e mapas.
- `elo_checkpoints.py` lê os blobs diretamente no Git, sem interpretar a referência como caminho do Windows, e valida a leitura de todos os arquivos antes de iniciar a restauração.
- `elo_tools.py` usa o cache de capturas e recortes dentro dos dados do ULTRON. Abre a busca externa do mapa mesmo quando os provedores não retornam coordenadas.
- `ws_server.py` devolve uma mensagem de rede com HTTP 502 quando o download binário do Marketplace falha.
- `tests/test_vision_mode.py`, `tests/test_mcp_marketplace.py`, `tests/test_panel_autofill_and_effects.py` e `tests/test_poi_ducking_disambiguation.py` usam imagens, downloads e respostas de geocodificação controlados. Os dois testes existentes de checkpoints mantêm as verificações reais de restauração e bytes.
- Os seis testes focados passaram. A última execução de `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'` com diretório de dados temporário teve 730 aprovados, 4 pulados e zero falhas. `node --test tests/*.test.mjs` passou com 224 testes.
- Próximo passo, se for preciso validar os serviços reais: reproduzir pelas telas correspondentes em uma sessão do Windows com acesso aos provedores. Os testes automatizados usam uma imagem sintética e respostas controladas para download e geocodificação.

## Reparo de integrações no Painel de Controle

- Objetivo atual: concentrar o diagnóstico em Conexões MCP e reparar falhas conhecidas ou orientar a correção manual.
- `frontend/index.html` e `frontend/src/settings.css` organizam os controles de diagnóstico, a lista de correção assistida e os filtros.
- `frontend/src/settings.ts` usa os diagnósticos para montar a fila de reparos, abrir o formulário no campo pertinente, salvar e testar novamente. `frontend/src/settings-integration.js` separa a correção salva do rascunho do editor.
- `mcp_runtime.py`, `mcp_presets.py` e `ws_server.py` recuperam lançadores conhecidos ou pacotes gerenciados do catálogo, verificam a conexão e só então gravam o comando corrigido. Alterações concorrentes na integração impedem a substituição da configuração.
- `tests/test_mcp_diagnostics.py` cobre reparo válido, configuração personalizada preservada e tentativa malsucedida. `tests/frontend-settings.test.mjs` cobre a transição do reparo para a entrada guiada de credencial e o reteste.
- A validação usa pacotes e credenciais simulados nos casos novos. Para instalações reais sem Node.js, credencial ou vínculo, a lista exibe o diagnóstico e abre a ação apropriada.
- `npm run build` atualizou `frontend/dist`. O teste focado `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_mcp_diagnostics.py' -v` passou com 8 testes. `node --test tests/*.test.mjs` passou com 224 testes.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'`, com `ELO_DATA_DIR` temporário, executou 734 testes. Repetiu as 6 falhas já registradas em checkpoints, captura de tela, Marketplace MCP e mapas. Quatro testes foram pulados.
- Na próxima validação com serviços reais, abra Conexões MCP, use Testar todas e depois Reparar falhas. Confira os itens restantes em Correção assistida.

## Testes em lote no Painel de Controle

- Objetivo atual: testar as integrações habilitadas e todas as chaves salvas em ações separadas.
- `frontend/index.html` expõe os dois botões e seus resultados. `frontend/src/settings.ts` salva a configuração das integrações uma vez, reaproveita o diagnóstico individual e enumera as chaves do cofre, inclusive as de reserva.
- `frontend/src/provider-key-bank.js` verifica as chaves salvas no perfil do navegador. `frontend/src/provider-key-bank.d.ts` e `frontend/src/main.ts` conectam esse teste ao painel.
- `ws_server.py` aceita `quiet` no teste Gemini para apresentar o resultado no lote sem emitir um alerta de voz para cada chave recusada.
- `tests/frontend-settings.test.mjs` cobre o lote entre abas, falha intermediária, chaves de reserva, provedores sem teste e o banco do navegador com credenciais sintéticas.
- `npm run build` passou e atualizou `frontend/dist`. `node --test tests/*.test.mjs` passou com 223 testes.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'`, com `ELO_DATA_DIR` temporário, executou 732 testes e repetiu as 6 falhas da verificação anterior em checkpoints, captura de tela, Marketplace MCP e mapas. Houve 4 testes pulados.
- A verificação MCP abre a conexão e lista as ferramentas. Habilidades internas sem endpoint próprio não entram nesse diagnóstico. Provedores de chaves sem verificador são identificados no resultado.
- Os dois controles estão disponíveis no build local. Para validação com as integrações reais, abra o Painel de Controle e acione cada botão. A etapa anterior da biblioteca de fotos continua abaixo.

## Objetivo atual

- Concluir a primeira etapa da biblioteca de fotos local na branch `codex/android-independent`, a partir das alterações locais encontradas após `305c8b3`.

## Arquivos

- `elo_photo_library.py` fecha o SQLite ao fim de cada operação, retoma detecções pendentes, reaproveita grupos nas novas importações e corrige a busca por pessoa e data e a leitura de GPS.
- `tests/test_photo_library.py` cobre a reabertura do índice no Windows, a recuperação de detecções pendentes, o agrupamento incremental e a leitura de data e GPS em JPEGs sintéticos.
- `docs/BIBLIOTECA-FOTOS-LOCAL.md` documenta a retomada de detecções pendentes e o agrupamento incremental.
- `elo_face_db.py` já tinha alterações locais para expor `detect_faces()` e `FaceDB.add_embeddings()`.
- `_tmp_patch4.py` já estava na pasta de trabalho. A edição que ele descreve já está presente em `elo_face_db.py`.

## Verificação

- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_photo_library.py'` passou com 4 testes.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_face_db.py'` passou com 19 testes.
- Uma execução com dlib e uma imagem sem rostos confirmou que o índice registra a detecção como concluída.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'`, com `ELO_DATA_DIR` temporário, executou 732 testes. Houve 4 saltos e 6 falhas fora da biblioteca: dois erros de restauração de checkpoints, um erro de acesso ao cache de captura, uma falha do Marketplace MCP e duas falhas de geocodificação.
- `node --test tests/*.test.mjs` passou com 220 testes.
- O build do frontend se aplica quando a interface for integrada.

## Dependências e próximo passo

- Pillow lê os metadados. A detecção depende de `face_recognition`/dlib e os testes da biblioteca usam um detector simulado.
- A integração com o HUD fica na próxima etapa. Começar por definir o acionamento local da busca e da seleção de pastas, usando `PhotoLibrary.hud_search()` e respeitando a permissão de arquivos do projeto.
