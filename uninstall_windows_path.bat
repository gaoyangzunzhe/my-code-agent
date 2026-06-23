@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
if "%SCRIPT_DIR:~-1%"=="\" set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"
set "VENV_SCRIPTS=%SCRIPT_DIR%\.venv\Scripts"

echo [my-code-agent] Windows PATH uninstaller
echo.
echo Removing this directory from the current user PATH:
echo     %VENV_SCRIPTS%
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$target = [System.IO.Path]::GetFullPath('%VENV_SCRIPTS%');" ^
  "$raw = (Get-ItemProperty -Path 'HKCU:\Environment' -Name Path -ErrorAction SilentlyContinue).Path;" ^
  "if ([string]::IsNullOrWhiteSpace($raw)) { Write-Host 'User PATH is already empty.'; exit 0 }" ^
  "$parts = New-Object System.Collections.Generic.List[string];" ^
  "foreach ($item in ($raw -split ';')) { if (-not [string]::IsNullOrWhiteSpace($item)) { $parts.Add($item.Trim()) } }" ^
  "$filtered = New-Object System.Collections.Generic.List[string];" ^
  "foreach ($item in $parts) { try { $normalizedItem = [System.IO.Path]::GetFullPath($item) } catch { $normalizedItem = $item.Trim() } if ($normalizedItem -ne $target) { $filtered.Add($item) } }" ^
  "$newPath = [string]::Join(';', $filtered);" ^
  "Set-ItemProperty -Path 'HKCU:\Environment' -Name Path -Value $newPath;" ^
  "[Environment]::SetEnvironmentVariable('Path', $newPath, 'User');" ^
  "Write-Host 'User PATH updated successfully.'"

if errorlevel 1 (
    echo.
    echo [ERROR] Failed to update user PATH.
    echo.
    pause
    exit /b 1
)

echo.
echo Done.
echo Open a NEW terminal window for the PATH change to take effect.
echo.
pause
