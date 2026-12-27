@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where pyw.exe >nul 2>nul || goto missing
title SceneSeek AI - Local launcher
echo Opening Vision Studio. Use Stop and close in the launcher window to finish.
pyw.exe -3.10 -B -m scripts.launch_studio
if not errorlevel 1 exit /b 0
:missing
echo SceneSeek could not start. For diagnostics, run this in PowerShell from the project root.
echo py -3.10 -B -m scripts.launch_studio
pause
exit /b 1
