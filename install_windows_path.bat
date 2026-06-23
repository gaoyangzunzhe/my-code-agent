@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "VENV_SCRIPTS=%SCRIPT_DIR%\.venv\Scripts"
set "CLI_EXE=%VENV_SCRIPTS%\my-code-agent.exe"

echo [my-code-agent] Windows PATH installer
echo.

if not exist "%VENV_SCRIPTS%" (
    echo [ERROR] Missing virtual environment scripts directory:
    echo         %VENV_SCRIPTS%
    echo.
    echo Please create the virtual environment and install the project first.
    echo Example:
    echo     python -m venv .venv
    echo     .\.venv\Scripts\python.exe -m pip install -e .
    echo.
    pause
    exit /b 1
)

if not exist "%CLI_EXE%" (
    echo [ERROR] Missing CLI executable:
    echo         %CLI_EXE%
    echo.
    echo Please install the project into this virtual environment first.
    echo Example:
    echo     .\.venv\Scripts\python.exe -m pip install -e .
    echo.
    pause
    exit /b 1
)

echo Adding this directory to the current user PATH:
echo     %VENV_SCRIPTS%
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$target = [System.IO.Path]::GetFullPath('%VENV_SCRIPTS%');" ^
  "$raw = (Get-ItemProperty -Path 'HKCU:\Environment' -Name Path -ErrorAction SilentlyContinue).Path;" ^
  "$parts = New-Object System.Collections.Generic.List[string];" ^
  "if (-not [string]::IsNullOrWhiteSpace($raw)) { foreach ($item in ($raw -split ';')) { if (-not [string]::IsNullOrWhiteSpace($item)) { $parts.Add($item.Trim()) } } }" ^
  "$alreadyExists = $false;" ^
  "foreach ($item in $parts) { try { $normalizedItem = [System.IO.Path]::GetFullPath($item) } catch { $normalizedItem = $item.Trim() } if ($normalizedItem -eq $target) { $alreadyExists = $true; break } }" ^
  "if ($alreadyExists) { Write-Host 'PATH already contains target directory.'; exit 0 }" ^
  "$parts.Add($target);" ^
  "$newPath = [string]::Join(';', $parts);" ^
  "Set-ItemProperty -Path 'HKCU:\Environment' -Name Path -Value $newPath;" ^
  "[Environment]::SetEnvironmentVariable('Path', $newPath, 'User');" ^
  "Write-Host 'User PATH updated successfully.'"

if errorlevel 1 (
    echo.
    echo [ERROR] Failed to update user PATH.
    echo Please run this script from a normal user session with permission to update your user environment.
    echo.
    pause
    exit /b 1
)

echo.
echo Done.
echo Open a NEW terminal window and run:
echo     my-code-agent
echo.
pause
