# Continuidade do ULTRON Neural

## Barra do HUD principal

- Objetivo concluído: simplificar os botões do topo e reduzir o brilho contínuo do atalho de chat.
- `frontend/index.html` reúne Diário, Agenda e Painel à esquerda. À direita ficam microfone, persona, menu Mais com Anti-eco e Dupla, e conexão. O nome da persona fica centralizado.
- `frontend/src/style.css` aplica bordas por grupo, ícones e contadores compactos em janelas estreitas, duas linhas a partir de 520 px e destaque do chat em foco, hover ou resposta nova.
- `frontend/src/main.ts` fecha o menu Mais com Escape ou clique externo, devolve o foco quando necessário e marca mensagens novas sem marcar o histórico recuperado.
- `tests/frontend-agenda-and-lighting.test.mjs` cobre a organização dos controles. `tests/frontend-typography.test.mjs` verifica os rótulos. `tests/frontend-chat-formatting.test.mjs` cobre o aviso de resposta nova. `tests/frontend-glass-lightness.test.mjs` verifica o status de conexão sem desfoque.
- `npm run build` passou. `unittest discover -s tests -p 'test_*.py'` concluiu com 733 aprovados e 4 pulados. `node --test --test-reporter=dot tests/*.test.mjs` passou com 229 testes.
- Próximo passo: abrir o aplicativo desktop e conferir a barra em janela larga e estreita. O navegador deste ambiente não conectou à prévia local em `127.0.0.1:4173`.

## Memória e rotinas

- Objetivo concluído: continuar a reorganização local da aba iniciada pelo Claude e completar os fluxos de busca e agendamento.
- `frontend/index.html` organiza busca, rotinas e atividade recente, inclui as frequências Manual, Diária, Dias úteis e Semanal, e oferece escolha do dia para rotinas semanais.
- `frontend/src/settings-background.js` mostra o resultado da busca abaixo do campo, liga os controles de edição e agendamento e exibe o último acionamento. A troca de persona limpa a visualização anterior.
- `frontend/src/settings.css` ajusta contraste, quebra de linhas do resultado e legibilidade dos campos.
- `ws_server.py` recebe frequência e dia em criação e edição e retorna o ID da busca para vincular o resultado ao pedido.
- `elo_task_queue.py` valida as frequências, mantém a compatibilidade com rotinas antigas e preserva o estado pausado e o controle de duplicação quando uma rotina é editada.
- `tests/test_task_queue_routines.py` cobre rotinas salvas no formato antigo, disparo por dia, prevenção de duplicatas, validação do dia semanal e isolamento entre personas.
- `npm run build` passou. `unittest discover -s tests -p 'test_*.py'` passou com 733 aprovados e 4 pulados. `node --test --test-reporter=dot tests/*.test.mjs` passou com 229 testes. `git diff --check` passou.
- As rotinas agendadas dependem de o aplicativo estar aberto no horário local. A recuperação ao reabrir fica como possível evolução.
- Próximo passo: abrir o painel desktop e validar, na aba Memória e rotinas, a apresentação da pesquisa e a criação e edição de uma rotina semanal.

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

## Validação de abertura do desktop

- Objetivo: conferir a abertura do HUD atualizado. Nesta etapa foi alterado apenas `HANDOFF.md` para registrar a validação.
- `npm run build` passou. O servidor desktop iniciou e o cliente abriu a conexão de eventos.
- A rota `/api/memory/recent` registrou `model-not-found`. A validação visual em janela larga e estreita segue pendente.
- Próximo passo: abrir o HUD, redimensionar a janela e conferir a barra superior nas duas larguras.
- `node --test --test-reporter=dot tests/*.test.mjs` registrou duas falhas em `tests/frontend-diary.test.mjs`: o ambiente dos testes de troca de persona não define `duoCallActive`.
- A tentativa posterior de acessar `127.0.0.1:13000` recebeu conexão recusada. Confirmar que a janela segue aberta antes de iniciar a inspeção visual.

## Latência de resposta na Dupla

- `frontend/src/main.ts` gera o segundo turno enquanto a primeira fala toca e mantém a reprodução em ordem.
- `tests/frontend-events.test.mjs` exige que o segundo turno seja gerado e exibido antes do fim da primeira fala. `tests/frontend-diary.test.mjs` inicializa o estado da Dupla nos testes de troca de persona.
- `npm run build` passou. `unittest discover -s tests -p 'test_*.py'` executou 738 testes, com 4 pulados. `node --test --test-reporter=spec tests/*.test.mjs` passou com 231 testes.
- Via HTTP local com dados isolados, a memória recente respondeu em 56 ms e a consulta de horário em 299 ms na primeira chamada e 3 ms na segunda. O chat Gemini retornou `missing_api_key` em 896 ms neste ambiente.
- Próximo passo: medir o tempo de resposta de uma mensagem simples e de uma conversa em Dupla no desktop autenticado.

## Layout da Sala de conversa

- `frontend/index.html` integra a sala ao painel do chat, com título, estado e três opções de destinatário.
- `frontend/src/style.css` aplica o destaque da persona ativa, posiciona a sala ao lado do chat a partir de 1360 px e integra os controles acima do histórico em janelas menores. Em telas baixas, limita a altura do histórico para preservar a área de envio.
- `frontend/src/main.ts` mostra Modo texto, Microfone conectado ou Respondendo e devolve o foco ao menu Mais ao fechar.
- `npm run build` passou. `unittest discover -s tests -p 'test_*.py'` executou 738 testes com 4 pulados. `node --test --test-reporter=spec tests/*.test.mjs` passou com 231 testes.
- Edge validou abertura, seleção de JINX, campo de envio livre e fechamento em 1920×1080, 1366×768, 1280×720, 390×600 e 320×480.
- Próximo passo para validação com voz real: abrir a Sala de conversa no desktop autenticado e confirmar a indicação de microfone durante uma conversa.

## Limpeza e sincronização do projeto

- `.gitignore` preserva as regras de credenciais, sessões e dependências locais e acrescenta os padrões de auditoria e testes descartáveis.
- `_tmp_patch4.py` foi retirado do versionamento porque as duas funções que o patch adicionava já estão implementadas em `elo_face_db.py`. Os resíduos locais de auditoria, testes e logs foram removidos da pasta do projeto.
- `npm run build` passou. `unittest discover -s tests -p 'test_*.py'` executou 738 testes, com 4 pulados. `node --test --test-reporter=spec tests/*.test.mjs` passou com 231 testes.
- Próximo passo para migração: clonar a branch `codex/android-independent` e executar `INICIAR-ULTRON.cmd`. Configurar as credenciais na nova instalação. O Cloudflared portátil é opcional e a instalação está descrita em `docs/ANDROID-APK.md`.

## Instalação limpa pelo inicializador Windows

- `INICIAR-ULTRON.cmd` limpa a instalação na primeira preparação e no modo `--reinstalar`. Instala dependências Python, reconhecimento facial, pacotes npm fixados em lockfiles e tenta instalar Cloudflared quando necessário. Reaproveita a instalação quando os manifestos não mudaram.
- `scripts/Preparar-Instalacao-ULTRON.ps1` chama os desinstaladores conhecidos, preserva dados de usuário e retira possíveis sessões dos pacotes antigos de Programs. Limpa os diretórios gerados do clone.
- `tools/browser-agent/package.json` declara a dependência ws já presente no lockfile. `README.md` documenta o fluxo e o escopo do desktop.
- Testes: 738 Python executados, com 4 pulados, e 231 Node aprovados. A limpeza isolada, a abertura simulada pelo CMD, a resolução local das dependências Python e o detector facial passaram.
- Próximo passo: validar o primeiro lançamento em Windows com WinGet e internet. O teste de instalação npm em pasta nova parou por DNS. Nenhuma desinstalação real foi executada neste PC.

## Atualização da pasta local e validação — 10/12/2026

- Objetivo concluído: aplicar à pasta `C:\Users\Windows 10 MF\Desktop\ultron-neural` as 30 atualizações ausentes da `main` e testar. A pasta agora está em `codex/android-independent`, commit `23036c1`, acompanhando `origin/codex/android-independent` (0 commits de diferença). A `main` foi preservada; nada foi enviado ao GitHub.
- Código recebido pela troca de branch; nenhuma correção adicional do código-fonte foi necessária. Arquivos de documentação alterados localmente: `docs/ANDROID-APK.md` (resultado do build Android e Java usado) e `HANDOFF.md` (este registro).
- Ambiente local preparado: `npm ci --no-audit --no-fund` em `tools/browser-agent`; instalação de `dlib-bin`, `face-recognition-models` e `face-recognition --no-deps` na `.venv`. Os requisitos de `requirements.txt` foram conferidos e estão satisfeitos. O detector real carregou e retornou zero rostos numa imagem sintética preta de 32 × 32, sem usar câmera ou fotos pessoais.
- `frontend/dist` foi recompilado com `npm run build`: passou. `.venv/.ultron-install-complete` recebeu o hash dos mesmos manifestos usados pelo inicializador, após conferir o ambiente, para reaproveitar as dependências e evitar a limpeza de primeira instalação. O script de desinstalação/limpeza não foi executado.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py'`, com `ELO_DATA_DIR` temporário: execução final passou, 738 testes, 737 aprovados e 1 pulado. A execução inicial teve um erro de conexão HTTP local; uma repetição do grupo teve timeout em outro teste. Esses erros não se repetiram na suíte completa após concluir o build Android.
- `node --test tests/*.test.mjs`: execução inicial teve 230 aprovados e uma falha de temporização no fechamento das configurações. `node --test --test-concurrency=1 tests/*.test.mjs`: execução final passou, 231 aprovados, zero falhas. O teste espera 860 ms para um fechamento programado após 800 ms; evite executar esta suíte junto do build Android neste computador. O teste e o comportamento da aplicação não foram alterados.
- `gradlew.bat --no-daemon assembleDebug testDebugUnitTest`, com Temurin 17 e SDK local: passou, 23 testes aprovados. APK 2.8.5 em `android/app/build/outputs/apk/debug/app-debug.apk`. Java 25.0.4 do Android Studio falhou antes de compilar; foi usado um JDK 17 separado em `%LOCALAPPDATA%\UltronBuildTools\jdk17\jdk-17.0.21.1+2`, com download oficial e checksum SHA-256 conferido.
- `.\.venv\Scripts\python.exe web_gemini_server.py --check`: passou. Um servidor temporário com dados isolados iniciou HTTP e os dois WebSockets; `/api/status`, a interface atualizada e seus 8 assets retornaram HTTP 200. O processo temporário foi encerrado, sem deixar as portas do aplicativo ocupadas.
- Logs completos estão em `%TEMP%\ultron-update-frontend-build.log`, `ultron-update-python-final.log`, `ultron-update-node-final.log` e `ultron-update-android-build.log`. `git diff --check` passou.
- Limites: chamadas reais de texto/voz e serviços autenticados não foram exercitados. ADB não tem aparelho/emulador conectado; não houve instalação no celular nem testes instrumentados. Cloudflared não está instalado; o túnel remoto permanece dependente dessa instalação opcional. Os dois arquivos de documentação acima estão modificados localmente; o atualizador Git exige tratar essas alterações antes de aplicar futuras atualizações.
- Próximo passo: abrir `INICIAR-ULTRON.cmd` desta pasta para usar a versão atualizada. Para validar contas e dispositivos reais, conferir Sala de conversa, Memória e rotinas e IA & Provedores no desktop autenticado; o build e os testes automatizados locais já foram concluídos.

## Clone padrão com a versão atual — 10/12/2026

- Objetivo: entregar as atualizações desktop na branch padrão `main`, para `git clone` comum seguido de `INICIAR-ULTRON.cmd` preparar e abrir a versão atual. Integração preparada preservando os históricos da `main` e de `codex/android-independent`.
- `README.md` usa o clone padrão e os links da `main`, documenta o inicializador automático e esclarece que Java/Android não são necessários para usar o desktop.
- `.github/workflows/ci.yml` usa Node 22, compatível com o inicializador, e publica instaladores somente a partir da `main`.
- `INICIAR-ULTRON.cmd` procura Edge nas três pastas aceitas após a instalação pelo WinGet. `tests/test_windows_browser_bootstrap.py` executa o bloco real de detecção no CMD, com o instalador externo controlado: os dois locais antes rejeitados falharam antes da correção; os três testes passaram depois dela. Navegador existente evita instalação, e instalação malsucedida continua retornando erro.
- Um ambiente Python 3.12 vazio instalou `requirements.txt` com `requirements-lock-windows.txt`. `npm ci --no-audit --no-fund` e `npm run build` passaram sem dependências reaproveitadas do projeto original.
- O inicializador completo instalou também reconhecimento facial e a ponte do navegador, compilou o HUD, gravou o marcador de instalação e chegou ao preflight do aplicativo. O limite de desinstalação foi simulado para preservar os programas deste PC; a instalação global por WinGet não foi exercitada. O atalho temporariamente atualizado pelo teste foi restaurado. Nenhuma chave foi necessária para preparar a instalação.
- Verificação geral: `unittest discover -s tests -p 'test_*.py'` passou com 741 testes (740 aprovados, 1 pulado); `node --test --test-concurrency=1 tests/*.test.mjs` passou com 231 aprovados. Build e `git diff --check` passaram. Logs em `%TEMP%\ultron-clone-python-tests.log`, `ultron-clone-node-tests.log`, `ultron-clone-build.log` e `ultron-clone-bootstrap.log`.
- Revisão independente antes da promoção à `main`: identificou o problema do Edge acima, corrigido com reprodução e regressão. A integração parte do PR #1 e preserva os commits das duas branches.
- Limites: reinstalação de programas globais, contas reais e dispositivos Android não foram exercitados nesta etapa. `pip check` considera ausente a distribuição `dlib` pedida pelo pacote opcional `face-recognition`; o módulo é fornecido por `dlib-bin`, e o detector real foi carregado e testado pelo inicializador. Não substituir a wheel por compilação manual do dlib.
- Próximo passo para uso: clonar normalmente e abrir `INICIAR-ULTRON.cmd`; o desktop dispensa Java/Android e comandos manuais de ambiente. Para confirmar a distribuição, conferir a `main` remota e o PR #1. Credenciais continuam sendo cadastradas no aplicativo; não versionar segredos.

- Publicação confirmada nesta máquina: PR #1 integrado na `main`, commit `3778b8b`; clone remoto sem `--branch` conferido, com árvore idêntica à versão testada. A pasta local agora acompanha `origin/main`.
