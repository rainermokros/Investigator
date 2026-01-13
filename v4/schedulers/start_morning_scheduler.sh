#!/bin/bash
#
# Morning Scheduler Startup Script
#
# This script is intended to be run from cron to execute the morning
# data collection scheduler with proper environment setup and logging.
#
# Cron configuration example:
#   0 9 * * 1-5 /path/to/project/v4/schedulers/start_morning_scheduler.sh
#
# This runs Monday-Friday at 9:00 AM ET.
#

set -e  # Exit on error

# Project directory (absolute path)
PROJECT_DIR="/home/bigballs/project/bot"

# Log directory
LOG_DIR="${PROJECT_DIR}/logs"

# Create log directory if it doesn't exist
mkdir -p "${LOG_DIR}"

# Log file with date stamp
LOG_FILE="${LOG_DIR}/morning_scheduler_$(date +%Y%m%d).log"

# Python interpreter
PYTHON="python3"

# Change to project directory
cd "${PROJECT_DIR}"

# Activate virtual environment if it exists
if [ -f "venv/bin/activate" ]; then
    echo "Activating virtual environment..."
    source venv/bin/activate
fi

# Run the morning scheduler
echo "Starting morning scheduler at $(date)" | tee -a "${LOG_FILE}"
echo "========================================" | tee -a "${LOG_FILE}"

# Run scheduler and capture output
if ${PYTHON} v4/schedulers/morning_scheduler.py 2>&1 | tee -a "${LOG_FILE}"; then
    EXIT_CODE=0
    STATUS="SUCCESS"
else
    EXIT_CODE=$?
    STATUS="FAILED"

    # Optional: Send email notification on failure
    # Uncomment and configure the line below to enable email alerts
    # mail -s "Morning Scheduler FAILED" your_email@example.com < "${LOG_FILE}"
fi

echo "========================================" | tee -a "${LOG_FILE}"
echo "Morning scheduler ${STATUS} at $(date) with exit code ${EXIT_CODE}" | tee -a "${LOG_FILE}"
echo "" | tee -a "${LOG_FILE}"

# Log rotation: keep last 30 days
find "${LOG_DIR}" -name "morning_scheduler_*.log" -type f -mtime +30 -delete

exit ${EXIT_CODE}
