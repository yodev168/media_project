@echo off
setlocal

cd /d "%~dp0"

if exist "venv\Scripts\python.exe" goto run

where py >nul 2>nul
if %errorlevel%==0 (
    py -m venv venv
    goto install
)

where python >nul 2>nul
if %errorlevel%==0 (
    python -m venv venv
    goto install
)

echo Python was not found. Please install Python 3.10+ first.
pause
exit /b 1

:install
call "venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt

:run
call "venv\Scripts\activate.bat"
streamlit run app.py

pause
