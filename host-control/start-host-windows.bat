@echo off
setlocal
cd /d "%~dp0"

if exist "%~dp0python\pythonw.exe" (
  if exist "%~dp0windows_host_console.py" (
    "%~dp0python\python.exe" "%~dp0windows_host_console.py"
    goto :eof
  )
  "%~dp0python\pythonw.exe" "%~dp0host_control.py"
  goto :eof
)

if exist "%~dp0python\python.exe" (
  if exist "%~dp0windows_host_console.py" (
    "%~dp0python\python.exe" "%~dp0windows_host_console.py"
    goto :eof
  )
  "%~dp0python\python.exe" "%~dp0host_control.py"
  goto :eof
)

where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  py -3 host_control.py
  goto :eof
)

where python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  python host_control.py
  goto :eof
)

echo Python 3 is required. Install Python from python.org and run this file again.
pause
