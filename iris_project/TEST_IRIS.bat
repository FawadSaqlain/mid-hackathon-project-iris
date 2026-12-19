@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run RUN_IRIS.bat once first.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
set "DATABASE_URL=sqlite:///:memory:"
python manage.py check
if errorlevel 1 goto failed
python manage.py test
if errorlevel 1 goto failed
echo.
echo Tests completed successfully.
pause
goto end
:failed
echo.
echo Checks or tests failed. Review the output above.
pause
:end
endlocal
