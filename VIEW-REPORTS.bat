@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" scripts\view_reports.py >nul && start "" notepad "data\reports.txt"
