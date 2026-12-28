@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Exam Prep Chatbot
rem Cloudflare link, only started when configured with setup-cloudflare.ps1
if exist tools\cloudflare.txt curl -s -f -o nul http://127.0.0.1:20300/ready || start "Cloudflare Link" /min tools\cloudflared.exe tunnel --no-autoupdate --metrics 127.0.0.1:20300 --url http://127.0.0.1:8000 run onthi
curl -s -o nul http://127.0.0.1:8000/ && (echo Chatbot is already running. & timeout /t 5 >nul & exit /b 0)
where ollama >nul 2>nul || (echo Ollama is not installed. & pause & exit /b 1)
rem four answers in parallel, must match "parallel" in config.json
set OLLAMA_NUM_PARALLEL=4
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
curl -s -o nul http://127.0.0.1:11434/api/version || (start "" /min ollama serve & timeout /t 5 >nul)
echo.
if exist PUBLIC-LINK.txt type PUBLIC-LINK.txt
if exist tools\cloudflare.txt (set /p CF=<tools\cloudflare.txt)
if defined CF echo  Cloudflare link: https://%CF%
echo  On this PC: http://localhost:8000
echo  To require a code: set access_code in config.json and restart
echo  Close this window to stop the chatbot. Wait about 15 seconds to load documents.
echo.
rem "auto" is used on Windows startup; do not open the browser
if not "%~1"=="auto" start "" /min cmd /c "curl -s -o nul --retry 60 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/ && start http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn app.server:app --host 127.0.0.1 --port 8000 --log-level warning
pause
