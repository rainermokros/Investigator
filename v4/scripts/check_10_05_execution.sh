#!/bin/bash
# Check execution status at 10:05 AM ET
# Run: bash v4/scripts/check_10_05_execution.sh

echo "=========================================="
echo "CHECKING EXECUTION STATUS AT 10:05 AM ET"
echo "=========================================="
echo ""

DB_PATH="/home/bigballs/project/bot/db/sentiment_data.db"

# Check if today is a trading day
echo "1. Checking today's executions..."
sqlite3 "$DB_PATH" "SELECT execution_id, execution_date, symbol, strategy_type, total_premium FROM strategy_executions WHERE execution_date = DATE('now');"

echo ""
echo "2. Checking option legs..."
sqlite3 "$DB_PATH" "SELECT execution_id, action, right, strike, premium, exit_price FROM option_legs WHERE execution_id IN (SELECT execution_id FROM strategy_executions WHERE execution_date = DATE('now'));"

echo ""
echo "3. Filled legs count..."
sqlite3 "$DB_PATH" "SELECT COUNT(*) as total, SUM(CASE WHEN exit_price IS NOT NULL THEN 1 ELSE 0 END) as filled FROM option_legs WHERE execution_id IN (SELECT execution_id FROM strategy_executions WHERE execution_date = DATE('now'));"

echo ""
echo "4. Checking logs..."
tail -20 /home/bigballs/project/bot/v5/logs/rule_based_entry.log 2>/dev/null || echo "Log file empty or not found"

echo ""
echo "=========================================="
echo "STATUS CHECK COMPLETE"
echo "=========================================="
