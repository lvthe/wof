@echo off
echo ARG1=[%1] > "%~dp0logs\argtest.txt"
echo ALL=[%*] >> "%~dp0logs\argtest.txt"
