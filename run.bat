@echo off
REM Run AI Companions

cd /d "%~dp0"

REM Activate virtual environment
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    echo ❌ Virtual environment not found!
    echo    Run install.bat first
    pause
    exit /b 1
)

echo 🚀 Starting AI Companions...
echo    Open http://localhost:8501 in your browser
echo.
echo    (Make sure LM Studio or Ollama is running!)
echo.

streamlit run app.py --server.port 8501
pause
