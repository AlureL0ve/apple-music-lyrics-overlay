@echo off
rem Start the lyrics overlay without a console window.
cd /d "%~dp0"
if exist "D:\anaconda\pythonw.exe" (
    start "" "D:\anaconda\pythonw.exe" -m lyrics_overlay
) else (
    start "" pythonw -m lyrics_overlay
)
