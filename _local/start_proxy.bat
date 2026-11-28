@echo off
setlocal
cd /d "%~dp0wof-server"
if not exist "target\release\wof-proxy.exe" (
  echo Building release binary, first run takes a while...
  cargo build --release
  if errorlevel 1 goto :err
)
echo Capture proxy: 127.0.0.1:7753  -^>  124.71.129.159:7753
echo Log: %~dp0logs\traffic.jsonl
echo Close the Python/Rust local servers first (same port 7753).
target\release\wof-proxy.exe --listen 127.0.0.1:7753 --upstream 124.71.129.159:7753 --log ..\logs\traffic.jsonl
goto :eof

:err
echo.
echo Build failed. Make sure cargo is on PATH (open a new terminal after installing Rust).
pause
endlocal
