@echo off
cd /d "%~dp0"
python crypto_bot.py
if errorlevel 1 (
    echo.
    echo "python" a echoue, on essaie "py"...
    py crypto_bot.py
)
pause
