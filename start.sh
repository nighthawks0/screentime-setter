#!/bin/bash
echo "=== Screen Time Setter - Production Mode ==="
echo ""
echo "Starting main bot with all leads..."
echo "Press Ctrl+C to stop."
echo ""

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    source venv/bin/activate
fi

# Determine Python command
if [ -d "venv" ]; then
    python screentime_runner.py
elif command -v python3 &> /dev/null; then
    python3 screentime_runner.py
else
    python screentime_runner.py
fi
