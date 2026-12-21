@echo off
rem Double-cliquez sur ce fichier pour lancer la plateforme sous Windows.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 lancer.py %*
) else (
  python lancer.py %*
)
echo.
pause
