@echo off
setlocal
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":8766 .*LISTENING"') do taskkill /PID %%P /F >nul
echo Customer system backend stopped.
