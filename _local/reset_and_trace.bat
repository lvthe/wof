@echo off
setlocal
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
  exit /b
)

echo ============================================================
echo   RESET + BUILD + START: gate (giai ma op 0x0007) + trace
echo ============================================================
echo.

echo [1/5] Dung game cu...
taskkill /F /IM Wof_x64.exe >nul 2>&1
taskkill /F /IM Wof.exe >nul 2>&1

echo [2/5] Dung gate cu...
taskkill /F /IM wof-server.exe >nul 2>&1
taskkill /F /IM wof-proxy.exe >nul 2>&1

echo [3/5] Dung cac cua so frida cu (giu shell 8101)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter ""Name='python.exe'"" | Where-Object { $_.CommandLine -match 'frida_' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>&1

timeout /t 2 /nobreak >nul

echo [4/5] Build lai gate (co giai ma)...
pushd "%~dp0wof-server"
"C:\Users\lvthe\.cargo\bin\cargo.exe" build --release
if errorlevel 1 (
  echo BUILD LOI - gui dong loi nay cho Claude.
  popd
  pause
  exit /b 1
)
popd

echo [5/5] Khoi dong gate + trace...
start "WOF GATE 7753" "%~dp0wof-server\target\release\wof-server.exe" --no-shell --gate 127.0.0.1:7753 --welcome "%~dp0welcome.json" --login-flow --log "%~dp0logs\gate.jsonl"
timeout /t 2 /nobreak >nul
start "WOF TRACE" "C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe" "%~dp0frida_trace.py"

echo.
echo XONG. Cho khoang 4 phut roi bao Claude.
echo - Cua so "WOF GATE": phai co replies=[7, 15], va khi client login se in "decrypted msg"
echo.
pause
