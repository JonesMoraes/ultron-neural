# Importação de chaves e chat multi provedores — Plano de implementação

> **For agentes de execução:** SUBSKILL OBRIGATÓRIA: usar `superpowers:subagent-driven-development` (recomendado) ou `superpowers:executing-plans` para implementar tarefa por tarefa. Cada passo usa caixas de seleção (`- [x]`).

**Objetivo:** Importar chaves Gemini, OpenAI e Anthropic de um JSON para o cofre DPAPI e permitir escolher esses provedores no chat de texto, preservando o histórico por persona.

**Arquitetura:** Manter o banco Gemini e a rota Live atuais. Migrar chaves externas legadas para bancos cifrados por provedor, adicionar importação atômica e completar o cliente OpenAI/Anthropic com histórico recente. A central de configurações selecionará provedor/modelo, importará JSON e gerenciará as chaves mascaradas.

**Stack:** Python 3.12, `secret_store.py`/DPAPI, `requests`, servidor HTTP local existente, TypeScript, HTML/CSS, Node `--test`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-02-multi-provider-chat-design.md`

## Restrições globais

- Arquivo JSON limitado a 1 MiB e banco limitado a 50 chaves por provedor.
- Valores secretos permanecem somente em `secret_store.py`; endpoints públicos retornam apenas IDs, rótulos, máscaras, status e datas.
- Provedores suportados: `gemini`, `openai`, `anthropic`; Gemini continua padrão.
- Gemini mantém voz ao vivo, anexos e ferramentas; OpenAI/Anthropic atendem somente mensagens de texto, sem ferramentas.
- Manter até 14 turnos recentes na memória separada da persona ativa.
- Não gravar chaves em `config.json`, logs, mensagens de erro, HTML ou bundle.
- Alteração em `frontend/` exige `cd frontend && npm run build`.
- Após as alterações, executar a suíte Python e `node --test tests/*.test.mjs`.

## Pontos de revisão

1. JSON com objeto raiz, provedor desconhecido, chave malformada ou excesso de limite não altera parcialmente o cofre. Teste da Task 1.
2. Reimportação e importação de chaves já existentes não duplica nem troca a chave ativa. Teste da Task 1.
3. Configurações legadas OpenAI/Anthropic migram sem expor nem perder chaves. Testes da Task 1.
4. Histórico contém somente as mensagens anteriores da persona ativa, sem duplicar o turno atual. Testes da Task 2.
5. Upload inválido, nomes/rótulos maliciosos e respostas de erro não expõem valores da chave. Testes das Tasks 1 e 3.

---

### Task 1: Bancos externos seguros e importação atômica

**Arquivos:**
- Modificar `elo_config.py` para migrar e operar `secret['provider_api_keys']` para OpenAI/Anthropic; preservar `secret['api_keys']` como banco Gemini existente.
- Modificar `elo_reasoning.py` apenas onde necessário para `public_settings()` expor bancos mascarados, IDs ativos e `has_key`, sem valores brutos.
- Modificar `ws_server.py` para `POST /api/config/provider-keys/import`.
- Testar em `tests/test_api_key_bank.py` e criar `tests/test_provider_key_bank.py`.

**Interfaces:**
- Produzir `elo_config.import_provider_api_keys(payload: dict) -> dict`, que valida o mapa `providers`, migra a chave legada antes de importar, ignora duplicatas, preserva seleção e grava tudo uma vez.
- Cada entrada normalizada contém `id`, `label`, `key`, `status='untested'`, `last_checked_at=''`; cada banco externo guarda `keys` e `active_id` no cofre.
- O resumo público usa `{total, available, active_id, keys:[{id,label,masked,active,status,last_checked_at}]}`.
- Produzir handler que retorna `{ok, added, duplicates, config}`; erros retornam mensagem sem o corpo, chave ou causa bruta.

- [x] **Passo 1: Escrever testes falhando para validação, deduplicação e atomicidade**
  - `test_import_provider_keys_adds_three_providers_without_returning_secrets`
  - `test_import_deduplicates_existing_keys_and_preserves_active_entries`
  - `test_import_rejects_unknown_provider_without_writing_any_key`
  - `test_import_rejects_invalid_key_or_over_limit_without_partial_write`
  - `test_legacy_reasoning_key_migrates_to_provider_bank_and_is_masked`
- [x] **Passo 2: Rodar `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_provider_key_bank.py` e confirmar falhas esperadas**
- [x] **Passo 3: Implementar normalização/migração e a operação atômica em `elo_config.py`**
  - Aceitar apenas `providers` com listas de strings ou objetos `{key|api_key,label?}`.
  - Permitir somente `gemini`, `openai`, `anthropic`; limitar cada chave a 1000 caracteres sem espaço, rótulo a 80 caracteres e cada banco a 50 entradas.
  - Não sobrescrever chave ativa; no banco vazio, ativar a primeira chave importada.
  - Mutar uma cópia profunda do cofre e gravar uma vez para todos os provedores, preservando atomicidade e a chave ativa Gemini.
- [x] **Passo 4: Implementar `POST /api/config/provider-keys/import` com limite de corpo e falha sanitizada**
  - Impor limite de 1 MiB antes de ler/parsing do JSON; chamar somente `import_provider_api_keys` após validação de objeto.
- [x] **Passo 5: Rodar `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_provider_key_bank.py` e `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_api_key_bank.py`**

### Task 2: Seleção de provedor, modelos e conversa com histórico

**Arquivos:**
- Modificar `elo_reasoning.py` para OpenAI em `PROVIDERS`, `_MODEL_ENDPOINTS`, cabeçalhos, corpo, parse de resposta e validação/listagem de modelos.
- Modificar `elo_config.py`/`elo_reasoning.py` para ações externas de ativar/remover/testar chave por provedor, mantendo os modelos editáveis e configuração `chat_provider` existente.
- Modificar `ws_server.py` para ações do banco externo e para montar/registrar histórico no dispatch de `/api/chat`.
- Testar em `tests/test_reasoning_key.py`, criar `tests/test_provider_chat.py` e ampliar testes HTTP existentes.

**Interfaces:**
- `elo_reasoning.chat_reply(provider: str, config: dict, text: str, persona: str, history: list[dict[str,str]]) -> str` recebe `user`/`assistant` e sempre monta a mensagem de sistema da persona antes do histórico.
- `elo_config.activate_provider_api_key(provider: str, key_id: str) -> dict` e `remove_provider_api_key(provider: str, key_id: str) -> dict` alteram somente o provedor indicado.
- `/api/config/provider-keys/{activate,remove,test}` recebe `{provider,id}`; teste reutiliza o catálogo existente e não retorna a chave.
- A rota de chat lê até 14 turnos anteriores via `elo_memory.get_current_session_turns()` em `elo_memory.persona_scope(persona)`, chama `chat_reply` e grava usuário/resposta após sucesso. Gemini continua usando o fluxo existente.

- [x] **Passo 1: Escrever testes falhando para protocolo OpenAI e histórico**
  - `test_openai_chat_uses_chat_completions_auth_model_and_message_order`
  - `test_anthropic_chat_keeps_system_prompt_out_of_messages`
  - `test_chat_history_is_limited_to_fourteen_previous_turns`
  - `test_chat_records_external_turns_in_selected_persona_only_after_success`
  - `test_openai_model_test_rejects_invalid_key_and_returns_sanitized_catalog`
- [x] **Passo 2: Rodar `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_provider_chat.py` e `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_reasoning_key.py`; confirmar falhas esperadas**
- [x] **Passo 3: Adicionar OpenAI a `elo_reasoning.PROVIDERS` e `_MODEL_ENDPOINTS`**
  - Endpoint de chat `https://api.openai.com/v1/chat/completions`; autenticação Bearer; endpoint de modelos `https://api.openai.com/v1/models`.
  - Manter Anthropic no endpoint Messages e extrair só blocos de texto.
  - Garantir que resposta HTTP, exceção e catálogo nunca serializem a chave.
- [x] **Passo 4: Implementar ativar/remover/testar por provedor, sem failover entre provedores**
- [x] **Passo 5: Implementar conversão de histórico de persona e gravação de turnos externos em `/api/chat`**
  - Não enviar anexos para OpenAI/Anthropic; retornar erro claro orientando selecionar Gemini.
  - Não usar provedor externo quando `live_active` roteou mensagem a uma sessão Live ativa.
- [x] **Passo 6: Rodar `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_provider_chat.py`, `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_reasoning_key.py` e `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_api_key_bank.py`**

### Task 3: Central de Configurações e importador JSON

**Arquivos:**
- Modificar `frontend/index.html` para seletor do provedor, controles de modelo/chaves e botão/input JSON.
- Modificar `frontend/src/settings.ts` para renderizar resumos públicos, importar JSON, selecionar chave/provedor e acionar activate/test/remove.
- Modificar `frontend/src/settings.css` para apresentar controles e resultados sem tornar o painel mais pesado.
- Ampliar `tests/frontend-settings.test.mjs`.

**Interfaces:**
- `EloConfig.reasoning.chat_provider` representa `gemini|openai|anthropic`; `reasoning.<provider>` publica modelo, `has_key`, `key_bank` e estado do banco, nunca o segredo.
- O JSON escolhido é validado no cliente contra `providers` e `.json`, enviado a `POST /api/config/provider-keys/import` e imediatamente removido do input.
- A seleção de provedor e modelo é persistida em `POST /api/config`; a chave ativa é persistida pelas rotas de ação do banco.

- [x] **Passo 1: Escrever testes frontend falhando para importação, resposta segura e seleção de provedor**
  - `provider JSON import reports added and duplicate counts`
  - `invalid provider JSON does not send a request or display raw keys`
  - `settings loads and saves selected provider and model without serializing secrets`
  - `provider key cards render masked values and activate/test/remove actions`
- [x] **Passo 2: Rodar `node --test tests/frontend-settings.test.mjs` e confirmar falhas esperadas**
- [x] **Passo 3: Implementar o HTML e os controles TypeScript usando `textContent` e validação do backend como autoridade**
  - Ler JSON como até 1 MiB; mostrar totais adicionados/duplicados; limpar input e objeto parseado após resposta.
  - Expor anexos/Gemini com comportamento atual; se provedor externo está ativo e há anexo, bloquear antes de enviar e explicar a escolha.
- [x] **Passo 4: Adicionar estilos compactos para importação e bancos por provedor**
- [x] **Passo 5: Rodar `& 'C:\Program Files\nodejs\node.exe' --test tests/frontend-settings.test.mjs` e `cd frontend && npm run build`**

### Task 4: Verificação integrada e guia do formato

**Arquivos:**
- Criar `docs/IMPORTAR-CHAVES-API.md` com exemplo JSON, fluxo e limites.
- Conferir bundle em `frontend/dist/` gerado pela Task 3.

- [x] **Passo 1: Documentar o formato canônico e os limites usando somente chaves fictícias**
- [x] **Passo 2: Rodar `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`**
- [x] **Passo 3: Rodar `& 'C:\Program Files\nodejs\node.exe' --test tests/*.test.mjs`**
- [x] **Passo 4: Rodar `git diff --check` e conferir que `config.json`, bundle e logs não contêm chaves de teste**

## Autorrevisão

- Cada critério de aceitação tem cobertura em Task 1, 2 ou 3; formato JSON e requisitos de segurança também recebem guia na Task 4.
- Migração preserva `reasoning.<provider>.key`; Gemini mantém `api_keys`, sua seleção e caminhos Live.
- A ordem evita expor segredos no `get_config()`; resumo público é mascarado antes de chegar à UI.
- Testes do backend precedem implementação; a UI não é compilada antes dos testes de settings falharem.
- O plano preserva o caminho de ferramentas/anexos/voz Gemini e limita providers externos a texto conforme spec.
