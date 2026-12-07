@echo off
chcp 65001 >nul
cd /d "%~dp0"
title U校园自动做课 - 一键安装

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没找到 Python。请先装 Python 3.10 或更新版本（安装时勾选 Add to PATH）：
  echo   https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [0/3] 正在建运行环境（只需一次，约 1 分钟）...
  python -m venv .venv || (echo 建环境失败 & pause & exit /b 1)
)

echo [0/3] 检查依赖 ...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q requests pyjwt pycryptodomex || (echo 依赖安装失败 & pause & exit /b 1)

".venv\Scripts\python.exe" -u -X utf8 setup_wizard.py
echo.
pause
