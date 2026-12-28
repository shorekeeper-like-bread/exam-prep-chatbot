@echo off
rem Mo trang thong ke luot dung, chi xem duoc tren may nay
curl -s -o nul http://127.0.0.1:8000/ && (start "" http://localhost:8000/thong-ke) || (echo Chatbot chua bat. Mo CHAY-CHATBOT.bat truoc. & pause)
