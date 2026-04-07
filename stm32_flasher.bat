@echo off
setlocal

:: Log the raw input received (even if empty)
echo 🔍 Raw input received: "%~1" >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"

:: Validate input
if "%~1"=="" (
    echo ❌ ERROR: No firmware file received from the browser! >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"
    exit /b 1
)

:: Extract the firmware file path by removing the "stmflasher://" prefix
set "url=%~1"
set "url=%url:stmflasher://=%"

:: Log the extracted path before further modifications
echo 🔍 Extracted before cleanup: "%url%" >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"

:: Remove unwanted characters (like quotes)
set "url=%url:"=%"

:: Fix invalid path formats (replace forward slashes with backslashes)
set "url=%url:/=\%"

:: Log final extracted path
echo 🔥 Final extracted file path: "%url%" >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"

:: Check if the extracted path is empty after cleanup
if "%url%"=="" (
    echo ❌ ERROR: Final extracted path is empty! >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"
    exit /b 1
)

:: Run Python script silently using pythonw.exe
echo 🚀 Running Python script... >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt"
start /B pythonw "%LOCALAPPDATA%\STMFlasher\stm32_flasher.py" "%url%" >> "%LOCALAPPDATA%\STMFlasher\stmflasher_log.txt" 2>&1
exit
