@echo off
REM Builds the RadarLink release: installer, signed update package and portable zip (in release\).
REM Needs: python -m pip install pyinstaller   and the release signing key (see build_release.py).
cd /d "%~dp0"
python build_release.py %* || (pause & exit /b 1)
pause
