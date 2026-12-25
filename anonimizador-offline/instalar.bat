@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY="
py -3.13 --version >nul 2>&1 && set "PY=py -3.13"
if not defined PY py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY (
  echo Instale o Python 3.13 em python.org e rode este arquivo de novo.
  pause
  exit /b 1
)
%PY% -m venv .venv || goto erro
.venv\Scripts\python -m pip install -r requirements.txt || goto erro
echo.
echo Pronto. A partir de agora use iniciar.bat, que funciona sem internet.
pause
exit /b 0
:erro
echo.
echo A instalacao falhou. Verifique a internet e tente de novo.
pause
exit /b 1
