@echo off
chcp 65001 >nul
rem 跑一个账号的每周刷课轮。用法: run_weekly.cmd [账号别名]   不带参数 = student
cd /d "%~dp0"
set "ACC=%~1"
if "%ACC%"=="" set "ACC=student"
if not exist "accounts\%ACC%" mkdir "accounts\%ACC%"
.venv\Scripts\python.exe -u -X utf8 weekly_job.py --account %ACC% >> "accounts\%ACC%\weekly_out.log" 2>&1
