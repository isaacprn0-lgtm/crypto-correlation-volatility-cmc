@echo off
cd /d "%~dp0"
echo ============================================
echo Installation des librairies Python...
echo ============================================
pip install requests pandas numpy matplotlib seaborn
if errorlevel 1 (
    echo.
    echo "pip" a echoue, on essaie "py -m pip"...
    py -m pip install requests pandas numpy matplotlib seaborn
)
echo.
echo ============================================
echo Lancement du script (top 10)...
echo ============================================
python crypto_top10.py
if errorlevel 1 (
    echo.
    echo "python" a echoue, on essaie "py"...
    py crypto_top10.py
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
