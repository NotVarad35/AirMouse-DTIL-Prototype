@echo off
rem Builds AirMouse.exe into the dist folder (run once, needs Python on PATH).
pip install pyinstaller pyserial
pyinstaller --onefile --windowed --name AirMouse airmouse_gui.py
echo.
echo Done: dist\AirMouse.exe
pause
