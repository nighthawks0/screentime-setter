#!/bin/bash
echo "=== Screen Time Setter - TEST MODE ==="
echo ""
echo "This will send openers to the FIRST lead only and reset their status."
echo "Press Ctrl+C to stop the listener."
echo ""

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Determine Python command
if [ -d "venv" ]; then
    python screentime_runner.py --test 1 --reset
elif command -v python3 &> /dev/null; then
    python3 screentime_runner.py --test 1 --reset
else
    python screentime_runner.py --test 1 --reset
fi
