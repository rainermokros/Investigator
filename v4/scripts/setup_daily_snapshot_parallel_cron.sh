#!/bin/bash
# Setup cron job to fetch daily option snapshots - PARALLEL DYNAMIC VERSION
# Runs Monday-Friday at 9:20 AM ET (40 minutes before strategy building at 10:00 AM)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_SCRIPT="$SCRIPT_DIR/fetch_daily_option_snapshots_parallel.py"
LOG_FILE="$SCRIPT_DIR/daily_snapshot_parallel_cron.log"

# Verify script exists
if [ ! -f "$PYTHON_SCRIPT" ]; then
    echo "Error: Script not found at $PYTHON_SCRIPT"
    exit 1
fi

# Create cron entry
# Mon-Fri 9:20 AM -> 20 9 * * 1-5
CRON_ENTRY="20 9 * * 1-5 cd $SCRIPT_DIR && /usr/bin/python3 $PYTHON_SCRIPT >> $LOG_FILE 2>&1"

echo "Setting up PARALLEL DYNAMIC cron job..."
echo "Script: $PYTHON_SCRIPT"
echo "Schedule: Mon-Fri 9:20 AM (40 min before 10:00 AM strategy building)"
echo "Strike selection: DYNAMIC delta-based (stops at |delta| > 0.7)"
echo "Processing: Parallel/async with semaphore (50 concurrent)"
echo "Log file: $LOG_FILE"
echo ""

# Check if cron entry already exists
if crontab -l 2>/dev/null | grep -q "fetch_daily_option_snapshots"; then
    echo "Cron job already exists. Removing old entries..."
    crontab -l 2>/dev/null | grep -v "fetch_daily_option_snapshots" | crontab -
fi

# Add new cron entry
(crontab -l 2>/dev/null; echo "$CRON_ENTRY") | crontab -

echo "✓ Cron job installed successfully!"
echo ""
echo "Current crontab:"
crontab -l | grep -E "fetch_daily_option_snapshots|# m h"
echo ""
echo "To view logs: tail -f $LOG_FILE"
echo ""
echo "⏱️  Timeline:"
echo "  9:20 AM - Fetch option snapshots (PARALLEL, DYNAMIC strike selection)"
echo "           ├─ Dynamic delta-based selection (stops at |delta| > 0.7)"
echo "           ├─ Parallel processing (50 concurrent requests)"
echo "           └─ Completes in ~2-3 minutes"
echo "  9:23 AM - Snapshots complete"
echo "  9:30 AM - Market opens"
echo "  10:00 AM - Build strategies with FRESH, OPTIMIZED data"
echo ""
echo "💡 Benefits:"
echo "  ✓ Adapts to market conditions (low/high volatility)"
echo "  ✓ No wasted data (stops at |delta| > 0.7)"
echo "  ✓ Covers all trading deltas (IC: ±0.15, CS: +0.20, PS: -0.20)"
echo "  ✓ Efficient storage and API usage"
