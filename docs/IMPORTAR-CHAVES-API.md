# Importar chaves de API

Na Central de Configurações, selecione um arquivo `.json` com o objeto `providers` e clique em **Importar chaves**. O ULTRON valida o conteúdo, ignora duplicatas e guarda as credenciais no cofre local criptografado. O navegador limpa o campo do arquivo depois da tentativa; a interface mostra somente apelidos, máscaras e estados.

Formato aceito:

```json
{
  "providers": {
    "gemini": [
      { "key": "AIzaEXEMPLO_FICTICIO", "label": "Gemini principal" }
    ],
    "openai": [
      { "api_key": "sk-proj-EXEMPLO_FICTICIO", "label": "OpenAI" }
    ],
    "anthropic": [
      "sk-ant-EXEMPLO_FICTICIO"
    ]
  }
}
```

As entradas podem ser strings simples ou objetos com `key` (ou `api_key`) e um `label` opcional. Os nomes de provedor aceitos são `gemini`, `openai` e `anthropic`. Cada arquivo pode ter até 1 MiB; cada provedor aceita até 50 chaves; cada chave pode ter até 1000 caracteres sem espaços; rótulos podem ter até 80 caracteres.

Chaves importadas começam como **Não testada**. A primeira chave de um banco vazio fica ativa. Reimportar uma credencial já cadastrada não a duplica nem troca a chave ativa atual. A importação não envia chaves aos provedores.

OpenAI e Anthropic podem ser escolhidos para novas mensagens de texto no seletor do provedor. O histórico recente é mantido separado por persona. Voz ao vivo, anexos e ferramentas continuam no Gemini. Ao alternar para um provedor externo, salve o seletor e o modelo; use os botões dos cartões para ativar, testar ou remover uma chave.

Não inclua credenciais reais em arquivos versionados. O JSON é somente o formato de entrada; depois da importação, as chaves ficam no cofre local DPAPI do Windows.
