@echo off
@rem SPDX-License-Identifier: Apache-2.0
setlocal
cd /d "%~dp0"
if not exist ".local\venv\Scripts\python.exe" (
  if exist ".local\service.json" (
    py -3.12 control.py stop
    exit /b
  )
  echo EGG service is stopped.
  exit /b 0
)
if not exist ".local\venv\Scripts\python.exe" exit /b 1
".local\venv\Scripts\python.exe" control.py stop
exit /b %errorlevel%
