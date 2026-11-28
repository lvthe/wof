@echo off
title WOF GATE - echo reply 0x000F
cd /d "%~dp0wof-server"
echo Gate: reply op 0x0007 = 140008000400FB2A ; op 0x000F = echo cua client
echo (Khong dong cua so nay khi dang test)
echo.
target\release\wof-server.exe --no-shell --gate 127.0.0.1:7753 --welcome ..\welcome.json --reply 7=140008000400FB2A --reply 15=070000000100 --log ..\logs\gate.jsonl
echo.
echo ==== Gate da thoat ====
pause
