@echo off
echo Checks whether Hank Coat is installed correctly. Changes nothing.
echo You can drag a folder into this window instead of typing its path.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Hank.ps1" check
echo.
pause
