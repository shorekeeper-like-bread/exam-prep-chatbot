@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Chatbot on thi
rem link Cloudflare, chi mo khi da cai bang cai-cloudflare.ps1
if exist tools\cloudflare.txt curl -s -f -o nul http://127.0.0.1:20300/ready || start "Link Cloudflare" /min tools\cloudflared.exe tunnel --no-autoupdate --metrics 127.0.0.1:20300 --url http://127.0.0.1:8000 run onthi
curl -s -o nul http://127.0.0.1:8000/ && (echo Chatbot dang chay roi. & timeout /t 5 >nul & exit /b 0)
where ollama >nul 2>nul || (echo Chua cai Ollama. & pause & exit /b 1)
rem bon cau tra loi cung luc, phai khop voi "parallel" trong config.json
set OLLAMA_NUM_PARALLEL=4
set OLLAMA_FLASH_ATTENTION=1
set OLLAMA_KV_CACHE_TYPE=q8_0
curl -s -o nul http://127.0.0.1:11434/api/version || (start "" /min ollama serve & timeout /t 5 >nul)
echo.
if exist LINK-MOI.txt type LINK-MOI.txt
if exist tools\cloudflare.txt (set /p CF=<tools\cloudflare.txt)
if defined CF echo  Link Cloudflare: https://%CF%
echo  Tren may nay: http://localhost:8000
echo  Muon khoa bang ma: dien access_code trong config.json roi mo lai
echo  Dong cua so nay la tat chatbot. Cho khoang 15 giay de nap tai lieu.
echo.
rem "auto" la luc may tu bat, khong mo trinh duyet
if not "%~1"=="auto" start "" /min cmd /c "curl -s -o nul --retry 60 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/ && start http://localhost:8000"
".venv\Scripts\python.exe" -m uvicorn app.server:app --host 127.0.0.1 --port 8000 --log-level warning
pause
