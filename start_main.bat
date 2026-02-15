@echo off
echo === Screen Time Setter - MAIN RUN ===
echo.
echo Starting listener (no outbound batch on startup).
echo Press Ctrl+C to stop.
echo.
python screentime_runner.py --listen-only
pause
