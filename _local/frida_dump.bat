@echo off
title WOF DUMP - doc module tu RAM
echo ============================================
echo   DUMP Wof_x64.exe (module da unpack)
echo   Yeu cau: game dang chay. Se hoi quyen admin.
echo ============================================
echo.
powershell -NoProfile -Command "Start-Process -FilePath 'C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe' -ArgumentList 'D:\WOF\_local\frida_dump.py' -Verb RunAs -Wait"
echo.
echo ==== Neu cua so admin da dong, xem _local\dump ====
pause
