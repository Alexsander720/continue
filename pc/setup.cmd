@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
set "continue_result=%ERRORLEVEL%"
if not "%continue_result%"=="0" echo Setup did not finish. The message above says why.
pause
exit /b %continue_result%
