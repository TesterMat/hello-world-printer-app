#!/usr/bin/env bash
# Start agenta lokalnie (macOS / Linux). Zatrzymanie: Ctrl+C.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r market_reporter/requirements.txt
[ -f .env ] || { echo "Brak pliku .env - skopiuj .env.example jako .env i uzupełnij."; exit 1; }
exec python -m market_reporter --mode daemon --interval 10 --serve 8765
