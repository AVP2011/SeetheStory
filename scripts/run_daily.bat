@echo off
cd /d "%~dp0.."
if not exist work mkdir work
set PYTHONUTF8=1
.venv\Scripts\python.exe main.py build --format 9:16 >> work\daily.log 2>&1
