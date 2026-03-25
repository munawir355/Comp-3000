@echo off
echo ============================================
echo   CyberAware Setup and Run Script
echo ============================================

echo.
echo [1/4] Installing Python dependencies...
pip install -r requirements.txt

echo.
echo [2/4] Training ML model (phishing detection)...
python ml/train_model.py

echo.
echo [3/4] Starting CyberAware application...
echo.
echo  Access the app at: http://127.0.0.1:5000
echo  Default admin login:
echo    Email:    admin@cyberaware.com
echo    Password: admin123
echo.
echo Press Ctrl+C to stop the server.
echo.

python app.py

pause
