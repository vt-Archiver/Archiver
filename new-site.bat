@echo off
title Archiver - New Website Wizard
echo.

if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe scripts\new_website.py
) else (
    python scripts\new_website.py
)

echo.
pause
