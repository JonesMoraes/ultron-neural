# Plano de refatoração do backend

## Medição inicial

Contagem por AST em 2026-12-02, considerando linhas físicas e funções/métodos definidos no módulo:

| Módulo | Linhas | Funções e métodos | Observação |
|---|---:|---:|---|
| `elo_tools.py` antes desta extração | 13.638 | 335 | Registro central e muitas dependências indiretas; vários testes fazem patch em `elo_tools.<nome>`. |
| `elo_tools.py` após extração de esportes | 13.603 | 336 | O wrapper público continua no módulo legado e injeta os pontos de extensão usados pelos testes. |
| `elo_sports_tool.py` | 72 | 1 | Adaptador de placares com dependências injetáveis; coberto por testes do domínio esportivo. |
| `ws_server.py` | 5.416 | 230 | WebSocket, API local, callbacks de HUD e estado compartilhado. |

## Estratégia

Não mover blocos grandes de uma vez. Cada extração deve preservar os símbolos usados por `TOOL_REGISTRY`, `get_all_tools()` e os caminhos de patch já usados pelos testes. `ws_server.py` mantém seus entrypoints públicos durante as etapas.

### Entregas por domínio em 15 de dezembro de 2026

| Domínio | Implementação | Contrato preservado |
|---|---|---|
| Esportes | `elo_sports_tool.py` | Placar no registro central |
| Clima e pesquisa | `elo_search_tools.py`, `weather_agent.py` e `met_weather.py` | Adaptador de previsão e projeção no HUD |
| Música | `elo_media_tools.py` e `elo_music.py` | Transporte, volume e eventos do player |
| Diário e memória | `elo_diary_tools.py` | Persona, aliases da gaveta e compactação |
| MCP e navegador | `elo_mcp_tools.py`, `mcp_hud.py`, `mcp_runtime.py` e `elo_browser_tools.py` | Permissões centrais, encerramento do runtime e contexto da tarefa |
| Servidor | `ws_http_routes.py`, `ws_sessions.py` e `ws_hud.py` | Rotas, sessões Live e entrega de eventos por persona |

Outros módulos extraídos tratam arquivos, janelas, comandos, agenda, documentos, imagens, mapas e integrações. O registro permanece em `elo_tools.py`. Os pontos de entrada HTTP e WebSocket continuam em `ws_server.py`.

### Verificação final

- `elo_tools.py` ficou com 10.262 linhas. A medição inicial de 13.638 é histórica.
- `ws_server.py` passou de 5.779 linhas no início da divisão do servidor para 5.122. A medição de 2 de dezembro antecede mudanças intermediárias.
- A contagem indica redistribuição de código. Não mede latência ou consumo de memória.
- Python unittest discover em ambiente temporário com busca externa desativada e conexões Python limitadas a loopback. Dos 829 testes, 825 passaram e quatro foram ignorados. Node serial com 290 aprovados.
- A CI anterior parou após a inicialização do daemon Linux. O teste agora aciona SIGTERM no loop ativo e limita a espera a cinco segundos. A validação Linux cabe à CI do novo commit.

## Critério de entrada de cada PR

- Inventariar imports, símbolos exportados, callbacks e `patch("elo_tools.…")` relacionados.
- Extrair um domínio por vez e reexportar no módulo legado enquanto houver consumidores.
- Adicionar um teste de compatibilidade para cada nome público movido.
- Rodar os testes focados e a suíte completa no CI antes de remover qualquer alias.
