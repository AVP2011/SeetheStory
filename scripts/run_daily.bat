@echo off
cd /d "%~dp0.."
if not exist work mkdir work
.venv\Scripts\python.exe main.py build --mode explainer --format 9:16 >> work\daily.log 2>&1
