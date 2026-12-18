# Índice da documentação

Organização atual de `docs/`. Os documentos de handoff ficam na raiz desta pasta porque scripts e testes dependem desses caminhos.

Para o mapa de pastas e dos módulos Python, veja `ESTRUTURA.md`.

## Raiz de `docs/` (caminhos fixos)

| Documento | Para que serve |
|---|---|
| `HANDOFF.md` | Estado atual do trabalho. Leia primeiro. |
| `HANDOFF_ARQUIVO.md` | Histórico antigo do handoff. |
| `CHANGELOG_AGENTES.md` | Registro de mudanças feitas por agentes. |
| `DECISOES.md` | Decisões de projeto. |
| `CAPACIDADES.md` | Capacidades do produto. |
| `ARCHITECTURE.md`, `DEVELOPMENT.md` | Arquitetura e guia de desenvolvimento. |
| `PROMPT_TEMPLATE.md`, `CODEX_ECONOMY.md` | Apoio a agentes. |
| `operacao/RECUPERACAO.md` | Recuperação do ambiente e build. |
| `REQUISITOS_MINIMOS_SISTEMA.md` | Requisitos mínimos. |
| `guias/RECONHECIMENTO-FACIAL.md` | Reconhecimento facial. |
| `ANDROID-APK.md` | App Android. |

## Subpastas

- `arquitetura/`: `FASE-2.md`, `PARITY-GAP.md`, `PLANO-REFATORACAO.md`.
- `guias/`: clima, MCP, navegador, importação de chaves, biblioteca de fotos, conexão ao Codex e ambiente Android.
- `operacao/`: acesso remoto, agente 24h, daemon 24h e atualizações.
- `historico/`: conferências e registros datados.
- `referencia-oficial/`: cópias da documentação original (não alterar).
- `superpowers/`: planos e especificações de trabalho.

## Regra para novos documentos

Antes de mover um documento, procure referências a ele em código, testes, scripts, CI e instalador (`git grep -F "NOME.md"`).
