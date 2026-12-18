@echo off
where py >nul 2>nul
if errorlevel 1 (
    python "%~dp0Source code\start-system.pyw"
) else (
    py -3 "%~dp0Source code\start-system.pyw"
)
if errorlevel 1 pause
