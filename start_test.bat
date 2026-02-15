@echo off
echo === Screen Time Setter - TEST MODE ===
echo.
echo This will send openers to the FIRST lead only and reset their status.
echo Press Ctrl+C to stop the listener.
echo.
python screentime_runner.py --test 1 --reset
pause
