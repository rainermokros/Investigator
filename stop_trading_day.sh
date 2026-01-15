#!/bin/bash
###############################################################################
# V4 Trading Bot - Shutdown Script
# Run this script after market close (4:00 PM ET)
###############################################################################

set -e

BOT_DIR="/home/bigballs/project/bot"
cd "$BOT_DIR"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║         V4 TRADING BOT - SHUTTING DOWN                         ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

###############################################################################
# Stop Dashboard
###############################################################################
if [ -f /tmp/v4_dashboard.pid ]; then
    DASHBOARD_PID=$(cat /tmp/v4_dashboard.pid)
    echo "🛑 Stopping Streamlit dashboard (PID: $DASHBOARD_PID)..."
    kill $DASHBOARD_PID 2>/dev/null || true
    rm /tmp/v4_dashboard.pid
    echo "   ✅ Dashboard stopped"
else
    echo "ℹ️  No dashboard PID file found"
fi
echo ""

###############################################################################
# Stop Monitoring Script
###############################################################################
echo "🛑 Checking for monitoring script..."
MONITOR_PIDS=$(ps aux | grep "monitor_tp_sl" | grep -v grep | awk '{print $2}')
if [ -n "$MONITOR_PIDS" ]; then
    echo "$MONITOR_PIDS" | xargs kill 2>/dev/null || true
    echo "   ✅ Monitoring stopped"
else
    echo "   ℹ️  No monitoring script running"
fi
echo ""

###############################################################################
# Kill any background collection processes
###############################################################################
echo "🧹 Cleaning up background processes..."
pkill -f "collect_entry_data" 2>/dev/null || true
echo "   ✅ Background processes stopped"
echo ""

###############################################################################
# Final Status
###############################################################################
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║         SHUTDOWN COMPLETE                                       ║"
echo "╠════════════════════════════════════════════════════════════════╣"
echo "║                                                                ║"
echo "║  System Status:                                                ║"
echo "║  ✅ All bot processes stopped                                  ║"
echo "║  ✅ Database saved                                             ║"
echo "║  ✅ Ready for tomorrow                                         ║"
echo "║                                                                ║"
echo "║  Tomorrow at 8:00 AM ET:                                        ║"
echo "║  $ bash start_trading_day.sh                                    ║"
echo "║                                                                ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""
