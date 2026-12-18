# Conectores MCP do ULTRON

O comprador adiciona comando, argumentos e variáveis de ambiente nas Configurações.
Novas conexões ficam desligadas. Habilite somente servidores confiáveis: MCP externo
executa código com os privilégios do usuário e não respeita automaticamente os limites
de pastas das ferramentas nativas. Não é sandbox.

O motor usa `mcp==2.2.0`, SDK oficial MIT. Transporte implementado nesta etapa: stdio
(processo local, sem shell). URLs HTTP/SSE não estão implementadas neste adaptador.
Valores de ambiente são guardados
no cofre local da configuração, não devolvidos integralmente ao painel.

As ferramentas `mcp_list_tools` e `mcp_call_tool` estão no registro utilizado pelo
chat/Live. Primeiro liste: retorna nome `servidor::ferramenta`, descrição e inputSchema,
além de erros dos servidores indisponíveis. Depois chame com nome exato e
`arguments_json`, um objeto JSON conforme o schema retornado.

Cada operação abre e encerra sua própria sessão. A opção habilitado é consultada
novamente antes de iniciar o processo. Servidores com estado transitório entre chamadas
podem não conservar esse estado; não anunciar compatibilidade com esses fluxos sem
teste. O navegador existente continua na ponte opcional OpenAI, não foi substituído.

Timeout padrão: 20 segundos para conexão/listagem/chamada; encerramento do subprocesso
pelo SDK pode acrescentar uma curta janela de limpeza. Não se encerram processos
pessoais para liberar portas. Importar/listar ferramentas nativas não inicia MCPs.

Erros não reproduzem exceções cruas, comando, variáveis ou stderr de terceiros. Valores
de ambiente configurados são ocultados também nos resultados e metadados. Essa defesa
não substitui confiar no servidor e revisar seus acessos e os dados que ele devolve.

## Teste sem API paga

Em um ambiente próprio com dependências instaladas:

```powershell
python -m unittest discover -s tests -p test_commercial_mcp.py -v
```

O servidor em `tests/mcp_fixture.py` é descartável, sem rede ou credencial real; não é
uma conexão de produção nem um exemplo de servidor de arquivos. Os testes cobrem
schema, soma, desabilitado, erros, redaction, timeout e saída do processo criado.

Para criar ou integrar novos servidores MCP, siga o padrão de ferramentas e esquemas do SDK oficial:
https://github.com/modelcontextprotocol/python-sdk


## Restaurar conexões da instalação anterior no Windows

O importador do código-fonte reaproveita ChatGPT / OpenAI Codex, Browser Agent do Chrome, Telegram, Google Workspace e os três MCPs do WhatsApp configurados no perfil anterior.

Feche a cópia de desenvolvimento antes de restaurar. Na raiz do projeto, execute:

```powershell
& .\.venv\Scripts\python.exe scripts\restaurar_mcps.py
```

A origem padrão é `%LOCALAPPDATA%\EloCommercial` e o destino é `%LOCALAPPDATA%\ULTRON-Neural-Recuperado`. Use `--origem` e `--destino` para escolher outros perfis. As variáveis de ambiente dos MCPs são lidas e gravadas no cofre DPAPI. Onde o provedor mantém uma sessão ou um ambiente próprio, a configuração aponta para os arquivos existentes. Em outra máquina, é necessário configurar ou autorizar os conectores que dependem desses arquivos locais.

