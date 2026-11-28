@echo off
setlocal
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
  exit /b
)
echo Dung game / gate / proxy / frida (giu shell 8101 neu dang chay)...
taskkill /F /IM Wof_x64.exe >nul 2>&1
taskkill /F /IM Wof.exe >nul 2>&1
taskkill /F /IM wof-server.exe >nul 2>&1
taskkill /F /IM wof-proxy.exe >nul 2>&1
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter ""Name='python.exe'"" | Where-Object { $_.CommandLine -match 'frida_' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1
echo Xong.
pause
