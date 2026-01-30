@echo off
REM =============================================================================
REM Whisper - Windows Installer
REM =============================================================================

echo.
echo 🤫 Whisper Installer
echo ===================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python not found!
    echo    Please install Python 3.9+ from https://python.org
    echo    Make sure to check "Add Python to PATH" during installation
    pause
    exit /b 1
)

echo ✅ Python found

REM Create virtual environment
echo.
echo 📦 Creating virtual environment...
python -m venv venv

REM Activate
call venv\Scripts\activate.bat
echo ✅ Virtual environment activated

REM Install dependencies
echo.
echo 📥 Installing dependencies...
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo ✅ Dependencies installed

REM Done
echo.
echo ==========================================
echo ✅ Installation complete!
echo ==========================================
echo.
echo To run Whisper:
echo.
echo   1. Start LM Studio or Ollama
echo   2. Load any model
echo   3. Double-click: run.bat
echo.
pause
