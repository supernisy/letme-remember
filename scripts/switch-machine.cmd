@echo off
rem Double-click entry. Chinese text and interaction live in the .ps1,
rem because cmd.exe misparses multi-byte characters inside batch blocks.
setlocal
set "PS1=%~dp0switch-machine.ps1"
if not exist "%PS1%" (
    echo Missing switch-machine.ps1 next to this file.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
if errorlevel 9009 (
    echo.
    echo PowerShell not found on this machine. Please ask IT to enable it.
    pause
)
