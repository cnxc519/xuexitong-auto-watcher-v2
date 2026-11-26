@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "watcherPython=python.exe"
if exist ".venv\Scripts\python.exe" set "watcherPython=.venv\Scripts\python.exe"
"%watcherPython%" -X utf8 "launch.py" --check
set "watcherResult=%errorlevel%"
pause
exit /b %watcherResult%
