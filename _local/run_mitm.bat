@echo off
setlocal
rem Chay MITM: shell proxy 8101 + gate proxy 7753 + game proxy 7754.
rem Truoc khi chay: python -I set_shell.py --local   (tro ShellConfig ve 127.0.0.1)
echo [1/2] Tat shell_server cu (neu co)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter ""Name='python.exe'"" | Where-Object { $_.CommandLine -match 'shell_server' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
timeout /t 1 /nobreak >nul
echo [2/2] Chay MITM (Ctrl+C de dung)...
"C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe" -I "%~dp0mitm.py"
pause
