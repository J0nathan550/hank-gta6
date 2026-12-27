@echo off
echo Installs Hank Coat. Close the game and the launcher first.
echo You can drag a folder into this window instead of typing its path.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Hank.ps1" install
echo.
pause
