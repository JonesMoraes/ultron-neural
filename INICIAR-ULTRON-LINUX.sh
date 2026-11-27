#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Se existir o binario standalone compilado para Linux, executa direto sem depender de nada
if [ -x "$DIR/dist/ULTRON/ULTRON" ]; then
  exec "$DIR/dist/ULTRON/ULTRON" "$@"
fi
if [ -x "$DIR/Elo" ]; then
  exec "$DIR/Elo" "$@"
fi
if [ -x "$DIR/dist/Elo/Elo" ]; then
  exec "$DIR/dist/Elo/Elo" "$@"
fi

# Caso contrario, prepara automaticamente o ambiente virtual Python local (.venv)
PYTHON_BIN=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  echo "Erro: Python 3 nao encontrado. Instale python3 (ex: sudo apt install python3 python3-venv) ou use o executavel compilado."
  exit 1
fi

if [ ! -x "$DIR/.venv/bin/python" ]; then
  echo "[ULTRON] Preparando ambiente local (.venv) pela primeira vez..."
  "$PYTHON_BIN" -m venv "$DIR/.venv"
  "$DIR/.venv/bin/pip" install --upgrade pip >/dev/null 2>&1 || true
  "$DIR/.venv/bin/pip" install -r "$DIR/requirements_gemini_text.txt"
fi

exec "$DIR/.venv/bin/python" "$DIR/elo_desktop_app.py" "$@"
