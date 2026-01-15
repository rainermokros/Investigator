#!/bin/bash
###############################################################################
# V4 Trading Bot - Startup Script
# Run this script at 8:00 AM ET before market open
###############################################################################

set -e  # Exit on error

BOT_DIR="/home/bigballs/project/bot"
cd "$BOT_DIR"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║         V4 TRADING BOT - STARTING UP                          ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

###############################################################################
# 8:00 AM - Step 1: Check IB Gateway
###############################################################################
echo "📡 [8:00 AM] Step 1: Checking IB Gateway..."
if nc -z 127.0.0.1 4002 2>/dev/null; then
    echo "   ✅ IB Gateway is running on port 4002"
else
    echo "   ❌ ERROR: IB Gateway NOT running!"
    echo "   Please start IB Gateway Paper Trading on port 4002"
    echo "   Then run this script again."
    exit 1
fi
echo ""

###############################################################################
# 8:15 AM - Step 2: Update Market Data
###############################################################################
echo "📊 [8:15 AM] Step 2: Updating market data..."
python3 v4/scripts/refresh_market_data.py --update-db
echo "   ✅ Market data updated"
echo ""

###############################################################################
# 8:30 AM - Step 3: Generate ML Predictions
###############################################################################
echo "🤖 [8:30 AM] Step 3: Generating ML predictions..."
python3 v4/ml/run_production_pipeline.py
echo "   ✅ ML predictions generated"
echo ""

###############################################################################
# 9:00 AM - Step 4: Start Dashboard
###############################################################################
echo "📋 [9:00 AM] Step 4: Starting Streamlit dashboard..."
echo "   Dashboard will be available at: http://localhost:8501"
echo "   Keep this terminal window open"
echo ""
streamlit run v4/dashboard/app.py --server.port 8501 &
DASHBOARD_PID=$!
echo "   ✅ Dashboard started (PID: $DASHBOARD_PID)"
echo ""

###############################################################################
# Save PID for later
###############################################################################
echo "$DASHBOARD_PID" > /tmp/v4_dashboard.pid
echo "📝 Dashboard PID saved to /tmp/v4_dashboard.pid"

echo ""
echo "╔════════════════════════════════════════════════════════════════╗"
echo "║         READY FOR TRADING!                                      ║"
echo "╠════════════════════════════════════════════════════════════════╣"
echo "║                                                                ║"
echo "║  Next Steps (Manual):                                          ║"
echo "║  1. Open browser: http://localhost:8501                        ║"
echo "║  2. Go to '📋 Planned Orders' page                             ║"
echo "║  3. At 9:35 AM: Click '⚡ Execute All Strategies'              ║"
echo "║  4. In new terminal: python3 v4/scripts/monitor_tp_sl.py --force║"
echo "║                                                                ║"
echo "╚════════════════════════════════════════════════════════════════╝"
