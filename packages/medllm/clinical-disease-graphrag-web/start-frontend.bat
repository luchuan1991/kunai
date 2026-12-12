@echo off
REM Start the Vue frontend dev server (default http://localhost:3000)
cd /d "%~dp0web-vue"

if not exist "node_modules" (
    echo [INFO] node_modules not found, running npm install first...
    call npm install
)

call npm run dev
pause
