@echo off
setlocal
rem Uses the same private FRIDAY account, with OpenUltron's local text engine.
set "FRIDAY_PROVIDER=openultron"
set "FRIDAY_MODEL=qwen2.5:1.5b"
set "FRIDAY_OLLAMA_URL=http://127.0.0.1:11434"
set "FRIDAY_OPENULTRON_VOICE_ENABLED=true"
set "FRIDAY_OPENULTRON_PILOT_ENABLED=true"
call "%~dp0Start-FRIDAY.cmd"
