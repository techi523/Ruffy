@echo off
cd /d "%~dp0"
python -m unittest discover -s tests -v
if errorlevel 1 (
  echo.
  echo Tests failed. Install Python 3.10+ and check the output above.
  pause
)
