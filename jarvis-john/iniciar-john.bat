@echo off
rem Acorda o John com duas palmas (Windows). Dois cliques neste arquivo.
cd /d "%~dp0"
set "OJ_SRC=%LOCALAPPDATA%\OpenJarvis\src"

rem 1) Python do ambiente do OpenJarvis, se existir
if exist "%OJ_SRC%\.venv\Scripts\python.exe" (
    "%OJ_SRC%\.venv\Scripts\python.exe" palmas.py %*
    goto fim
)
rem 2) Python do sistema
where py >nul 2>nul && ( py -3 palmas.py %* & goto fim )
python palmas.py %*

:fim
pause
