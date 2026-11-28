@echo off
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs
echo Starting WOF local servers (shell 8101, gate 7753)...
start "WOF shell 8101" cmd /k python shell_server.py
timeout /t 1 /nobreak >nul
start "WOF gate 7753" cmd /k python gate_server.py
echo.
echo Servers started in two windows.
echo Next: run D:\WOF\Launcher.exe manually.
echo Logs: %~dp0logs\shell.log  and  %~dp0logs\gate.log
endlocal
