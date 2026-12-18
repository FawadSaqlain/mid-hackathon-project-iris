@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo   IRIS - Incident Response & Investigation
echo ==============================================
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found. Install Python 3.11+ and enable Add Python to PATH.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  py -3.11 -m venv .venv
  if errorlevel 1 goto failed
)
call ".venv\Scripts\activate.bat"
echo Installing requirements...
pip install -r requirements.txt
if errorlevel 1 goto failed
echo Preparing local database...
python manage.py migrate --run-syncdb
if errorlevel 1 goto failed
python manage.py check
if errorlevel 1 goto failed
echo.
echo IRIS is starting at http://127.0.0.1:8000/
echo Keep this window open while using IRIS. Press Ctrl+C to stop.
python manage.py runserver 127.0.0.1:8000
goto end
:failed
echo.
echo Setup failed. Check the error above and see README.md for troubleshooting.
pause
:end
endlocal
