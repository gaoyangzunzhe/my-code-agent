@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

echo [my-code-agent] Windows setup
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python was not found in PATH.
    echo Please install Python 3.10+ first.
    echo.
    pause
    exit /b 1
)

if not exist "%SCRIPT_DIR%\.venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv "%SCRIPT_DIR%\.venv"
    if errorlevel 1 (
        echo.
        echo [ERROR] Failed to create virtual environment.
        echo.
        pause
        exit /b 1
    )
)

echo Installing package in editable mode...
"%SCRIPT_DIR%\.venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to upgrade pip.
    echo.
    pause
    exit /b 1
)

"%SCRIPT_DIR%\.venv\Scripts\python.exe" -m pip install -e "%SCRIPT_DIR%"
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to install project.
    echo.
    pause
    exit /b 1
)

echo.
echo Setup completed.
echo.
echo Optional next step:
echo     Double-click install_windows_path.bat
echo.
echo After that, open a NEW terminal and run:
echo     my-code-agent
echo.
pause
