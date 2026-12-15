# HANDOFF - estado atual

> Sobrescrever a cada handoff (histórico no CHANGELOG_AGENTES.md). Histórico antigo: docs/HANDOFF_ARQUIVO.md.

- **Data/hora:** 2026-12-15 03:32
- **Agente:** Codex
- **Dono da tarefa agora:** ninguém (lote de arquivos concluído)
- **Branch / commit:** main / base b89d62d

## Objetivo da tarefa
Aplicar S4-R02 e proteger a abertura de arquivos locais, com commit e publicação na main autorizados.

## Estado atual
- Feito: incorporação do diff de 237e010, autorização de caminhos diretos, recentes, pastas e URLs file:, além de invalidação de respostas em cache quando a política muda.
- Validado localmente. Publicação em main autorizada pelo usuário.
- Pendente para outros lotes: isolamento dos plugins e MCPs, revisão de credenciais e logs e medição com HUD.

## Arquivos alterados
- elo_tools.py usa authorize_path antes de devolver resultados ou abrir os alvos locais tratados neste lote.
- tests/test_app_launcher_and_fs.py inclui sete regressões para arquivos, pastas e navegador.
- docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md registram as etapas 0 e 1. Backup local anterior em .agent-backup/etapa1-0320.md.

## Comandos rodados e resultado
- 18 testes específicos e 8 de handoff aprovados. Python unittest discover com ELO_DATA_DIR isolado, 795 executados, 4 ignorados e zero falhas. Node serial, 290 aprovados.
- Sem mudança no frontend ou Android. Lint local não configurado.
- Referência da etapa 0: build OK, Python 788 com 4 ignorados, Node 290 aprovados. Backend isolado em três execuções, mediana de 1,529 s até wait_ready e RSS de 80,40 MiB. CPU de 0 a 0,2% de um núcleo durante 10 s após 3 s de espera, sem HUD. Timeout do MCP passou em cinco repetições.

## Decisões e hipóteses
Preservar a política central, os modelos, o cofre e a regra D-006. Reaproveitar o código da outra branch sem alterar o worktree dela. O navegador recebe a URI reconstruída do caminho autorizado.

## O que foi tentado e NÃO funcionou
- O teste de revogação retornava a mensagem de sucesso anterior por 10 s. A chave de deduplicação agora inclui a política de arquivos.
- A primeira suíte completa encontrou duas seções de objetivo no HANDOFF da etapa 0. O histórico foi separado das seções atuais.
- O Git no terminal não resolveu github.com. A integração GitHub confirmou a base remota e os hashes dos arquivos.

## Riscos e pontos de atenção
Preservar manifesto local do navegador, Ultron/ e três saídas temporárias fora do commit. Usar TEMP/TMP sem exclamação fora da árvore e ELO_DATA_DIR temporário. O runtime MCP exige servidor habilitado e filtra segredos do ambiente nos resultados. A política de ferramentas nativas não isola processos externos.

## PRÓXIMA AÇÃO
Conferir a CI deste lote e continuar a revisão de isolamento de plugins e MCPs.

## Perguntas em aberto
Nenhuma para este lote.

### Histórico de validação anterior

### Validação local de 2026-12-15 — Codex

- Objetivo: validar a integração local de main em codex/android-independent, commit 8546837.
- Manifesto do navegador preservado com o caminho desta cópia. O build regenerou frontend/dist. Nenhum código-fonte alterado nesta validação.
- Build npm.cmd run build: OK. Python unittest discover: 755 testes, 4 falhas e 4 pulados. Node --test --test-concurrency=1: 290 aprovados.
- As quatro falhas foram reproduzidas isoladamente em test_windows_browser_bootstrap.py. INICIAR-ULTRON.cmd e esse teste são idênticos em 63a6c15 e 8546837.
- Próxima ação: diagnosticar por que o bootstrap simulado retorna 3 quando Chrome ou Edge já está presente na fixture.

### Diagnóstico adicional — Codex

- Os três testes do bootstrap passaram com TEMP e TMP sem `!`. O diretório padrão com `!` interfere no CMD com expansão atrasada.
- Apontar TEMP/TMP para o projeto, na Área de Trabalho, introduziu quatro falhas de isolamento em outros testes. Usar um diretório temporário externo, como `C:\workspace`, para as duas variáveis.
- A execução completa com esse diretório ficou sem retorno do terminal. Confirmar o resultado antes do push. Nenhum código-fonte alterado.

### Resultado final da validação local

- Python com temporários em C:\workspace: 755 testes executados, 751 aprovados, 4 ignorados e zero falhas no Codex.
- No PowerShell do usuário, a suíte completa registrou uma falha no encerramento do subprocesso MCP. O mesmo teste passou nas três reexecuções isoladas. A falha da suíte completa não foi reproduzida isoladamente.
- Build frontend OK, 290 testes Node aprovados. Nenhum código-fonte alterado nesta validação.
- Próxima ação: publicar os quatro commits já existentes de codex/android-independent quando autorizado. Manter manifesto local, documentação de handoff e pasta Ultron/ fora do push de código.

### Merge e publicação de 2026-12-15 — Claude

- **Feito:** merge de `melhorias/pontos-de-atencao` concluído no commit b89d62d e enviado a origin/main. Cadeia de modelos de texto confirmada como `gemini-3.8-flash` → `gemini-3.6-flash` (3.7 está descontinuado no Google); teste de roteamento ajustado para não depender de três modelos.
- **Validação:** Python 788 testes OK (um ignorado); Node 290 aprovados; `git diff --check` limpo.
- **Dono da tarefa agora:** ninguém.
- **Pendente:** commitar esta documentação (aguarda aprovação); acompanhar a CI/publicação disparada pelo push; apagar ou ignorar merge_out.txt, unittest_merge.txt e diff_check.txt na raiz; S4-R02 continua pendente. Dependências não foram atualizadas.
- **PRÓXIMA AÇÃO:** conferir o resultado da CI no GitHub e decidir sobre o commit da documentação.