@echo off
rem Lamplight installer for Windows. Double-click to install; add -Uninstall, -Desktop, or -Rebuild if run from a terminal.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
