@echo off
cd /d "%~dp0"
python ruffy_campaign_manager.py
if errorlevel 1 (
  echo.
  echo Could not start. Install Python 3.10+ and enable "Add Python to PATH".
  pause
)
