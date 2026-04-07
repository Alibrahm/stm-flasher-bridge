@echo off
setlocal

REM === com0com v2.2.2.0 Port Setup ===
REM Cleans up stale/duplicate virtual ports, then creates COM88 <-> COM99 pair.

set "SetupC=C:\Program Files (x86)\com0com\setupc.exe"

REM Fall back to bundled copy if the installed one is missing
if not exist "%SetupC%" (
    set "SetupC=%localappdata%\STMFlasher\com0com\setupc.exe"
)

if not exist "%SetupC%" (
    echo Error: setupc.exe not found!
    exit /b 1
)

echo Removing any existing virtual port pairs...
"%SetupC%" remove 0 >nul 2>&1
"%SetupC%" remove 1 >nul 2>&1
"%SetupC%" remove 2 >nul 2>&1

echo Installing clean COM88 / COM99 loopback pair...
"%SetupC%" install PortName=COM88 PortName=COM99
if %errorlevel% neq 0 (
    echo Error: Failed to create virtual COM ports!
    exit /b 1
)

echo Virtual COM ports COM88 and COM99 created successfully.
exit /b 0
