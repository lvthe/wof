@echo off
setlocal
rem Trace trang thai client (frida) + gate --login-flow.
rem Tu elevate. Ket qua:
rem   D:\WOF\_local\logs\frida_trace.log
rem   D:\WOF\_local\logs\gate-run7.jsonl
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -Verb RunAs -FilePath '%~f0'"
  exit /b
)

echo [1/4] Kill client + gate cu...
taskkill /F /IM Wof_x64.exe >nul 2>&1
taskkill /F /IM Wof.exe >nul 2>&1
taskkill /F /IM wof-server.exe >nul 2>&1
timeout /t 2 /nobreak >nul

echo [2/4] Build gate (neu can)...
pushd "%~dp0wof-server"
"C:\Users\lvthe\.cargo\bin\cargo.exe" build --release
if errorlevel 1 (
  echo BUILD LOI
  popd
  pause
  exit /b 1
)
popd

echo [3/4] Start gate 7753 (--login-flow)...
start "WOF GATE 7753" "%~dp0wof-server\target\release\wof-server.exe" --no-shell --gate 127.0.0.1:7753 --welcome "%~dp0welcome.json" --login-flow --log "%~dp0logs\gate-run7.jsonl"
timeout /t 2 /nobreak >nul

echo [4/4] Frida trace (spawn client)...
"C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe" "%~dp0frida_trace.py"

echo.
echo Trace ket thuc.
pause
