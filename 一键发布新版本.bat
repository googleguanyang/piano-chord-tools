@echo off
chcp 65001 >nul
title 钢琴和弦工具集 · 一键自检并发布新版本
cd /d "%~dp0"
python scripts\release.py
echo.
pause
