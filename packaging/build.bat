@echo off
rem Build NovaTube.exe (one-file). Pass --onedir for the faster-starting one-folder build.
setlocal
cd /d "%~dp0.."
if /I "%~1"=="--onedir" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1" -OneDir
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build.ps1"
)
endlocal
