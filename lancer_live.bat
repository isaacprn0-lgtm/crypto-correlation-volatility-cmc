@echo off
cd /d "%~dp0"
echo ============================================
echo Installation des librairies Python...
echo ============================================
pip install requests
if errorlevel 1 (
    echo.
    echo "pip" a echoue, on essaie "py -m pip"...
    py -m pip install requests
)
echo.
echo ============================================
echo Recuperation de l'instantane en direct...
echo ============================================
python fetch_live_snapshot.py
if errorlevel 1 (
    echo.
    echo "python" a echoue, on essaie "py"...
    py fetch_live_snapshot.py
)
echo.
echo ============================================
echo Mise a jour du dashboard (index.html)...
echo ============================================
python build_data.py
if errorlevel 1 (
    py build_data.py
)
echo.
echo ============================================
echo Termine. Tu peux fermer cette fenetre.
echo ============================================
pause
