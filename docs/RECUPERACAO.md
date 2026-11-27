# ULTRON Neural 2.8.1 recuperado

Esta pasta combina o ZIP oficial com o código e os recursos da instalação atual. A instalação e o ZIP oficial foram preservados.

## Origem dos arquivos

- O código Python, os testes das modificações e o arquivo do PyInstaller vieram de `.ultron-office-build`. Os 38 módulos Python distintos encontrados nessa pasta e presentes no executável instalado foram comparados com o bytecode compilado. Todos coincidiram. O `ultron.spec` usa os recursos desta pasta para permitir o build fora da instalação.
- `frontend/recovered/` contém os 59 arquivos da interface instalada, conferidos por SHA-256. `npm --prefix frontend run build` prepara `frontend/dist/` a partir dessa cópia.
- `frontend/src/`, `frontend/index.html` e `frontend/public/` vêm do ZIP oficial. Os arquivos TypeScript das alterações da interface ainda precisam ser recuperados ou reconstruídos. `npm --prefix frontend run dev` serve a interface oficial, e `npm --prefix frontend run build:official` gera essa versão em `frontend/dist-official/`.
- `mcp-bundle/`, `skills/`, `packaging/` e os recursos instalados foram incorporados. Conferimos os 18.476 arquivos recuperados do pacote MCP e as 12 skills por SHA-256. Arquivos de sessão, caches Python e dados locais de usuários ficaram fora da recuperação.
- `docs/build-recuperado/` contém scripts e arquivos intermediários encontrados na pasta de build anterior. Os scripts antigos foram preservados como referência. Use `GERAR-ULTRON.ps1` para gerar o pacote nesta pasta.

## Executar a partir do código no Windows

Use Python 3.12 x64 e Node.js. Execute os comandos abaixo no PowerShell, a partir da raiz do projeto.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
npm --prefix frontend run build
$env:ELO_DATA_DIR = Join-Path $env:LOCALAPPDATA 'ULTRON-Neural-Recuperado'
& .\.venv\Scripts\python.exe elo_desktop_app.py
```

`ELO_DATA_DIR` mantém a configuração da cópia de desenvolvimento em uma pasta própria. Para rodar o aplicativo com voz ou integrações, configure as credenciais pela interface.

## Gerar uma distribuição Windows

```powershell
.\GERAR-ULTRON.ps1
.\GERAR-ULTRON.ps1 -Instalador
```

O executável e seus arquivos ficam em `dist/ULTRON/`. Com o Inno Setup instalado, a opção `-Instalador` também gera o instalador em `dist/ULTRON/instaladores/`. A geração produz arquivos locais e não executa o instalador.




