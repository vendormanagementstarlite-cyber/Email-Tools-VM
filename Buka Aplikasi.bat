@echo off
title Email Massal - biarkan jendela ini terbuka
cd /d "%~dp0"
py app.py
if errorlevel 1 pause
