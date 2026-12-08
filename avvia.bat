@echo off
rem Avvio di MDMA su Windows: doppio clic su questo file.
cd /d "%~dp0"
if not exist avvio.py goto notextracted

set "PYTHON="
py -3 -c "" >nul 2>&1 && set "PYTHON=py -3"
if not defined PYTHON python -c "" >nul 2>&1 && set "PYTHON=python"
if not defined PYTHON goto nopython

%PYTHON% avvio.py %*
if errorlevel 1 goto failed
exit /b 0

:notextracted
echo.
echo Mancano i file di MDMA. Prima estrai tutto lo ZIP:
echo tasto destro sul file ZIP, "Estrai tutto", poi apri avvia.bat nella cartella estratta.
echo.
pause
exit /b 1

:nopython
echo.
echo Python non e' installato.
echo Scaricalo da https://www.python.org/downloads/
echo Durante l'installazione spunta "Add python.exe to PATH", poi riapri questo file.
echo.
pause
exit /b 1

:failed
echo.
echo MDMA si e' chiuso con un errore: leggi il messaggio qui sopra.
echo.
pause
exit /b 1
