@echo off
echo === RadarLink installer ===
where python >nul 2>nul || (echo Python not found. Install from https://www.python.org/downloads/ and tick "Add Python to PATH". & pause & exit /b 1)
python -m pip install --upgrade pip
python -m pip install -r "%~dp0requirements.txt"
echo.
echo Optional: virtual camera support (needs OBS Studio as well; RadarLink works without it)
python -m pip install "pyvirtualcam>=0.11" || echo   Virtual camera support was not installed - everything else works normally.
netsh advfirewall firewall add rule name="RadarLink 8080" dir=in action=allow protocol=TCP localport=8080
netsh advfirewall firewall add rule name="RadarLink NMEA 10110" dir=in action=allow protocol=TCP localport=10110
echo.
echo Capture devices found:
python "%~dp0radarlink_server.py" --list
echo.
echo Done. Double-click start_radarlink.bat to open RadarLink.
pause
