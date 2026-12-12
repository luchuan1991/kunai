@echo off
REM Start the Flask backend (default http://localhost:5010)
cd /d "%~dp0web-flask"

if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
) else (
    echo [WARN] Virtualenv not found, using default python interpreter.
)

python app.py
pause
