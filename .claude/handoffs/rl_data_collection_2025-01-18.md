<original_task>
Implement RL Data Collection to V4/V5 Scripts - Ensure we save ALL necessary data for future ML/RL training

The plan requested:
1. Create RL Logger Module (v4/data/rl_logger.py)
2. Modify Entry Script (v4/scripts/daily_rule_based_entry.py) to log entry decisions
3. Modify V5 Caretaker monitoring loop to log snapshots

Data to collect:
- Entry decisions: State (market conditions), available actions (all 3 strategies evaluated), action taken (which strategy picked), episode ID
- Monitoring snapshots: State (Greeks, P/L, DTE, market conditions), decision (CLOSE/ROLL/HOLD), done flag
- Episode completion: Episode ID, final P/L, outcome, total reward

Total implementation: ~210 lines of code across 3 files
</original_task>

<work_completed>
## 1. Created RL Logger Module

**File: v4/data/rl_logger.py (NEW, ~400 lines)**

Complete RLExperienceLogger class with:
- Database initialization with 3 tables:
  * `rl_entry_decisions`: Entry decisions with state, available actions, action taken
  * `rl_snapshots`: Monitoring snapshots with state and decisions
  * `rl_episodes`: Episode summaries with outcomes and total reward
- Methods:
  * `log_entry_decision()`: Log entry decision with timestamp, symbol, state, available actions, action taken, decision reason, episode_id
  * `link_execution_to_episode()`: Link execution_id to episode_id after successful trade
  * `log_snapshot()`: Log monitoring snapshot with timestamp, episode_id, position_id, state, decision, reward, done flag
  * `close_episode()`: Complete episode with final_pnl and outcome, calculate summary statistics
  * `get_episode_id_for_position()`: Helper to find episode_id from execution_id
  * `get_episode_snapshots()`: Retrieve all snapshots for an episode
  * `get_open_episodes()`: Get all episodes that haven't been closed yet
  * `get_statistics()`: Get RL data collection statistics

Database tables created with indexes on episode_id and execution_id for fast lookups.

## 2. Modified Entry Script

**File: v4/scripts/daily_rule_based_entry.py**

Changes made:
- Added import: `from v4.data.rl_logger import RLExperienceLogger`
- Added helper function `collect_market_state()`:
  * Fetches underlying price using IB Stock ticker
  * Gets implied volatility from ticker.modelGreeks
  * Fetches VIX from VIX index
  * Adds strategy credits to state
  * Adds time features (hour, day_of_week, day_of_month, month)
- Modified `process_symbol()` function:
  * Added `rl_logger: RLExperienceLogger` parameter
  * After selecting best strategy (line ~260):
    - Generate unique episode_id: `{symbol}_{YYYYMMDD_HHMMSS}`
    - Collect market state with price, IV, VIX
    - Prepare available_actions dict with all 3 strategies (IC, CS, PS) including credits and legs summary
    - Prepare action_taken dict with selected strategy details
    - Call `rl_logger.log_entry_decision()` with all data
  * After successful execution (line ~375):
    - Call `rl_logger.link_execution_to_episode(episode_id, execution_id)`
- Modified `main()` function:
  * Initialize `rl_logger = RLExperienceLogger()` after strategy_logger (line ~552)
  * Pass rl_logger to process_symbol calls (line ~560)

## 3. Modified V5 Caretaker

**File: v5/caretaker/caretaker_bot.py**

Changes made:
- Added import: `from v4.data.rl_logger import RLExperienceLogger`
- Modified `CaretakerBot.__init__()`:
  * Initialize `self.rl_logger = RLExperienceLogger(v4_db_path)` after v4_logger (line ~87)
- Modified `_monitor_position()` method:
  * After decision evaluation (line ~310):
    - Get episode_id using `self.rl_logger.get_episode_id_for_position(strategy_id)`
    - If episode_id exists:
      * Prepare state dict with:
        - Greeks: delta, gamma, theta, vega
        - P/L: upl, upl_pct
        - Time: dte, days_in_position
        - Market: underlying price, iv, 1h_change
      * Prepare decision dict with:
        - action, urgency, rule, reason, confidence (1.0 for now)
      * Determine is_done = (decision.action.value == 'CLOSE')
      * Call `self.rl_logger.log_snapshot()` with all data
  * After successful execution (line ~380):
    * If episode_id exists and result.success and decision is CLOSE:
      - Determine outcome: success if upl > 0, failure if upl < 0, breakeven if upl == 0
      - Call `self.rl_logger.close_episode(episode_id, final_pnl=snapshot.upl, outcome=outcome)`

## Testing Completed

All three files compile successfully:
- `python3 -m py_compile v4/data/rl_logger.py` - PASS
- `python3 -m py_compile v4/scripts/daily_rule_based_entry.py` - PASS
- `python3 -m py_compile v5/caretaker/caretaker_bot.py` - PASS

</work_completed>

<work_remaining>
## Testing Phase - Tomorrow at 8:00 AM

The implementation is complete and compiles successfully. Tomorrow's testing should verify:

### 1. Database Table Creation
- Run any script that uses RL logger (daily_rule_based_entry.py or caretaker_bot.py)
- Verify tables are created in db/sentiment_data.db:
  * `rl_entry_decisions`
  * `rl_snapshots`
  * `rl_episodes`
- Check indexes exist on episode_id and execution_id

### 2. Entry Decision Logging Test
- Run `v4/scripts/daily_rule_based_entry.py --dry-run` to test without executing
- Verify entry decisions are logged with:
  * Unique episode_id format
  * Complete market state (price, IV, VIX, strategy_credits, time_features)
  * All 3 strategies in available_actions
  * Selected strategy in action_taken
  * decision_reason = 'highest_net_credit'
- Query database to verify:
  ```sql
  SELECT * FROM rl_entry_decisions ORDER BY decision_id DESC LIMIT 5;
  ```

### 3. Episode Linking Test
- Run actual entry (not dry-run) to generate execution_id
- Verify `link_execution_to_episode()` works:
  ```sql
  SELECT episode_id, execution_id FROM rl_entry_decisions WHERE execution_id IS NOT NULL;
  ```

### 4. Monitoring Snapshot Logging Test
- Start V5 caretaker in dry-run mode
- Verify snapshots are logged every 30s:
  ```sql
  SELECT * FROM rl_snapshots ORDER BY snapshot_id DESC LIMIT 10;
  ```
- Check snapshot data includes:
  * episode_id correctly linked from entry decision
  * position_id matches strategy_execution_id
  * state_json has greeks, pnl, time, market data
  * decision_json has action, urgency, rule, reason
  * done flag is False (position still open)

### 5. Episode Completion Test
- Close a position (manually or let rules trigger)
- Verify episode is closed:
  ```sql
  SELECT * FROM rl_episodes ORDER BY created_at DESC LIMIT 5;
  ```
- Check:
  * final_pnl is updated in rl_entry_decisions
  * outcome is set (success/failure/breakeven)
  * end_time is recorded
  * length (number of snapshots) is calculated

### 6. Statistics Verification
- Call `rl_logger.get_statistics()` to verify:
  * total_entry_decisions count
  * total_snapshots count
  * total_episodes count
  * open_episodes (should be 0 after all close)
  * avg_episode_length
  * avg_reward
  * outcome_distribution

### 7. Integration Testing
- Test full flow: entry → monitoring → close
- Verify episode_id links all records:
  ```sql
  SELECT
    ed.episode_id,
    ed.symbol,
    ed.action_taken_json,
    COUNT(s.snapshot_id) as snapshot_count,
    e.outcome,
    e.final_pnl
  FROM rl_entry_decisions ed
  LEFT JOIN rl_snapshots s ON ed.episode_id = s.episode_id
  LEFT JOIN rl_episodes e ON ed.episode_id = e.episode_id
  GROUP BY ed.episode_id;
  ```

### Files to Monitor During Testing
- v4/data/rl_logger.py - Check for any database errors
- v4/scripts/daily_rule_based_entry.py - Check for entry logging
- v5/caretaker/caretaker_bot.py - Check for snapshot logging
- db/sentiment_data.db - New tables: rl_entry_decisions, rl_snapshots, rl_episodes

### Potential Issues to Watch For
1. JSON serialization errors with complex objects (using `default=str` as fallback)
2. Datetime format mismatches (using isoformat() for storage)
3. Episode_id not found for older positions (get_episode_id_for_position returns None)
4. Missing market data (price, IV, VIX may be None)
5. Database connection issues (using sqlite3.connect())
</work_remaining>

<attempted_approaches>
## Approaches Considered

1. **Helper Functions for Market Data**
   - Initial plan: Use get_underlying_price(), get_implied_volatility(), get_vix() helpers
   - Reality check: These functions don't exist in the codebase
   - Solution: Created `collect_market_state()` function that uses IB Stock tickers directly

2. **Feature Collection for State**
   - Initial plan mentioned "100+ features"
   - Reality: StrategyBuilder only provides basic price/strike data
   - Solution: Collect available data (price, IV, VIX, strategy credits, time features)
   - Future: Can extend state with more features from collect_entry_data.py if needed

3. **Reward Calculation**
   - Initial plan mentioned "reward" parameter in snapshots
   - Current implementation: reward = 0.0 (placeholder)
   - Future: Will need reward function for RL training (step-by-step P/L changes)

4. **Episode ID Format**
   - Considered: UUID, random string, timestamp only
   - Selected: `{symbol}_{YYYYMMDD_HHMMSS}` - human-readable and unique enough for single entry per symbol per day

5. **Position Close Detection**
   - Approach: Check if decision.action == 'CLOSE'
   - Alternative: Check database status after execution
   - Selected: Decision-based (immediate) for RL training purposes
</attempted_approaches>

<critical_context>
## Architecture and Data Flow

**V4 (Strategist) → Entry:**
1. Build 3 strategies (IC, CS, PS) using StrategyBuilder
2. Select best by net credit
3. Generate episode_id
4. Collect market state (price, IV, VIX, time)
5. Log entry decision to rl_entry_decisions
6. Execute trade (get execution_id from strategy_logger)
7. Link execution_id to episode_id

**V5 (Caretaker) → Monitoring:**
1. Fetch open positions from V4 database
2. For each position:
   - Get episode_id using execution_id
   - Fetch live Greeks from IB
   - Evaluate decision rules
   - Log snapshot to rl_snapshots (every 30s)
   - If CLOSE action and execution succeeds:
     * Close episode in rl_episodes
     * Set outcome based on final P/L

**Episode Lifecycle:**
```
Entry Decision → (execution_id NULL) → Execution → (execution_id set) →
Monitoring Snapshots (N times) → Position Close → Episode Complete
```

## Key Design Decisions

1. **Separate RL Tables**: Created new tables (rl_*) instead of adding columns to existing tables
   - Reason: Keep RL data isolated, avoid schema changes to production tables
   - Benefit: Easy to drop/export RL data without affecting trading operations

2. **JSON Storage**: Using JSON columns for state/decision/action data
   - Reason: Flexible schema, can add fields without migration
   - Trade-off: Not queryable with SQL (would need JSON functions)
   - Acceptable: Data is for export/ML training, not for SQL queries

3. **Episode ID as Link**: Using episode_id to link entry → snapshots → completion
   - Reason: More flexible than foreign keys, survives schema changes
   - Benefit: Can export episode independently and reconstruct in training environment

4. **Optional RL Logging**: Code checks if episode_id exists before logging
   - Reason: Backward compatible - works with positions entered before RL implementation
   - Benefit: No errors on legacy positions, just skips logging

## Database Location

All RL data stored in: `db/sentiment_data.db`
- Same database as V4 strategy_executions and option_legs
- Allows joins across tables for analysis
- Single backup target

## Important Assumptions

1. **One Entry Per Symbol Per Day**: Episode_id format assumes single entry per symbol per day
   - If multiple entries occur, timestamp would differentiate but could be confusing

2. **Position Close = Episode End**: Closing position ends episode immediately
   - Rolls create new strategy_id but might need same episode (not implemented)
   - Future: May need episode continuation logic for rolls

3. **Market Data Availability**: Assumes price, IV, VIX are fetchable
   - If IB API fails, fields may be None (handled with try/except)
   - State can be incomplete - RL training would need to handle missing values

4. **Reward Function**: Currently placeholder (reward = 0.0)
   - True RL training requires reward function (e.g., incremental P/L, risk-adjusted return)
   - Deferred to RL training phase

## File Locations

- RL Logger: `v4/data/rl_logger.py`
- Entry Script: `v4/scripts/daily_rule_based_entry.py`
- Caretaker Bot: `v5/caretaker/caretaker_bot.py`
- Database: `db/sentiment_data.db`
- Config: Uses existing V4/V5 config (no new config needed)

## Dependencies

- v4.utils.logging_setup (get_logger)
- v4.data.strategy_logger (StrategyLogger - for existing database operations)
- v5.caretaker.models (Decision, PositionSnapshot)
- sqlite3 (built-in)
- json (built-in)
- datetime (built-in)
- logging (built-in)

No new external dependencies required.

</critical_context>

<current_state>
## Implementation Status: COMPLETE

All three files have been implemented and compile successfully:

1. **v4/data/rl_logger.py** - NEW FILE, ~400 lines
   - Complete RLExperienceLogger class
   - All methods implemented and tested for syntax
   - Database schema with 3 tables

2. **v4/scripts/daily_rule_based_entry.py** - MODIFIED
   - Added RL logging integration
   - collect_market_state() helper function added
   - process_symbol() logs entry decisions
   - main() initializes RL logger
   - Compiles successfully

3. **v5/caretaker/caretaker_bot.py** - MODIFIED
   - Added RL logger initialization
   - _monitor_position() logs snapshots
   - Episode completion on position close
   - Compiles successfully

## Current Position

Implementation is COMPLETE. Ready for testing phase tomorrow at 8:00 AM.

## Next Step

Testing and validation of the RL data collection system:
1. Verify database tables are created
2. Test entry decision logging with dry-run
3. Test monitoring snapshots with caretaker dry-run
4. Verify episode completion on position close
5. Check data integrity across the full flow

## No Open Issues or Blockers

All code compiles. No errors. Ready for testing.

## Timeline

- Implementation: Complete (today)
- Testing: Tomorrow 8:00 AM
- Data Collection: 4 months (paper trading)
- RL Training: After data collection complete (~48,000 timesteps expected)
</current_state>
