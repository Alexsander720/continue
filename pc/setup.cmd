@echo off
setlocal DisableDelayedExpansion
set "powershell=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not [%1]==[] goto cli

"%powershell%" -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0Continue-Setup.ps1"
set "continue_result=%ERRORLEVEL%"
if "%continue_result%"=="0" exit /b 0
echo Could not open Continue? Setup. See the error above or run setup.cmd --cli in a console.
pause
exit /b %continue_result%

:cli
rem SHIFT does not change %%*. Rebuild only when removing a standalone --cli.
set "forward="
set "strip="
:next
if [%1]==[] goto run
if /i "%~1"=="--cli" set "strip=1"
if /i not "%~1"=="--cli" set forward=%forward% %1
shift /1
goto next

:run
if defined strip goto stripped
"%powershell%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
exit /b %ERRORLEVEL%
:stripped
"%powershell%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %forward%
exit /b %ERRORLEVEL%
