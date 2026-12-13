@echo off
@rem SPDX-License-Identifier: Apache-2.0
setlocal
cd /d "%~dp0"
where git >nul 2>&1 || exit /b 1
if not exist ".local\venv\Scripts\python.exe" py -3.12 -m venv ".local\venv"
if not exist ".local\venv\Scripts\python.exe" exit /b 1
".local\venv\Scripts\python.exe" -m pip install --only-binary=:all: --require-hashes -r requirements.lock
if errorlevel 1 exit /b %errorlevel%
".local\venv\Scripts\python.exe" tools\install_clis.py
exit /b %errorlevel%
