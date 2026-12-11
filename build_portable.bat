@echo off
REM Builds a copy-and-run RadarLink folder (no Python needed on the target PC).
REM Needs: python -m pip install pyinstaller
cd /d "%~dp0"
python -m PyInstaller --noconfirm --windowed --onedir --name RadarLink ^
  --hidden-import serial.tools.list_ports --exclude-module pyvirtualcam ^
  --workpath build --specpath build --distpath portable radarlink_gui.py || (pause & exit /b 1)
copy /y LICENSE portable\RadarLink\LICENSE.txt >nul
echo.
echo Done: portable\RadarLink - add the firewall .bat and READ ME FIRST.txt, then zip and copy it.
pause
