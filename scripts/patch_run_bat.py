"""Patch 点我运行.bat: start the server first, wait for the port, then open the browser."""
import shutil
from pathlib import Path

BAT = Path(r"D:\kunai\webapp\点我运行.bat")
BAK = BAT.with_suffix(".bat.bak")

OLD = 'start "" "%URL%"\ncd /d "%APP_DIR%"\n"%PY%" run.py\npause'

NEW = r'''cd /d "%APP_DIR%"

rem ---- 先起服务，等端口就绪后再开浏览器（避免"浏览器先开、服务后起"）----
start "kunai 服务" /D "%APP_DIR%" cmd /k call "%PY%" run.py

set "TRY=0"
:waitready
"%PY%" -c "import socket,sys;s=socket.socket();s.settimeout(0.4);sys.exit(0 if s.connect_ex(('127.0.0.1',%PORT%))==0 else 1)" >nul 2>&1
if not errorlevel 1 goto ready
set /a TRY+=1
if %TRY% geq 30 goto waittimeout
timeout /t 1 /nobreak >nul
goto waitready

:waittimeout
echo.
echo [WARN] 30 秒内未检测到 %URL%
echo        请查看标题为 "kunai 服务" 的窗口里的报错信息。
echo.
pause
exit /b 1

:ready
start "" "%URL%"
echo.
echo 已就绪：%URL%
echo 关闭 "kunai 服务" 窗口即停止服务；本窗口可以直接关掉。
echo.
pause
'''


def main():
    raw = BAT.read_text(encoding="utf-8")
    # normalise to \n for the replace, then write back with CRLF
    norm = raw.replace("\r\n", "\n")
    if OLD not in norm:
        raise SystemExit("anchor not found; file may already be patched")
    if not BAK.exists():
        shutil.copy2(BAT, BAK)
    patched = norm.replace(OLD, NEW)
    BAT.write_text(patched, encoding="utf-8", newline="\r\n")
    print("patched OK ->", BAT)
    print("backup  ->", BAK)


if __name__ == "__main__":
    main()
