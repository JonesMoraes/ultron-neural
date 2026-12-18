# Desenvolvimento e verificação do ULTRON Neural

## 4. Receitas Passo a Passo para a IA Criar Novas Funcionalidades

### Receita A: Como Adicionar uma Nova Ferramenta (Tool) para o Elo Usar por Voz ou Texto

1. **Crie a função tipada e com docstring clara em [`elo_tools.py`](../elo_tools.py):**
   - O SDK `google-genai` lê a assinatura de tipos Python (`str`, `int`, `bool`, `float`) e a docstring da função para ensinar ao Gemini quando e como chamá-la.
   ```python
   @_tool_hook
   def minha_nova_ferramenta(consulta: str, limite: int = 5) -> str:
       """Descreva claramente para o Gemini o que esta ferramenta faz e quando usá-la.

       Args:
           consulta: O termo ou comando que o usuário pediu.
           limite: Quantidade máxima de itens para retornar.
       """
       # Sua lógica aqui
       return f"Resultado processado para {consulta} (limite={limite})."
   ```
2. **Registre a função no dicionário `TOOL_REGISTRY` no final de [`elo_tools.py`](../elo_tools.py):**
   ```python
   TOOL_REGISTRY["minha_nova_ferramenta"] = minha_nova_ferramenta
   ```
3. **Defina a permissão em [`tool_policy.py`](../tool_policy.py):**
   - Se a ferramenta for segura e não acessar arquivos privados nem comandos de sistema (ex.: cálculo, relógio, humor, HUD visual), adicione o nome dela ao conjunto `SAFE_LOCAL` em `tool_policy.py`.
   - Caso contrário, coloque o nome no conjunto correspondente do dicionário `GROUPS`: `GROUPS['internet']` para internet externa e `GROUPS['files']` para arquivos locais (os demais grupos são `terminal`, `computer`, `browser` e `media`). Nomes que começam com `browser_` ou `computer_` já entram automaticamente nos grupos `browser` e `computer`.
   - Cada nome deve estar em **um único** conjunto (`SAFE_LOCAL` ou um grupo de `GROUPS`). A política é *fail-closed*: ferramenta fora de todos eles é bloqueada com `ferramenta não autorizada nesta edição`.
   - A política decide pelo **nome chamado**. Se você registrar um alias em `TOOL_REGISTRY` (ex.: `navigate_diary` e `open_diary_drawer`, que apontam para `toggle_diary_drawer`), o alias também precisa estar no conjunto de permissão.
   - Confira o resultado com `tool_policy.get_capability_catalog()`: cada ferramenta aparece com o grupo e o estado (`available`, `allowed`, `denied` ou `blocked`).

### Receita B: Como Projetar um Novo Card / HUD Holográfico na Tela

1. **No Backend ([`elo_tools.py`](../elo_tools.py) e [`ws_server.py`](../ws_server.py)):**
   - Em `ws_server.py`, a função `_broadcast_event_sync({"type": "meu_novo_hud", "data": {...}})` envia qualquer payload JSON em tempo real para o WebSocket `8767` do frontend.
   - Você pode registrar um callback em `elo_tools.py` (seguindo o padrão de `_on_weather_hud`, `_on_music_hud`, `_on_blackboard_hud`) e conectá-lo em `ws_server.py`.
2. **No Frontend ([`frontend/src/main.ts`](../frontend/src/main.ts) e [`frontend/src/style.css`](../frontend/src/style.css)):**
   - No listener do WebSocket de eventos em `frontend/src/main.ts`, adicione o tratamento para `msg.type === "meu_novo_hud"`.
   - Sempre sanitize textos dinâmicos com `escapeHtml(...)` ou `textContent` para manter a segurança contra XSS (verifique os testes em `tests/js/frontend-*.test.mjs`).
   - Recompile o frontend:
     ```powershell
     cd frontend
     npm run build
     cd ..
     ```

### Receita C: Como Alterar a Personalidade Padrão do Elo ou da Jinx
- Edite [`ULTRON_SOUL.md`](../ULTRON_SOUL.md) (para o Elo) ou [`JINX_SOUL.md`](../JINX_SOUL.md) (para a Jinx).
- Se o usuário já tiver um perfil salvo em `%LOCALAPPDATA%\EloCommercial\ELO_SOUL.md`, ele também pode clicar em **Restaurar Padrão** na aba **SOUL do Agente** do Painel de Controle para carregar o novo arquivo padrão do código-fonte.

---

## 5. Checklist de Verificação Obrigatória Após Qualquer Mudança

Sempre que concluir uma alteração no código-fonte, execute na ordem:

```powershell
# 1. Se alterou arquivos em frontend/, compile o bundle de produção:
cd frontend
npm run build
cd ..

# 2. Rode todos os testes unitários e de integração do Backend Python:
# Inclui testes de chaveamento de personas (test_live_persona_switch.py), telemetria de hardware HUD (test_hardware_telemetry_hud.py) e roteamento de música local (test_music_player_disambiguation.py):
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"

# 3. Rode todos os testes de segurança e interface do Frontend:
node --test tests/js/*.test.mjs

# 4. (Se o usuário pedir para atualizar o executável):
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean ultron.spec
```
