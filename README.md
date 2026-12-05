# ULTRON Neural

Código-fonte da versão Windows com as personas ULTRON e JINX.

## Iniciar

No Windows, abra `INICIAR-ULTRON.cmd`. A configuração de desenvolvimento fica em `%LOCALAPPDATA%\ULTRON-Neural-Recuperado`. Se precisar preparar o frontend, execute `npm --prefix frontend run build`.

## Restaurar meus MCPs

Com o aplicativo fechado, execute na raiz do projeto:

```powershell
& .\.venv\Scripts\python.exe scripts\restaurar_mcps.py
```

O script importa os MCPs ausentes da instalação anterior para o perfil de desenvolvimento. Ele usa os conectores locais e o cofre do Windows, preserva os MCPs já cadastrados e pode ser executado novamente. [Guia dos MCPs](docs/GUIA-MCP.md)

## Estrutura

| Pasta ou arquivo | Função |
| --- | --- |
| `elo_desktop_app.py`, `ws_server.py` e módulos Python na raiz | Aplicativo desktop e backend |
| `frontend/index.html`, `frontend/src/` e `frontend/public/` | Código-fonte atual da interface, compilado pelo Vite para `frontend/dist/` |
| `mcp-bundle/`, `tools/`, `skills/` | Conectores, ferramentas e skills incluídos |
| `scripts/` | Restauração local dos conectores |
| `tests/` | Testes automatizados |
| `packaging/`, `ultron.spec` | Empacotamento do executável e do instalador |
| `docs/` | Guias, histórico de recuperação e documentos originais |
| `logs/startup/` | Registros locais de diagnóstico de inicialização |
| `gemini_models.py` | Modelos permitidos para chat de texto e voz ao vivo |
| `build/`, `dist/` | Artefatos gerados pelo build |

Os módulos `elo_*.py`, os nomes de variáveis `ELO_*` e as pastas legadas de dados mantêm os identificadores de compatibilidade. Chaves, sessões e bancos pessoais são locais ao Windows.

[Gerar e verificar a distribuição](docs/RECUPERACAO.md)

[Atualizar o ULTRON em outros computadores](docs/ATUALIZACOES.md)

