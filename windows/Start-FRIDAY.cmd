@echo off
setlocal
title FRIDAY Desktop Preview
cd /d "%~dp0"
if not exist "runtime\python.exe" (
  echo Missing bundled Windows runtime. Extract the entire FRIDAY ZIP first.
  pause
  exit /b 1
)
"runtime\python.exe" "windows\launch.py"
if errorlevel 1 (
  echo FRIDAY could not start. Read the error above.
  pause
  exit /b 1
)
