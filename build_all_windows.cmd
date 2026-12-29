@echo off
cd /d "%~dp0"
py -3.12 tools\build.py
exit /b %errorlevel%
