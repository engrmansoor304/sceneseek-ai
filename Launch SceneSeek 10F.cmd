@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "RUNTIME=%LOCALAPPDATA%\SceneSeekAI\runtime-10F"
set "PYTHONHOME="
set "PYTHONPATH="
set "NODE_OPTIONS="
set "NODE_PATH="
set "PATH=%RUNTIME%\node-v26.15.1-win-x64;%PATH%"
if not exist "%RUNTIME%\venv\Scripts\pythonw.exe" goto missing
if not exist "%RUNTIME%\node-v26.15.1-win-x64\node.exe" goto missing
"%RUNTIME%\venv\Scripts\pythonw.exe" -E -s -B -m scripts.launch_studio
if not errorlevel 1 exit /b 0
:missing
echo Check the isolated 10F runtime and docs\launcher.md. No fallback was started.
pause
exit /b 1
