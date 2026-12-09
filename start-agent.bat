@echo off
rem Start agenta lokalnie (Windows). Zatrzymanie: Ctrl+C.
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || python -m venv .venv )
call .venv\Scripts\activate.bat
pip install -q -r market_reporter\requirements.txt
if not exist .env ( echo Brak pliku .env - skopiuj .env.example jako .env i uzupelnij. & pause & exit /b 1 )
python -m market_reporter --mode daemon --interval 10 --serve 8765
pause
