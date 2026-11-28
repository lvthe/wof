@echo off
setlocal
rem Gate --login-flow + probe message world sau handshake + frida trace.
rem Dung: run_probe.bat <frame>[,<frame>...]
rem   vi du: run_probe.bat 04001308        (op 0x0813 = MSG_S2C_InitHeartBeat, rong)
rem Chu y: dung %* (khong phai %1) vi cmd coi dau phay la dau phan cach token.
rem Ket qua: logs\frida_trace.log, logs\gate-run8.jsonl
set PROBE=%*
set PROBE=%PROBE:"=%
if "%PROBE%"=="" set PROBE=04001308

net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0' -ArgumentList '%PROBE%'"
  exit /b
)

echo [1/4] Kill client + gate cu...
taskkill /F /IM Wof_x64.exe >nul 2>&1
taskkill /F /IM Wof.exe >nul 2>&1
taskkill /F /IM wof-server.exe >nul 2>&1
timeout /t 2 /nobreak >nul

echo [2/4] Build gate...
pushd "%~dp0wof-server"
"C:\Users\lvthe\.cargo\bin\cargo.exe" build --release
if errorlevel 1 (
  echo BUILD LOI
  popd
  pause
  exit /b 1
)
popd

echo [3/4] Start gate 7753 (login-flow + probe %PROBE%)...
start "WOF GATE 7753" "%~dp0wof-server\target\release\wof-server.exe" --no-shell --gate 127.0.0.1:7753 --welcome "%~dp0welcome.json" --login-flow --probe %PROBE% --log "%~dp0logs\gate-run8.jsonl"
timeout /t 2 /nobreak >nul

echo [4/4] Frida trace (spawn client)...
"C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe" "%~dp0frida_trace.py"

echo.
echo Trace ket thuc.
pause
