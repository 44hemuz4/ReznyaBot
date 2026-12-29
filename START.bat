@echo off
setlocal
cd /d "%~dp0"
title ReznyaBot

where powershell.exe >nul 2>nul
if errorlevel 1 goto no_powershell

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1"
set "APP_EXIT=%ERRORLEVEL%"
if not "%APP_EXIT%"=="0" goto launch_error
exit /b 0

:no_powershell
echo [ERROR] Windows PowerShell was not found.
echo Windows 11 normally includes Windows PowerShell 5.1.
pause
exit /b 1

:launch_error
echo.
echo ReznyaBot launcher failed with code %APP_EXIT%.
echo Check logs\launcher.log and logs\clipbot.log.
pause
exit /b %APP_EXIT%
