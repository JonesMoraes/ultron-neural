# HANDOFF — estado atual

> Sobrescrever a cada handoff (o histórico fica no `CHANGELOG_AGENTES.md`). Histórico antigo: `docs/HANDOFF_ARQUIVO.md`.

- **Data/hora:** 2026-12-11 17:02
- **Agente:** Codex (aplicativo desktop; CLI local confirmado como 0.174.0-alpha.17)
- **Dono da tarefa agora:** ninguém (revisão concluída; livre para o próximo agente assumir uma tarefa autorizada)
- **Branch / commit:** `main` / `338c6d8`; alterações desta sessão ainda sem commit.

## Objetivo da tarefa
Concluir a infraestrutura de colaboração Claude Code ↔ Codex existente, preservando regras e histórico. Usuário autorizou a continuação após o reconhecimento da Etapa 1.

## Estado atual
- **Feito:** reconhecimento local; inventário ampliado com versões, origem, localização, skills e estado de plugins; guia de uso diário; skills revisadas e sincronizadas; validação de campos preenchidos e data declarada; lembrete JSON de erros/avisos; testes de regressão e simulação isolada Claude → Codex H-SIM-001.
- **Em andamento:** nada.
- **Pendente:** testar o disparo automático do hook no Claude Code real (CLI fora do PATH); hook Git pre-commit opcional, somente após aprovação específica. Nenhuma instalação ou configuração MCP nova necessária para este fluxo.

## Arquivos alterados
- `docs/CAPACIDADES.md` — inventário verificado, comandos de uso diário, sugestões e limitações.
- `docs/HANDOFF.md` — estado real, resultados e liberação do dono.
- `docs/CHANGELOG_AGENTES.md` — entrada acrescentada, preservando histórico.
- `docs/DECISOES.md` — D-004 e D-005 acrescentadas; decisões antigas preservadas.
- `.claude/skills/handoff/SKILL.md` e `.agents/skills/handoff/SKILL.md` — leitura prévia, preservação de mudanças, data/formato e validação.
- `.claude/skills/retomar/SKILL.md` e `.agents/skills/retomar/SKILL.md` — retomada isolada somente de leitura; edição pertence à execução autorizada posterior.
- `scripts/handoff-check.ps1` e `scripts/handoff-check.py` — rejeitar metadados/seções vazios e datas inválidas; conferir data declarada contra o commit em precisão de minuto. PowerShell informa erros/avisos também no lembrete; Python passou a conferir o limite de tamanho de AGENTS.
- `tests/test_handoff_validation.py` — novo; oito cenários em cópias isoladas, exercitando Python e PowerShell quando disponível.
- Backups anteriores às alterações em `.agent-backup/codex-20261211-164911/`; simulação em `.agent-backup/simulacao-handoff-codex/`; logs Python/Node em `.agent-backup/collab-*-final.log` (todos locais, ignorados pelo Git).
- Alterações preexistentes preservadas: `docs/ANDROID-APK.md` e `tools/browser-agent/native-host/com.openai.codexextension.json`. Não incluir num futuro commit desta tarefa sem decisão do usuário.
- `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json` e `.gitignore` já atendiam ao protocolo e foram preservados.

## Comandos rodados e resultado
- `git status`, `git log -n 10 --oneline`, branch/hash: conferidos; base `338c6d8`.
- `python -m unittest discover -s tests -p "test_handoff_validation.py"`: oito testes passaram após reproduzir as falhas e corrigi-las.
- `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`, com `ELO_DATA_DIR` temporário: 749 testes, OK, um ignorado.
- `node --test --test-concurrency=1 tests/*.test.mjs`: 231 passaram, zero falhas.
- Simulação fictícia H-SIM-001: texto de exemplo preparado no papel Claude, conferido no papel Codex, dono liberado e diário atualizado somente na cópia isolada. Ambos os validadores retornaram 0 antes e depois da conclusão; nenhum CLI Claude foi executado.
- `handoff-check.ps1`, `handoff-check.py`, `sync-agents.ps1 -Check`: validados no Codex; a conferência final é executada após salvar este estado. Frontmatter, importação `@AGENTS.md`, tamanho de regras e histórico append-only conferidos.
- `git diff --check` nos arquivos da tarefa: sem erros; avisos de conversão LF/CRLF são do Git local.
- Frontend/Android/PyInstaller: não compilados (nenhum arquivo dessas áreas alterado). Lint não configurado.

## Decisões e hipóteses
- D-001 a D-003 preservadas; D-004 valida conteúdo/data declarada; D-005 reutiliza infraestrutura e separa cache, TOML ativo e capacidades da sessão.
- Data/hora é local (nesta máquina, America/Sao_Paulo), com precisão de minuto. Validadores retornam 0 para avisos de data antiga; o agente deve revisar o aviso antes de encerrar.
- CLI Codex e scripts foram testados neste ambiente. Importação e disparo do hook pelo Claude Code real continuam sem comprovação; `@AGENTS.md` permanece no adaptador.

## O que foi tentado e NÃO funcionou
- Testes iniciais reproduziram aceite indevido de campos vazios, datas inválidas e data antiga mascarada pela cópia do arquivo; o hook não informava contexto inválido. Todos esses cenários passaram após a correção.
- Fixtures iniciados por Python herdavam PSMODULEPATH do PowerShell 7 do host; o Windows PowerShell 5.1 não encontrava Get-FileHash. O ambiente apenas dos subprocessos de teste foi ajustado para deixar o Windows PowerShell carregar seus módulos padrão, sem alterar configurações pessoais.
- A conferência final encontrou o falso positivo da palavra portuguesa “todo” como marcador de tarefa pendente no PowerShell. A comparação passou a respeitar maiúsculas/minúsculas, como no Python; regressão adicionada e suítes completas repetidas (749 Python; 231 Node).
- Consulta ao catálogo por Codex Security não retornou correspondência exata; nenhuma instalação ou disponibilidade presumida.

## Riscos e pontos de atenção
- O hook é lembrete, não grava o contexto automaticamente nem bloqueia a saída. O script foi exercitado, mas o disparo pelo Claude Code requer esse CLI.
- A busca por segredos reconhece padrões conhecidos; não garante detectar todo formato de credencial. Não ler/copiar auth.json nem cofres.
- Rodar `scripts/sync-agents.ps1` após editar skills em `.claude/skills/`.
- O inventário distingue cache e capacidades ativas; contas externas não foram conectadas/verificadas.
- Nenhum commit, instalação de plugin, novo MCP ou hook Git foi realizado nesta sessão.

## PRÓXIMA AÇÃO
No próximo agente, executar retomar; para validar a única integração ainda não exercitada, confirmar o Claude Code instalado e testar o disparo do hook Stop neste repositório.

## Perguntas em aberto para o usuário
- Deseja instalar posteriormente o hook Git pre-commit opcional? A instalação não foi autorizada especificamente nesta sessão.
- Qual o destino das duas alterações preexistentes fora do escopo? Foram mantidas intactas.
