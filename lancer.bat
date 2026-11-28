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
echo Lancement du script...
echo ============================================
python crypto_correlation_volatility.py
if errorlevel 1 (
    echo.
    echo "python" a echoue, on essaie "py"...
    py crypto_correlation_volatility.py
)
echo.
echo ============================================
echo Termine. Tu peux fermer cette fenetre.
echo ============================================
pause
