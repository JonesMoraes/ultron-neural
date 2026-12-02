# Importação de chaves e chat multi provedores

## Intenção

Permitir importar chaves Gemini, OpenAI e Anthropic de um único JSON pela Central de Configurações e escolher qual provedor atende o chat de texto. As credenciais continuam no cofre local cifrado; o arquivo é lido no navegador e não é guardado pelo aplicativo.

## Abordagens consideradas

1. **Somente importar e guardar:** menor alteração, mas OpenAI e Anthropic continuariam sem opção de uso no chat. Não atende à escolha do usuário.
2. **Importar e integrar os três provedores ao chat:** selecionado. Reutiliza o cofre DPAPI e o caminho de chat externo existente, completa OpenAI e expõe a configuração na central.

## Objetivos

- Aceitar um arquivo JSON com várias chaves para cada provedor suportado.
- Validar o arquivo inteiro antes de gravar qualquer credencial; chaves repetidas são ignoradas, chaves existentes são preservadas e a importação é atômica.
- Guardar as credenciais somente em `secret_store.py`; a API pública retorna identificadores, rótulos, máscaras e estado, nunca o segredo.
- Permitir selecionar Gemini, OpenAI ou Anthropic para novas mensagens de texto.
- Manter seleção de chave, teste, ativação e remoção por provedor.
- Preservar as chaves Gemini atuais e migrar as chaves externas legadas sem perda.
- Manter Gemini como provedor inicial, incluindo conversa por voz, anexos e ferramentas.

## Fora do escopo nesta etapa

- OpenAI/Anthropic em voz ao vivo, anexos ou chamadas de ferramentas. Esses caminhos dependem de formatos próprios dos provedores; mensagens com anexo continuam direcionadas ao Gemini e o uso por voz permanece Gemini.
- Failover automático entre provedores. A seleção do provedor é explícita; o failover, quando disponível, ocorre somente entre chaves do mesmo provedor.
- Importar provedores arbitrários ou arquivos `.env`.

## Arquivo JSON proposto

```json
{
  "providers": {
    "gemini": [
      { "key": "AIza...", "label": "Gemini principal" }
    ],
    "openai": [
      { "key": "sk-...", "label": "OpenAI" }
    ],
    "anthropic": [
      { "key": "sk-ant-...", "label": "Claude" }
    ]
  }
}
```

`label` é opcional. Também são aceitos `api_key` no lugar de `key` e uma chave como string simples dentro de uma lista. O formato não inclui modelos nem configuração de endpoints. Rótulos e valores são limitados e validados no navegador e novamente no backend.

## Desenho proposto

- Central de Configurações recebe um botão de importação JSON na seção de chaves e controles para selecionar o provedor de chat e sua chave ativa.
- O navegador interpreta o arquivo e envia somente o JSON normalizado ao endpoint local de importação em loopback. O backend valida todos os provedores, chaves, duplicatas e limites antes de uma única gravação cifrada.
- Banco Gemini atual permanece compatível. Os bancos OpenAI e Anthropic passam a aceitar várias chaves, cada uma com ID, rótulo, máscara e estado. APIs de leitura não retornam valores secretos.
- Configuração legada `reasoning.<provider>.key` é migrada para o banco do provedor quando este for lido ou salvo. Modelos salvos e demais opções são preservados.
- O seletor de provedor muda `reasoning.chat_provider`; cada provedor conserva sua chave ativa e modelo. Gemini segue como valor padrão.
- `elo_reasoning` mantém Anthropic e acrescenta OpenAI, incluindo endpoint, cabeçalhos, resposta, listagem/teste de modelos e mensagens de erro sem revelar a chave. Os três provedores respondem texto sem ferramentas.
- A rota `/api/chat` usa o provedor escolhido apenas quando a mensagem é texto. Chamadas Gemini com voz ativa mantêm o roteamento atual.
- O chat externo envia o histórico recente da persona (até 14 turnos) e grava a nova troca na mesma memória separada de Elo/Jinx usada pelo Gemini.
- A importação mostra quantas chaves foram adicionadas e quantas já existiam; JSON inválido ou acima do limite não altera o cofre.

## Limites propostos

- Até 50 chaves por provedor, seguindo o banco Gemini existente.
- Importação limitada a 1 MiB por arquivo.
- Duplicatas são comparadas pelo valor secreto no backend e não são contadas como novas.
- As novas chaves começam como `untested`; a importação não envia credenciais a provedores.
- Com banco vazio, a primeira chave importada daquele provedor fica ativa; com banco existente, chave ativa e provedor selecionado são preservados.

## Arquivos previstos

- `elo_config.py`: normalização/migração e bancos protegidos por provedor.
- `elo_reasoning.py`: cliente OpenAI, testes/modelos e chamadas via chaves ativas.
- `ws_server.py`: importação atômica, ações do banco e seleção do provedor.
- `frontend/index.html`, `frontend/src/settings.ts`, `frontend/src/settings.css`: importador, estado e controles.
- `tests/test_api_key_bank.py`, novos testes de provedores e `tests/frontend-settings.test.mjs`.
- `frontend/dist/`: bundle compilado obrigatório após alterações de frontend.

## Critérios de aceitação

1. Um JSON com chaves dos três provedores importa tudo em uma única operação e mantém a criptografia local.
2. Arquivo inválido, provedor desconhecido, chave malformada ou excesso de limite não grava nenhuma chave.
3. Segredos nunca aparecem na resposta de configuração, mensagens de erro ou logs.
4. O usuário seleciona Gemini, OpenAI ou Anthropic na central; uma mensagem de texto chega ao provedor escolhido.
5. Repetir uma importação não duplica chaves e não muda o provedor/chave ativa atuais.
6. Chaves e configurações atuais do Gemini e configurações legadas OpenAI/Anthropic continuam disponíveis.
7. Selecionar provedor não Gemini não habilita anexos, ferramentas ou voz; a UI e o erro explicam o limite.

## Decisões ainda para aprovação

- Este escopo inicial mantém anexos, ferramentas e voz ao vivo no Gemini.
- Chaves de cada provedor são selecionadas explicitamente; não há rotação automática entre provedores.
- Será usado um esquema canônico `providers` com listas de chaves e modelos padrão/editáveis na central.
- O chat OpenAI/Anthropic mantém o histórico recente da persona selecionada, conforme a decisão do usuário.
