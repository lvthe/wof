@echo off
setlocal
set ROOT=%~dp0..
echo Restoring ShellConfig.json from backup...
copy /Y "%ROOT%\_backup\ShellConfig.json" "%ROOT%\ShellConfig.json"
echo.
echo Done. ShellConfig.json points back to the official shell server.
echo Other backups kept in %ROOT%\_backup (urlconfig, lastplay, patch.ini, game.ini, server.ini, Version.*).
pause
endlocal
