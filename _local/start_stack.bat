@echo off
setlocal
cd /d "%~dp0"
if not exist logs mkdir logs

start "WOF shell 8101" cmd /k python shell_server.py
timeout /t 1 /nobreak >nul

if not exist "wof-server\target\release\wof-server.exe" (
  echo Building gate...
  pushd wof-server
  cargo build --release
  popd
  if errorlevel 1 goto :err
)

start "WOF gate 7753" cmd /k "%~dp0wof-server\target\release\wof-server.exe" --no-shell --gate 127.0.0.1:7753 --welcome "%~dp0welcome.json" --reply 7=140008000400FB2A --reply 15= --log "%~dp0logs\gate.jsonl"
echo.
echo Shell: 127.0.0.1:8101   Gate: 127.0.0.1:7753
echo Gate log: %~dp0logs\gate.jsonl
goto :eof

:err
echo Build failed - can cargo be found? Open a new terminal after installing Rust.
pause
endlocal
