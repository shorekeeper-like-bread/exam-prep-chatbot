@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Prebuild quiz study sets - close this window to stop
curl -s -o nul http://127.0.0.1:8000/ || (echo Open START-CHATBOT.bat first, then run this file again. & pause & exit /b 1)
".venv\Scripts\python.exe" scripts\prebuild_study_sets.py
pause
