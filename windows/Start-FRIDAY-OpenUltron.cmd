@echo off
setlocal
rem Uses the same private FRIDAY account, with OpenUltron's local text engine.
set "FRIDAY_PROVIDER=openultron"
set "FRIDAY_MODEL=qwen2.5:1.5b"
set "FRIDAY_OLLAMA_URL=http://127.0.0.1:11434"
set "FRIDAY_FREEFALL_EXECUTION_POINTER_ENABLED=true"
set "FRIDAY_FREEFALL_TEACH_ENABLED=true"
set "FRIDAY_OPENULTRON_QUICK_TOOLS_ENABLED=true"
set "FRIDAY_OPENULTRON_VOICE_ENABLED=true"
set "FRIDAY_OPENULTRON_PILOT_ENABLED=true"
if exist "%~dp0windows\local-ai-runtime.json" (
  "%~dp0runtime\python.exe" "%~dp0windows\launch_local_ai.py"
  if errorlevel 1 (
    echo FRIDAY local AI setup could not start. Check the message above.
    pause
    exit /b 1
  )
) else (
  call "%~dp0Start-FRIDAY.cmd"
)
