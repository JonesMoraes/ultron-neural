# CLAUDE.md — Instruções para Claude Code / IA (ULTRON Neural v2.8.1)

Se existir `HANDOFF.md` na raiz, leia-o primeiro para retomar o contexto de onde o agente anterior parou.

Leia integralmente o arquivo [`AGENTS.md`](./AGENTS.md), o [`README.md`](./README.md) e [`COMO_USAR_CODIGO_FONTE.md`](./docs/referencia-oficial/COMO_USAR_CODIGO_FONTE.md) na raiz deste repositório antes de realizar qualquer alteração.

Resumo rápido de comandos:
- **Inicialização em 1 clique (com verificação automática de Python):** Dê dois cliques em `INICIAR-ULTRON.cmd`
- **Instalar dependências Python manualmente:** `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` (Windows) ou `./.venv/bin/pip install -r requirements.txt` (Linux/macOS)
- **Compilar o Frontend (`frontend/dist`):** `cd frontend && npm run build && cd ..`
- **Iniciar o Elo completo:** `.\.venv\Scripts\python.exe elo_desktop_app.py`
- **Rodar testes Python:** `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`
- **Rodar testes Frontend:** `node --test tests/*.test.mjs`
- **Gerar Executável (`dist/ULTRON/`):** `.\.venv\Scripts\pyinstaller.exe --noconfirm --clean ultron.spec`

Regras críticas:
- Mantenha `gemini-3.8-live` (`api_version='v1beta'`) como modelo Live de voz e `gemini-3.7-flash` (com fallback em `gemini-3.8-flash` e `gemini-3.6-flash`) para chamadas HTTP de texto. Nunca utilize modelos abaixo de 3.6.
- Sempre recompile `frontend` (`npm run build`) após editar arquivos em `frontend/src/` ou `frontend/index.html`.
