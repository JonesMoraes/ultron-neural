# CLAUDE.md — Instruções para Claude Code / IA (ULTRON Neural v2.8.1)

Leia integralmente o arquivo [`AGENTS.md`](./AGENTS.md), o [`README.md`](./README.md) e [`docs/RECUPERACAO.md`](./docs/RECUPERACAO.md) antes de realizar qualquer alteração.

Resumo rápido de comandos:
- **Inicialização em 1 clique:** Dê dois cliques em `INICIAR-ULTRON.cmd`
- **Instalar dependências Python manualmente:** `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` (Windows) ou `./.venv/bin/pip install -r requirements.txt` (Linux/macOS)
- **Compilar o Frontend (`frontend/dist`):** `cd frontend && npm run build && cd ..`
- **Iniciar o ULTRON completo:** `.\.venv\Scripts\python.exe elo_desktop_app.py`
- **Rodar testes Python:** `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`
- **Rodar testes Frontend:** `node --test tests/*.test.mjs`
- **Gerar Executável (`dist/ULTRON/ULTRON.exe`):** `.\.venv\Scripts\pyinstaller.exe --noconfirm --clean ultron.spec`

Regras críticas:
- Os IDs de modelo ficam em `gemini_models.py`. Confira a [lista oficial da Google](https://ai.google.dev/gemini-api/docs/models) antes de cada release. Na verificação de 2026-12-03, Live usa `gemini-3.8-live` (`api_version='v1beta'`) e texto usa `gemini-3.8-flash`, com fallback em `gemini-3.6-flash`. A lista oficial atual não apresenta Gemini 3.7 Flash; não use IDs fora dela sem uma migração explícita. Não use modelos de chat abaixo de 3.6.
- Sempre recompile `frontend` (`npm run build`) após editar arquivos em `frontend/src/` ou `frontend/index.html`.
