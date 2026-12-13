@echo off
@rem SPDX-License-Identifier: Apache-2.0
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Stopping EggAIOS CLI Console if running...
call STOP.cmd
echo.
echo Safe Uninstall Options:
echo  - Your user data, project memory, and local venv live ONLY inside .local\ in this folder.
echo  - No system-wide registry entries or global background services were modified.
echo  - To keep your data and only remove the virtual environment: delete .local\venv
echo  - To completely uninstall: delete this entire folder after backing up .local\state if needed.
echo.
set /p CONFIRM="Remove .local\venv now? (y/N): "
if /i "%CONFIRM%"=="y" (
  if exist ".local\venv" rmdir /s /q ".local\venv"
  echo Removed .local\venv. Your .local\state data was preserved.
) else (
  echo Cancelled. No files were deleted.
)
exit /b 0
