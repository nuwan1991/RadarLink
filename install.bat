@echo off
echo === RadarLink installer ===
where python >nul 2>nul || (echo Python not found. Install from https://www.python.org/downloads/ and tick "Add Python to PATH". & pause & exit /b 1)
python -m pip install --upgrade pip
python -m pip install -r "%~dp0requirements.txt"
netsh advfirewall firewall add rule name="RadarLink 8080" dir=in action=allow protocol=TCP localport=8080
echo.
echo Capture devices found:
python "%~dp0radarlink_server.py" --list
echo.
echo Done. Edit start_radarlink.bat to set the device number, then run it.
pause
