# Inventário e uso da colaboração Claude ↔ Codex

Levantamento local em 2026-12-11 16:53 (America/Sao_Paulo).

## Como usar no dia a dia

1. Abra o repositório e peça `retomar`: o agente lê o contexto, confere Git e resume em cinco linhas. A retomada isolada não escreve arquivos.
2. Para executar a tarefa autorizada, o agente registra seu nome como dono em `docs/HANDOFF.md`. Use um único dono por tarefa; paralelismo requer branches/worktrees separados.
3. Antes de encerrar ou trocar de agente, peça `handoff`. O agente registra estado real, tentativas, decisões e a próxima ação; libera o dono e valida o contexto.
4. Edite skills em `.claude/skills/`; rode `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sync-agents.ps1` para atualizar `.agents/skills/`. O adaptador `CLAUDE.md` importa as regras de `AGENTS.md`.

Prompt para retomar:

> Leia AGENTS.md e docs/HANDOFF.md, resuma objetivo, decisões, tentativas que falharam e a próxima ação, e só depois continue.

Validação manual (na raiz):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/handoff-check.ps1
.\.venv\Scripts\python.exe scripts/handoff-check.py
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/sync-agents.ps1 -Check
```

Os validadores exigem metadados e seções preenchidos, conferem data declarada contra o último commit (precisão de minuto, hora local), sincronização e importação de regras. A busca por segredos usa padrões conhecidos: não prova ausência de qualquer segredo. Não ecoa valores encontrados. Um aviso de data antiga exige revisão do agente, embora o comando retorne 0 se não houver erros estruturais.

## Projeto e ferramentas compartilhadas

Python 3.12.10 (`.venv`, pip/requirements.txt); TypeScript/CSS e Vite (`frontend/`, npm/package-lock.json); Kotlin/Gradle (`android/`); testes em `tests/`; empacotamento PyInstaller/Inno Setup; CI em `.github/workflows/ci.yml`. Node v26.14.0, npm 11.21.3 e Git 2.56.1.windows.2 conferidos localmente. CI usa Node 22. JDK 17 é o requisito documentado do Android; versão instalada não foi confirmada nesta revisão. Build/testes em `AGENTS.md` e `docs/DEVELOPMENT.md`; não há lint configurado.

| Capacidade | Origem / versão | Local | Uso |
|---|---|---|---|
| `handoff`, `retomar` | Projeto; versão pelo Git | `.claude/skills/` → `.agents/skills/` | Ambos |
| Validadores PS/Python e sincronização | Projeto; versão pelo Git | `scripts/handoff-check.ps1`, `handoff-check.py`, `sync-agents.ps1` | Ambos |
| Hook `Stop` | Configuração do projeto | `.claude/settings.json` | Claude Code |

As skills em `skills/` pertencem ao aplicativo ULTRON, não aos assistentes de desenvolvimento:

`conexao-direta-aparelhos`, `conversa-natural`, `delegate-skills`, `document-to-action-items`, `grounded-citations`, `humanizer`, `learned`, `mantes-revisao-defensiva`, `meeting-action-items`, `planning-with-files`, `rtk-terminal`, `skill-retrieval`, `weekly-review-planning`.

## Claude Code

CLI `claude` fora do PATH; versão e comportamento da importação não testados no CLI. `~/.claude/` ausente: nenhum plugin, skill, hook ou comando de usuário encontrado. No projeto, há somente as duas skills e o hook Stop; não há `.claude/agents/` nem `.claude/commands/`.

O hook chama `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/handoff-check.ps1 -Lembrete`. Ele emite JSON com `systemMessage` e exit 0 ao detectar erros, avisos ou arquivos mais recentes que o HANDOFF. É um lembrete: não escreve contexto e não bloqueia a saída. Invocação manual e saída JSON testadas; o disparo pelo Claude Code segue pendente. Não há hook SessionEnd configurado.

## Codex: configuração e capacidades

CLI confirmado: `codex-cli 0.174.0-alpha.17`. Configuração pessoal em `%USERPROFILE%/.codex/config.toml`: modelo `gpt-6.1-sol`, esforço `high`, Windows sandbox `elevated`, projeto `trusted`. São valores do arquivo local; o modelo e as permissões efetivos de uma sessão podem ser diferentes. Nenhuma configuração pessoal foi alterada.

`~/.codex/skills/.system/` contém: `create-statusline`, `imagegen`, `openai-docs`, `review-agent`, `skill-creator`, `skill-installer`.
`~/.agents/skills/`, `~/.codex/agents/`, `~/.codex/commands/`, `~/.codex/AGENTS.md` e `.codex/` do projeto ausentes. Não há subagentes persistentes do projeto; nenhum subagente foi criado nesta tarefa. O `notify` pessoal aponta para `codex-computer-use.exe`, sem configuração de handoff verificada. As skills e a regra de encerramento em `AGENTS.md` são o procedimento do Codex.

### Plugins locais e skills por pacote

Origem/local de cada linha: `%USERPROFILE%/.codex/plugins/cache/<marketplace>/<pacote>/<versão>/`; skills sob `skills/`. Todos os pacotes desta tabela são do Codex. “TOML ativo” significa `enabled = true` na configuração pessoal; “cache” indica somente arquivos locais. A disponibilidade desta sessão também é fornecida pelo aplicativo e pode exceder o TOML; cache não comprova instalação ativa nem conexão de conta.

| Marketplace / pacote | Versões locais | Estado | Finalidade | Skills locais |
|---|---|---|---|---|
| openai-bundled / `browser` | 26.1201.41126 | TOML ativo | Navegação assistida | Nenhuma encontrada em skills/*/SKILL.md |
| openai-bundled / `chrome` | 26.1123.101703, 26.1201.41126 | TOML ativo | Integração com Chrome | Nenhuma encontrada em skills/*/SKILL.md |
| openai-bundled / `codex-app-tools` | 26.1123.101703, 26.1201.41126 | TOML ativo | Gerenciar chats e revisões no Codex | `desktop-review` |
| openai-bundled / `computer-use` | 26.1201.41126 | TOML ativo | Controle de aplicativos Windows | `computer-use` |
| openai-bundled / `unified-computer-use` | 26.1201.41126 | TOML ativo | Automação de interfaces | Nenhuma encontrada em skills/*/SKILL.md |
| openai-bundled / `visualize` | 1.0.130 | TOML ativo | Visualizações interativas | `visualize` |
| openai-curated-remote / `ads-manager` | 0.1.45 | cache | Campanhas e análises de anúncios | `ads-manager-account-admin`, `ads-manager-actionable-review`, `ads-manager-ad-creation`, `ads-manager-business-agent-setup`, `ads-manager-delivery-recovery`, `ads-manager-entity-management`, `ads-manager-feed-setup`, `ads-manager-help`, `ads-manager-insights`, `ads-manager-onboarding`, `ads-manager-review`, `ads-manager-setup`, `ads-manager-start-agent`, `ads-manager-starter-campaign`, `draft-business-agent` |
| openai-curated-remote / `app-69ef18c674308191a2f952431f91ea61` | 1.0.0 | cache | Pacote por ID; finalidade não confirmada | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `app-6a057d268ebc81919918d37eec718425` | 2.0.3 | cache | Pacote por ID; finalidade não confirmada | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `canva` | 17.0.5 | cache | Designs editáveis | `canva-apply-brand`, `canva-instagram-post`, `canva-social-media-campaign`, `canva-thumbnail-maker` |
| openai-curated-remote / `caveman` | 2.7.0 | cache | Investigação, implementação e revisão com escopo reduzido | `cavecrew`, `caveman`, `caveman-commit`, `caveman-compress`, `caveman-discover`, `caveman-evidence-review`, `caveman-explore`, `caveman-help`, `caveman-learn`, `caveman-manage`, `caveman-optimize`, `caveman-review`, `caveman-setup`, `caveman-stats`, `investigate-first`, `lean-build`, `migration`, `safe-refactor`, `surgical-patch`, `verify-and-stop` |
| openai-curated-remote / `cloud-environment` | 0.2.6 | cache | Ambiente remoto de desenvolvimento | `cloud-desktop`, `cloud-environment-runtime` |
| openai-curated-remote / `engineering-suite-grill-me` | 2.0.0 | cache | Entrevistas e modelagem de domínio | `domain-modeling`, `entry-grill-me`, `grill-me`, `grill-with-docs`, `grilling`, `idea-refine`, `interview-me`, `loop-me` |
| openai-curated-remote / `engineering-suite-handoff` | 2.0.0 | cache | Contexto e escrita para agentes | `claude-handoff`, `context-engineering`, `entry-handoff`, `handoff`, `writing-for-agents` |
| openai-curated-remote / `engineering-suite-ponytail` | 2.0.0 | cache | Simplificação e revisão de arquitetura | `code-simplification`, `entry-ponytail`, `ponytail`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help`, `ponytail-review` |
| openai-curated-remote / `github` | 0.1.13-77c10e110b37 | cache | Repositórios, issues, PRs e CI | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `gmail` | 0.1.10 | cache | Integração com e-mail | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `google-calendar` | 1.2.7 | cache | Agenda | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `google-contacts` | 1.0.0 | cache | Contatos | Nenhuma encontrada em skills/*/SKILL.md |
| openai-curated-remote / `google-drive` | 0.1.32 | cache | Arquivos, Docs, Sheets e Slides | `google-docs`, `google-drive`, `google-drive-comments`, `google-sheets`, `google-slides` |
| openai-curated-remote / `mattpocock-skills` | 1.2.3 | cache | Fluxos de engenharia de software | `ask-matt`, `claude-handoff`, `code-review`, `codebase-design`, `diagnosing-bugs`, `domain-modeling`, `git-guardrails-claude-code`, `grill-me`, `grill-with-docs`, `grilling`, `handoff`, `implement`, `improve-codebase-architecture`, `loop-me`, `migrate-to-shoehorn`, `prototype`, `research`, `resolving-merge-conflicts`, `scaffold-exercises`, `setup-matt-pocock-skills`, `setup-pre-commit`, `setup-ts-deep-modules`, `tdd`, `teach`, `to-questionnaire`, `to-spec`, `to-tickets`, `triage`, `wait-what`, `wayfinder`, `wizard`, `writing-beats`, `writing-for-agents`, `writing-fragments`, `writing-shape` |
| openai-curated-remote / `notion` | 3.0.9 | cache | Documentação e organização | `notion-build-my-engineering-wiki`, `notion-create-my-team-handbook`, `notion-database-designer`, `notion-knowledge-capture`, `notion-meeting-prep`, `notion-organize-my-semester`, `notion-plan-marketing-campaigns`, `notion-research-documentation`, `notion-set-up-my-project`, `notion-setup`, `notion-spec-to-implementation`, `notion-weekly-project-digest` |
| openai-curated-remote / `openai-developers` | 1.3.16 | cache | Integrações com APIs OpenAI | `agents`, `devday-guide`, `openai-api-migration`, `openai-api-troubleshooting`, `openai-computer-use`, `openai-platform-api-key`, `setup` |
| openai-curated-remote / `openai-templates` | 0.1.1 | cache | Modelos para projetos OpenAI | `artifact-template-analytics-dashboard`, `artifact-template-business-review`, `artifact-template-design-report`, `artifact-template-experiment-analysis`, `artifact-template-financial-budget`, `artifact-template-investment-committee-memo`, `artifact-template-legal-memorandum`, `artifact-template-market-trends-report`, `artifact-template-minimal-letterhead`, `artifact-template-operating-calendar`, `artifact-template-operating-review`, `artifact-template-project-kickoff`, `artifact-template-project-tracker`, `artifact-template-sales-pipeline`, `artifact-template-simple-dark-mode`, `artifact-template-simple-light-mode`, `artifact-template-strategy-memorandum`, `artifact-template-system-design`, `artifact-template-team-alignment`, `artifact-template-three-statement-forecast` |
| openai-curated-remote / `pages` | 0.1.47 | cache | Documentos e espaços compartilhados | `maintain-space`, `manage-schedules`, `organize-space`, `page-comments`, `write-page` |
| openai-curated-remote / `plugin-management` | 0.1.0 | cache | Descoberta e gerenciamento de plugins | `plugin-management` |
| openai-curated-remote / `sites` | 1.2.6-followup | cache | Criação e publicação de sites | `sites`, `sites-remix` |
| openai-curated-remote / `superpowers` | 7.0.1 | cache | Planejamento, depuração e verificação | `brainstorming`, `diagnosing-superpowers`, `dispatching-parallel-agents`, `executing-plans`, `finishing-a-development-branch`, `receiving-code-review`, `requesting-code-review`, `subagent-driven-development`, `systematic-debugging`, `test-driven-development`, `using-git-worktrees`, `using-superpowers`, `verification-before-completion`, `writing-plans`, `writing-skills` |
| openai-curated-remote / `vercel` | 0.54.1 | cache | Desenvolvimento e publicação na Vercel | `access-protected-vercel-deployment`, `ai-gateway`, `ai-sdk`, `auth`, `bootstrap`, `build-agents`, `cdn-caching`, `chat-sdk`, `create-a-backend`, `custom-metrics`, `deployments-cicd`, `domains`, `env-vars`, `eve`, `flags-sdk`, `is-agentic`, `knowledge-update`, `marketplace`, `microfrontends`, `queues`, `react-best-practices`, `routing-middleware`, `runtime-cache`, `vercel-agent`, `vercel-cli`, `vercel-connect`, `vercel-firewall`, `vercel-functions`, `vercel-sandbox`, `vercel-services`, `vercel-storage`, `verification`, `workflow` |
| openai-curated-remote / `video-tool` | 0.3.5 | cache | Análise de vídeos | `video-understanding` |
| openai-curated-remote / `visualize` | 1.0.131 | cache | Visualizações interativas | `visualize` |
| openai-curated-remote / `work-pets` | 0.1.6 | cache | Companheiros animados | `create-pet`, `pets`, `update-pet` |
| openai-primary-runtime / `documents` | 26.1209.12334 | TOML ativo | Documentos Word | `documents` |
| openai-primary-runtime / `pdf` | 26.1209.12334 | TOML ativo | Leitura, criação e inspeção de PDFs | `pdf` |
| openai-primary-runtime / `presentations` | 26.1209.12334 | TOML ativo | Apresentações | `Presentations` |
| openai-primary-runtime / `spreadsheets` | 26.1209.12334 | TOML ativo | Planilhas e análise tabular | `Spreadsheets`, `excel-live-control` |
| openai-primary-runtime / `template-creator` | 26.1209.12334 | TOML ativo | Modelos reutilizáveis de artefatos | `template-creator` |

As ferramentas desta sessão incluem serviços de documentos, GitHub, Context7, navegador/computador, inventário de plugins e outros conectores. A existência da ferramenta não confirma acesso a uma conta externa. Nesta tarefa foram usados shell/Git/Python/PowerShell, edição de arquivos, resumo do Codex e consulta ao catálogo de plugins; skills `retomar`, `handoff`, `writing-for-agents`, `using-superpowers`, `brainstorming`, `systematic-debugging`, `test-driven-development`, `verification-before-completion` e `plugin-management` foram consultadas. Nenhuma mensagem externa foi enviada.

## MCPs e configuração compartilhada

Não há `.mcp.json` no projeto. Único MCP explicitamente declarado no TOML pessoal: `node_repl`, executável `node_repl.exe` do runtime Codex; nenhum servidor novo foi configurado. Shell e Git bastam para esta colaboração. O gerenciador MCP do próprio ULTRON é separado do ambiente dos assistentes.

Se uma tarefa futura exigir um MCP compartilhado, registre o mesmo servidor (comando/argumentos ou URL) em `mcpServers.<nome>` no `.mcp.json` do Claude e em `[mcp_servers.<nome>]` no TOML do Codex. Use variáveis de ambiente ou cofre para credenciais; revise a configuração vigente antes de ativar. `docs/CODEX_ECONOMY.md` contém a sugestão existente de MCP de documentação OpenAI, sem aplicação nesta revisão.

## Sugestões de skills e plugins

Não é necessário instalar nada para alternar entre os agentes. Capacidades adicionais já disponíveis para usar sob demanda:

| Sugestão | Benefício | Custo / risco |
|---|---|---|
| `caveman:investigate-first` / `surgical-patch` | Investigar defeitos e limitar o diff | Exige seleção de escopo; não substitui o checklist do projeto |
| `superpowers:verification-before-completion` | Exigir prova recente antes de declarar sucesso | Comandos e tempo adicionais; aplicar ao escopo autorizado |
| GitHub para PRs e CI | Consultar evidências remotas sem copiar contexto manualmente | Exige conexão e acesso ao repositório; publicação segue a autorização do usuário |

Uma consulta ao catálogo por “Codex Security” não retornou correspondência exata; nenhuma disponibilidade, instalação ou recomendação desse plugin foi presumida. Nenhum plugin/skill extra foi instalado.

## Pendências e limites

- Testar o disparo automático do hook no Claude Code real, após confirmar sua instalação e versão.
- Hook Git `pre-commit` é opcional e não foi instalado; requer aprovação específica. Hoje não há hook Git ativo nem `core.hooksPath` personalizado.
- Preservar mudanças preexistentes de `docs/ANDROID-APK.md` e do manifesto native-host. Commit/instalação/exclusão de arquivos do usuário continuam dependendo de autorização.
- As versões, o cache e os conectores variam por máquina. Atualize este inventário ao mudar capacidades; mantenha credenciais fora do contexto.
