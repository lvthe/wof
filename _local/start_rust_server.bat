@echo off
setlocal
cd /d "%~dp0wof-server"
if not exist "target\release\wof-server.exe" (
  echo Building release binary, first run takes a while...
  cargo build --release
  if errorlevel 1 goto :err
)
target\release\wof-server.exe --welcome ..\welcome.json
goto :eof

:err
echo.
echo Build failed. Make sure cargo is on PATH (open a new terminal after installing Rust).
pause
endlocal
