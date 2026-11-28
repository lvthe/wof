@echo off
setlocal
cd /d "%~dp0wof-server"
if not exist "target\release\wof-server.exe" (
  echo Building release binary...
  cargo build --release
  if errorlevel 1 goto :err
)
echo Shell only (gate disabled) - use this together with start_proxy.bat.
echo   shell : 127.0.0.1:8101
echo   gate  : 127.0.0.1:7753  (provided by wof-proxy)
target\release\wof-server.exe --welcome ..\welcome.json --no-gate
goto :eof

:err
echo.
echo Build failed. Make sure cargo is on PATH (open a new terminal after installing Rust).
pause
endlocal
