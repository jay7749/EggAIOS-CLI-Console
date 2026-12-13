@echo off
@rem SPDX-License-Identifier: Apache-2.0
setlocal
cd /d "%~dp0"
if not exist ".local\venv\Scripts\python.exe" (
  call INSTALL.cmd
  if errorlevel 1 exit /b 1
)
if not exist ".local\venv\Scripts\python.exe" exit /b 1
".local\venv\Scripts\python.exe" control.py update "%~1"
exit /b %errorlevel%
