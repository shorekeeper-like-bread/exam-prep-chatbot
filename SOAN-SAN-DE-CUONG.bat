@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Soan san de cuong trac nghiem - dong cua so nay la dung
curl -s -o nul http://127.0.0.1:8000/ || (echo Mo CHAY-CHATBOT.bat truoc roi chay lai file nay. & pause & exit /b 1)
".venv\Scripts\python.exe" scripts\soan_san.py
pause
