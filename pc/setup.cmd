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
rem SHIFT does not change %%*. Rebuild both CLI routes one argument at a time.
set "forward="
:next
if [%1]==[] goto run
if /i "%~1"=="--cli" goto skip
set "arg=%~1"
rem A single final backslash escapes the closing quote in native argv parsing.
rem Keep an already escaped pair from callers such as subprocess.list2cmdline.
if "%arg:~-1%"=="\" if not "%arg:~-2%"=="\\" set "arg=%arg%\"
set forward=%forward% "%arg%"
:skip
shift /1
goto next

:run
"%powershell%" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %forward%
exit /b %ERRORLEVEL%
