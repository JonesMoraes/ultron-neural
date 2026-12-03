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

### Ordem sugerida

1. **Clima** — mapear callbacks e acesso a configuração antes de separar `weather_agent.py`, `met_weather.py` e o adaptador registrado em `elo_tools.py`.
3. **Música** — manter chamadas de transporte e HUD em interfaces injetáveis; `elo_music.py` já contém boa parte do domínio.
4. **Diário e memória** — preservar persona, caminhos comerciais e comportamento de compactação.
5. **MCP e navegador** — manter políticas de permissão, ciclo de processo e compatibilidade dos nomes de ferramentas.
6. **`ws_server.py`** — dividir só depois de criar contratos explícitos para rotas HTTP, sessão Live e broadcast de eventos holográficos.

## Critério de entrada de cada PR

- Inventariar imports, símbolos exportados, callbacks e `patch("elo_tools.…")` relacionados.
- Extrair um domínio por vez e reexportar no módulo legado enquanto houver consumidores.
- Adicionar um teste de compatibilidade para cada nome público movido.
- Rodar os testes focados e a suíte completa no CI antes de remover qualquer alias.

O primeiro adaptador de domínio extraído foi o de placares: `elo_tools.get_sports_scoreboard` continua como API pública e encaminha as dependências atuais para `elo_sports_tool.py`. O próximo PR pode avançar para clima usando o mesmo padrão de dependências injetáveis. `ws_server.py` permanece sem extração porque sessão Live, rotas e estado compartilhado ainda precisam de contratos separados.
