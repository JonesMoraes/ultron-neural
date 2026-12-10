# ULTRON Neural

Código-fonte da versão Windows com as personas ULTRON e JINX.

## Iniciar

No Windows, abra `INICIAR-ULTRON.cmd` na pasta do clone. Na primeira execução, ele desinstala a edição anterior do ULTRON, limpa os ambientes gerados do clone e instala Python, Node.js e um navegador Chromium se estiverem ausentes. Em seguida, instala os pacotes Python, inclusive reconhecimento facial, e os pacotes do frontend e da ponte de navegador, compila a interface e abre o app.

Para repetir a limpeza e acompanhar o progresso pelo PowerShell, use `.\INICIAR-ULTRON.cmd --reinstalar`. As sobras da versão empacotada, que podem incluir sessões de MCPs, são movidas para `%LOCALAPPDATA%\ULTRON-install-backup-*`. Perfis, chaves, memórias e preferências permanecem nas pastas de dados do aplicativo.

O acesso remoto via Cloudflare tenta instalar o Cloudflared pelo WinGet. MCPs de terceiros e contas externas continuam sendo configurados no Painel de Controle. O ambiente de compilação do APK tem instruções próprias em [Android](docs/ANDROID-APK.md).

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

