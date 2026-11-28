@echo off
rem Chay frida_hook.py voi quyen admin (client Wof_x64.exe chay elevated).
rem Se hien UAC -> bam Yes.
powershell -NoProfile -Command "Start-Process -FilePath 'python' -ArgumentList 'D:\WOF\_local\frida_hook.py' -Verb RunAs"
