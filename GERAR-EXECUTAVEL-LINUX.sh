#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if [ ! -x "$DIR/.venv/bin/python" ]; then
  "$PYTHON_BIN" -m venv "$DIR/.venv"
fi

"$DIR/.venv/bin/pip" install --upgrade pip
"$DIR/.venv/bin/pip" install -r "$DIR/requirements_gemini_text.txt" pyinstaller

if command -v npm >/dev/null 2>&1 && [ -f "$DIR/frontend/package.json" ]; then
  (cd "$DIR/frontend" && npm run build)
fi

"$DIR/.venv/bin/pyinstaller" --clean --noconfirm "$DIR/ultron.spec"
echo "[ULTRON] Executavel standalone Linux gerado em: $DIR/dist/ULTRON/ULTRON"
