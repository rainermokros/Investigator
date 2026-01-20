#!/bin/bash
# Setup cron job to fetch daily option snapshots
# Runs Monday-Friday at 9:40 AM ET

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/fetch_daily_option_snapshots.py"
LOG_FILE="$SCRIPT_DIR/daily_snapshot_cron.log"

# Verify script exists
if [ ! -f "$PYTHON_SCRIPT" ]; then
    echo "Error: Script not found at $PYTHON_SCRIPT"
    exit 1
fi

# Create cron entry
# Mon-Fri 9:40 AM -> 40 9 * * 1-5
CRON_ENTRY="40 9 * * 1-5 cd $SCRIPT_DIR && /usr/bin/python3 $PYTHON_SCRIPT >> $LOG_FILE 2>&1"

echo "Setting up cron job..."
echo "Script: $PYTHON_SCRIPT"
echo "Schedule: Mon-Fri 9:40 AM"
echo "Log file: $LOG_FILE"
echo ""

# Check if cron entry already exists
if crontab -l 2>/dev/null | grep -q "fetch_daily_option_snapshots.py"; then
    echo "Cron job already exists. Removing old entry..."
    crontab -l 2>/dev/null | grep -v "fetch_daily_option_snapshots.py" | crontab -
fi

# Add new cron entry
(crontab -l 2>/dev/null; echo "$CRON_ENTRY") | crontab -

echo "✓ Cron job installed successfully!"
echo ""
echo "Current crontab:"
crontab -l | grep -E "fetch_daily_option_snapshots|# m h"
echo ""
echo "To view logs: tail -f $LOG_FILE"
