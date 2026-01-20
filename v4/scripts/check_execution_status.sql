-- Quick check for today's executions at 10:05 AM ET
-- Run: sqlite3 /home/bigballs/project/bot/db/sentiment_data.db < check_execution_status.sql

.mode column
.headers on

SELECT '=== TODAY EXECUTIONS ===' as info;
SELECT
    execution_id,
    execution_date,
    symbol,
    strategy_type,
    total_premium,
    created_at
FROM strategy_executions
WHERE execution_date = DATE('now')
ORDER BY created_at DESC;

SELECT '';
SELECT '=== OPTION LEGS ===' as info;
SELECT
    leg_id,
    execution_id,
    action,
    right,
    strike,
    premium,
    exit_price,
    exit_date
FROM option_legs
WHERE execution_id IN (
    SELECT execution_id FROM strategy_executions
    WHERE execution_date = DATE('now')
)
ORDER BY execution_id, leg_number;

SELECT '';
SELECT '=== FILLED LEGS COUNT ===' as info;
SELECT
    COUNT(*) as total_legs,
    SUM(CASE WHEN exit_price IS NOT NULL THEN 1 ELSE 0 END) as filled_legs,
    SUM(CASE WHEN exit_price IS NULL THEN 1 ELSE 0 END) as unfilled_legs
FROM option_legs
WHERE execution_id IN (
    SELECT execution_id FROM strategy_executions
    WHERE execution_date = DATE('now')
);
