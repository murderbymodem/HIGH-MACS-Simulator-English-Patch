@echo off
rem Drag the game folder onto this file, or run it from inside the game folder.
set PY=
py -3 --version >nul 2>&1
if not errorlevel 1 set PY=py -3
if defined PY goto run
python --version >nul 2>&1
if not errorlevel 1 set PY=python
if not defined PY goto nopython
:run
%PY% "%~dp0patch_english.py" --restore %*
pause
exit /b
:nopython
echo Python 3 is needed. Get it from https://www.python.org/downloads/ and run this again.
pause
