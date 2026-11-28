@echo off
title WOF TRACE - hook queue/parser/send
powershell -NoProfile -Command "Start-Process -FilePath 'C:\Users\lvthe\AppData\Local\Programs\Python\Python313\python.exe' -ArgumentList 'D:\WOF\_local\frida_trace.py' -Verb RunAs"
