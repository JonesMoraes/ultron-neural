# ULTRON Neural 2.8.1 recuperado

## Estado atual da interface

O código-fonte ativo fica em `frontend/index.html`, `frontend/src/` e `frontend/public/`. `npm --prefix frontend run build` executa TypeScript e Vite e atualiza `frontend/dist/`, que é servido pelo backend e usado no empacotamento. A cópia recuperada abaixo é apenas o histórico da recuperação e não participa do build atual.

Esta pasta combina o ZIP oficial com o código e os recursos da instalação atual. A instalação e o ZIP oficial foram preservados.

## Origem dos arquivos

- O código Python, os testes das modificações e o arquivo do PyInstaller vieram de `.ultron-office-build`. Os 38 módulos Python distintos encontrados nessa pasta e presentes no executável instalado foram comparados com o bytecode compilado. Todos coincidiram. O `ultron.spec` usa os recursos desta pasta para permitir o build fora da instalação.
- Durante a recuperação inicial, `frontend/recovered/` preservava os 59 arquivos da interface instalada conferidos por SHA-256. Essa cópia deixou de ser entrada do build após a migração do aplicativo para `frontend/src/`.
- `frontend/src/`, `frontend/index.html` e `frontend/public/` foram reconstruídos e migrados para a interface ativa. `npm --prefix frontend run dev` serve essa interface e `npm --prefix frontend run build` gera o bundle de produção em `frontend/dist/`.
- `mcp-bundle/`, `skills/`, `packaging/` e os recursos instalados foram incorporados. Conferimos os 18.476 arquivos recuperados do pacote MCP e as 12 skills por SHA-256. Arquivos de sessão, caches Python e dados locais de usuários ficaram fora da recuperação.
- Os scripts e arquivos intermediários da pasta de build anterior (`docs/build-recuperado/`) foram removidos do repositório, mas continuam no histórico do Git. Use `GERAR-ULTRON.ps1` para gerar o pacote nesta pasta.

## Executar a partir do código no Windows

Use Python 3.12 ou superior (x64) e Node.js. O CI e os testes locais rodam em Python 3.14. Execute os comandos abaixo no PowerShell, a partir da raiz do projeto.

```powershell
py -3 -m venv .venv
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




