@echo off
@rem SPDX-License-Identifier: Apache-2.0
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================================
echo   EggAIOS CLI Console - Environment Preflight Check
echo ============================================================
where git >nul 2>&1 && (for /f "delims=" %%v in ('git --version') do echo [OK] %%v) || (echo [MISSING] git is required. Install from https://git-scm.com/download/win)
py -3.12 --version >nul 2>&1 && (for /f "delims=" %%v in ('py -3.12 --version') do echo [OK] %%v) || (echo [MISSING] Python 3.12 x64 with py launcher is required.)
where node >nul 2>&1 && (for /f "delims=" %%v in ('node -v') do echo [OK] Node.js %%v) || (echo [OPTIONAL] Node.js not found on PATH - needed for optional npm-based CLIs.)
echo.
echo Checking optional official AI CLIs (you sign in with YOUR OWN account):
where codex >nul 2>&1 && echo [FOUND] codex CLI || echo [INFO] codex CLI not on PATH (optional)
where claude >nul 2>&1 && echo [FOUND] claude CLI || echo [INFO] claude CLI not on PATH (optional)
if exist ".local\bin\agy.exe" (echo [FOUND] local agy CLI) else (where agy >nul 2>&1 && echo [FOUND] agy CLI || echo [INFO] agy CLI not installed yet)
echo ============================================================
exit /b 0
