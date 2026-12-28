@echo off
cd /d "%~dp0"
title Chatbot internet link - close this window to turn off the link
curl -s -o nul http://127.0.0.1:8000/ || (start "" "%~dp0START-CHATBOT.bat" & curl -s -o nul --retry 60 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/)
if exist tools\tunnel.log del tools\tunnel.log
echo.
echo  The link appears below, shaped like https://....trycloudflare.com
echo  The shareable link is printed below and saved in TEMP-LINK.txt.
echo  It changes each time you reopen it. Close this window to stop the link.
echo.
start "" /b ".venv\Scripts\python.exe" scripts\temp_link.py
tools\cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:8000 --logfile tools\tunnel.log
pause
