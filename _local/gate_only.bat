@echo off
cd /d "%~dp0wof-server"
echo Starting gate on 127.0.0.1:7753 ...
echo (Khong dong cua so nay khi dang test)
echo.
target\release\wof-server.exe --no-shell --gate 127.0.0.1:7753 --welcome ..\welcome.json --reply 7=140008000400FB2A --reply 15= --log ..\logs\gate.jsonl
echo.
echo ==== Gate da thoat. Neu co dong loi o tren, gui cho Claude. ====
pause
