@echo off
call "%~dp0capture-tickmill.cmd" observe
exit /b %errorlevel%
