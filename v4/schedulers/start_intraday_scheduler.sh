#!/bin/bash
#
# Start Intraday Scheduler Wrapper Script
#
# This script activates the virtual environment (if exists) and starts
# the intraday scheduler with proper logging and error handling.
#
# Usage:
#   ./start_intraday_scheduler.sh [--test] [--force]
#
# Logs are written to logs/intraday_scheduler_YYYYMMDD.log

set -e  # Exit on error

# Project root directory
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"
echo "Working directory: $PROJECT_ROOT"

# Activate virtual environment if it exists
if [ -d "venv" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
else
    echo "No virtual environment found, using system Python"
fi

# Create logs directory if it doesn't exist
mkdir -p logs

# Generate log filename with today's date
LOG_DATE=$(date +%Y%m%d)
LOG_FILE="logs/intraday_scheduler_${LOG_DATE}.log"

# Parse command line arguments
ARGS=""
for arg in "$@"; do
    ARGS="$ARGS $arg"
done

echo "Starting intraday scheduler..."
echo "Log file: $PROJECT_ROOT/$LOG_FILE"
echo "Arguments: $ARGS"
echo "---"

# Run the scheduler with logging
# Note: The scheduler itself logs to /tmp/intraday_scheduler.log
# This script captures stdout/stderr to the dated log file
python3 v4/schedulers/intraday_scheduler.py $ARGS 2>&1 | tee -a "$LOG_FILE"

EXIT_CODE=${PIPESTATUS[0]}

echo "---"
echo "Scheduler exited with code $EXIT_CODE"
exit $EXIT_CODE
