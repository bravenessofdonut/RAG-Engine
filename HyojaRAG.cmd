@echo off
cd /d "%~dp0"
call run.cmd --gui
if errorlevel 1 pause
