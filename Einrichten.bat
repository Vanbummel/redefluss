@echo off
rem Richtet Redefluss ein. Einmal doppelklicken, danach ueber Redefluss.lnk starten.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0einrichten.ps1" %*
echo.
pause
