# Configuração econômica do Codex (sugestão, não aplicada)

Verificado na documentação oficial em 08/12/2026: o ID atual do Sol recomendado para tarefas cotidianas no Codex é `gpt-6.2-sol`; `gpt-6.1-sol` também consta no catálogo. Use o modelo disponível na sua conta.

Trecho sugerido para `~/.codex/config.toml` (no Windows, `%USERPROFILE%\.codex\config.toml`):

```toml
model = "gpt-6.2-sol"
model_reasoning_effort = "medium"

# Opcional: habilitar apenas em tarefas sobre produtos/API da OpenAI.
[mcp_servers.openaiDeveloperDocs]
url = "https://developers.openai.com/mcp"
enabled = false
```

Para editar e testar este repositório, shell e Git locais bastam: nenhum MCP é essencial por padrão. Habilite somente os servidores necessários à tarefa. Em cada entrada já existente de servidor dispensável, sugira `enabled = false`; o trecho acima, sozinho, não desativa outros MCPs configurados. Não substitua configurações de permissões ou credenciais. Nenhum arquivo de configuração pessoal foi alterado.

Fontes oficiais: [modelos e IDs do Codex](https://developers.openai.com/codex/models), [chaves de configuração e controle dos MCPs](https://developers.openai.com/codex/config-reference), [servidor de documentação OpenAI](https://developers.openai.com/learn/docs-mcp).
