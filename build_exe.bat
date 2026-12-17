@echo off
:: Builds dist\BatteryReminder.exe (one file, no console window).
:: Needs: py -m pip install pyinstaller
cd /d "%~dp0"
py -m PyInstaller --noconfirm --clean --onefile --noconsole --name BatteryReminder ^
  --icon "%~dp0app_icon.ico" --collect-data customtkinter --hidden-import pystray._win32 ^
  --distpath dist --workpath build\work --specpath build main.py
if errorlevel 1 (echo Build failed. & pause & exit /b 1)
echo.
echo Done: %~dp0dist\BatteryReminder.exe
pause
