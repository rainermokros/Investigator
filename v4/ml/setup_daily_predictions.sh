#!/bin/bash
# Daily ML Predictions Cron Job Setup
# This script sets up a cron job to run the production pipeline daily after market close

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
LOG_DIR="$PROJECT_ROOT/logs"

# Create logs directory if it doesn't exist
mkdir -p "$LOG_DIR"

# Cron job: Run Monday-Friday at 4:30 PM ET (16:30) - after market close
# Format: minute hour day month day-of-week command
CRON_ENTRY="30 16 * * 1-5 cd $PROJECT_ROOT && /usr/bin/python3 v4/ml/run_production_pipeline.py --symbols SPY,QQQ,IWM >> $LOG_DIR/daily_predictions_\$(date +\%Y\%m\%d).log 2>&1"

echo "=========================================="
echo "Daily ML Predictions - Cron Job Setup"
echo "=========================================="
echo ""
echo "Project Root: $PROJECT_ROOT"
echo "Log Directory: $LOG_DIR"
echo ""

# Check if cron job already exists
if crontab -l 2>/dev/null | grep -q "run_production_pipeline.py"; then
    echo "⚠️  Cron job already exists!"
    echo ""
    echo "Current cron job:"
    crontab -l | grep "run_production_pipeline.py"
    echo ""
    read -p "Do you want to replace it? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        # Remove existing cron job
        crontab -l | grep -v "run_production_pipeline.py" | crontab -
        echo "✅ Removed existing cron job"
    else
        echo "❌ Aborted"
        exit 0
    fi
fi

# Add new cron job
(crontab -l 2>/dev/null; echo "$CRON_ENTRY") | crontab -

echo "✅ Cron job installed successfully!"
echo ""
echo "Cron Job Details:"
echo "  Schedule: Monday-Friday at 4:30 PM ET (after market close)"
echo "  Command:  v4/ml/run_production_pipeline.py --symbols SPY,QQQ,IWM"
echo "  Logs:     $LOG_DIR/daily_predictions_YYYYMMDD.log"
echo ""
echo "To view cron jobs: crontab -l"
echo "To remove cron job: crontab -e (delete the line manually)"
echo ""
echo "Test run (dry-run):"
echo "  cd $PROJECT_ROOT"
echo "  python3 v4/ml/run_production_pipeline.py --symbols SPY --dry-run"
echo ""
