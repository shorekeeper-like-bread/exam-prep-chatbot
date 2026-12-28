@echo off
cd /d "%~dp0"
title Link internet cua chatbot - dong cua so nay la tat link
curl -s -o nul http://127.0.0.1:8000/ || (start "" "%~dp0CHAY-CHATBOT.bat" & curl -s -o nul --retry 60 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/)
if exist tools\tunnel.log del tools\tunnel.log
echo.
echo  Link nam trong khung ben duoi, dang https://....trycloudflare.com
echo  Link de gui hien o duoi va nam trong LINK-TAM.txt.
echo  Moi lan mo lai thi link se doi. Dong cua so nay la tat link.
echo.
start "" /b ".venv\Scripts\python.exe" scripts\link_moi.py
tools\cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:8000 --logfile tools\tunnel.log
pause
