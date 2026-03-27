@echo off
title Archiver - Environment Setup
echo.
echo  ============================================================
echo   Archiver Environment Setup
echo  ============================================================
echo.
echo  This will create a Python virtual environment and install
echo  all dependencies for the Archiver website and backend.
echo.
echo  Press any key to continue, or Ctrl+C to cancel.
pause >nul
echo.

python scripts\setup_environment.py

echo.
pause
