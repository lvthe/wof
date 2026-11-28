@echo off
rem Spawn Wof_x64.exe DUOI Frida de hook tu giay dau (can admin).
rem Se hien UAC -> bam Yes.
powershell -NoProfile -Command "Start-Process -FilePath 'python' -ArgumentList 'D:\WOF\_local\frida_hook.py','--spawn' -Verb RunAs"
