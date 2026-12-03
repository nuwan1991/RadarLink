@echo off
REM Opens the RadarLink configuration and preview window
cd /d "%~dp0"
start "" pythonw "%~dp0radarlink_gui.py"
