@echo off
setlocal
rem Chay luong login gia: kill cu -> build -> gate --login-flow -> client that.
rem Tu elevate. Ket qua: D:\WOF\_local\logs\gate-run6.jsonl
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

echo [3/4] Start gate 7753 (login-flow)...
start "WOF GATE 7753" "%~dp0wof-server\target\release\wof-server.exe" --no-shell --gate 127.0.0.1:7753 --welcome "%~dp0welcome.json" --login-flow --log "%~dp0logs\gate-run6.jsonl"
timeout /t 2 /nobreak >nul

echo [4/4] Start client (argv giong launcher)...
powershell -NoProfile -Command "$n=[string]([char]0x540D+[char]0x5C06+[char]0x4E09+[char]0x56FD); $s=[string]([char]0x6D74+[char]0x706B+[char]0x91CD+[char]0x751F); Start-Process -FilePath 'D:\WOF\Wof_x64.exe' -ArgumentList 'MJSG','1','127.0.0.1','7753',$n,$s,'dev-token','admin' -WorkingDirectory 'D:\WOF'"

echo.
echo XONG. Cho khoang 3 phut roi bao Claude.
echo Log: %~dp0logs\gate-run6.jsonl
pause
