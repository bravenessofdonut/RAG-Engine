@echo off
py -3.12 "%~dp0start.py" %*
exit /b %errorlevel%
