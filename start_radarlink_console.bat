@echo off
REM Command-line mode (no window). Change DEVICE to the capture card number.
set DEVICE=1
python "%~dp0radarlink_server.py" --device %DEVICE% --width 1280 --height 1024 --fps 5 --timestamp --user radar --password changeme --save-dir "%~dp0radar_log"
pause
