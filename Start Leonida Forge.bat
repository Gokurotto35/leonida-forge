@echo off
rem Starts Leonida Forge and opens it in your browser. Keep the window open while you use it.
title Leonida Forge
cd /d "%~dp0"

if exist "python\python.exe" goto inside
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto launcher
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && goto installed

echo.
echo   Leonida Forge needs Python 3.10 or newer, and it isn't on this computer.
echo.
echo   The easy way: get the Windows zip from the Releases page of the project. It has Python inside.
echo   Or install Python from https://www.python.org/downloads/ and start this again.
echo.
pause
exit /b 1

:inside
"python\python.exe" -m leonida_forge %*
goto end
:launcher
py -3 -m leonida_forge %*
goto end
:installed
python -m leonida_forge %*

:end
if errorlevel 1 pause
