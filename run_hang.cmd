@echo off
chcp 65001 >nul
rem 挂课程页时长。用法: run_hang.cmd [账号别名] [分钟数]
rem   不带参数 = student 30 分钟
rem   只有数字一个参数 = 该分钟数 + 默认账号（兼容旧调用 run_hang.cmd 30）
cd /d "%~dp0"
set "ACC=%~1"
set "MIN=%~2"
if "%ACC%"=="" goto :default
echo %ACC%| findstr /r "^[0-9][0-9]*$" >nul
if errorlevel 1 goto :havesalias
set "MIN=%ACC%"
set "ACC=student"
goto :run
:havesalias
if "%MIN%"=="" set "MIN=30"
goto :run
:default
set "ACC=student"
set "MIN=30"
:run
if not exist "accounts\%ACC%" mkdir "accounts\%ACC%"
.venv\Scripts\python.exe -u -X utf8 hang_time.py --account %ACC% --minutes %MIN% --reload 15 --target-24h --max-minutes 600 >> "accounts\%ACC%\hang_out.log" 2>&1
