# HANDOFF - estado atual

- **Data/hora:** 2026-12-15 12:22
- **Agente:** Codex
- **Dono da tarefa agora:** ninguém
- **Branch / commit:** main / base remota 256f1af, HEAD local b89d62d

## Objetivo da tarefa
Separar as ferramentas de diário e memória conforme o plano de refatoração do backend.

## Estado atual
- Feito. Sete ferramentas delegam a implementação ao novo módulo. elo_tools.py passou de 10.535 para 10.388 linhas.
- O lote anterior separou agenda, documentos, imagens, mapas e integrações.
- Pendente. Conferir a CI e o histórico Git local antes de continuar a refatoração.

## Arquivos alterados
- elo_diary_tools.py contém as operações de memória e diário. elo_tools.py mantém as assinaturas, os decoradores e os callbacks do HUD.
- tests/test_tool_modules.py verifica as assinaturas, os dois aliases da gaveta, as notificações de exclusão e a compactação sem credenciais.
- docs/HANDOFF.md e docs/CHANGELOG_AGENTES.md registram o lote.

## Comandos rodados e resultado
- unittest discover com ELO_DATA_DIR temporário. Python com 817 testes, quatro ignorados e zero falhas. Node serial com 290 aprovados.
- Ruff E9, F811 e F821 passou nos três arquivos Python. Sem alteração de frontend ou Android.

## Decisões e hipóteses
A interface pública permanece no registro central. Os callbacks são passados na chamada para respeitar o HUD ativo. As operações continuam usando elo_memory e elo_diary para preservar a persona e os caminhos configurados.

## O que foi tentado e NÃO funcionou
O ambiente restringe a escrita em .git. A publicação usa a integração GitHub e a verificação da árvore por hash.

## Riscos e pontos de atenção
O histórico local está atrasado e pode mostrar alterações já publicadas. Preservar o manifesto do navegador, Ultron/ e os arquivos temporários. Não incluir dados de execução nos commits.

## PRÓXIMA AÇÃO
Conferir a CI e mapear os contratos de rotas HTTP, sessão Live e eventos do HUD antes de dividir ws_server.py.

## Perguntas em aberto
Nenhuma.
