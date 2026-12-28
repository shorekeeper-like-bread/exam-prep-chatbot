@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" scripts\xem_bao_sai.py >nul && start "" notepad "data\bao_sai.txt"
