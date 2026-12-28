@echo off
rem Open the usage stats page, only viewable on this PC
curl -s -o nul http://127.0.0.1:8000/ && (start "" http://localhost:8000/stats) || (echo Chatbot is not running. Open START-CHATBOT.bat first. & pause)
