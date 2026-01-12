# Tomorrow Morning Quick Start - ML Data Collection

## Current Status

**Database Location:** `v4/data/entry_data.db`

**Data Collected So Far:**
- Records: 88
- Snapshots: 4 (collected 2026-01-12 between 1:11 PM - 1:20 PM ET)
- Greeks Coverage: 62.5% (55/88 records with full Greeks)

**Last Commit:** `db87746` - "Add V4 ML Entry Data Collection System"

## To Restart Data Collection Tomorrow

### 1. Start IB Gateway/TWS
- Make sure IB Gateway or TWS is running
- Port: 4002
- API Active: Yes

### 2. Run Data Collection

**Option A: Continuous collection (recommended)**
```bash
python3 v4/scripts/collect_entry_data.py --continuous --interval 10
```
This will collect data every 10 minutes during market hours (9:30 AM - 4:00 PM ET).

**Option B: Single snapshot test**
```bash
python3 v4/scripts/collect_entry_data.py --once
```

### 3. View Collected Data

**Quick snapshot viewer:**
```bash
python3 v4/scripts/view_entry_data.py
```

**Check database statistics:**
```bash
python3 -c "
import sqlite3
conn = sqlite3.connect('v4/data/entry_data.db')
c = conn.cursor()
c.execute('SELECT COUNT(*), MAX(timestamp) FROM option_leg_features')
count, latest = c.fetchone()
print(f'Records: {count}')
print(f'Latest: {latest}')
conn.close()
"
```

## Expected Timeline

- **Daily:** ~936 new records (24 legs × 39 snapshots/day)
- **Weekly:** ~4,680 new records
- **3 Months:** ~56,000 total records

## Known Issues

1. **Script may hang during initial connection** - if no output after 2 minutes, press Ctrl+C and restart
2. **Some legs show Δ=N/A** - this is normal, data comes in asynchronously
3. **VIX may show N/A** - retry logic handles this automatically

## Database Files

- **v4/data/entry_data.db** - Main ML training data (gitignored)
- **v4/data/active_strategies.json** - Active strategies tracking

## Documentation

Full documentation: `v4/ML_DATA_COLLECTION.md`

## Script Reference

- **collect_entry_data.py** - Main data collection (50+ features per leg)
- **view_entry_data.py** - Quick database viewer
- **strategy_tracker.py** - Track active spread strategies
- **monitor_positions.py** - Monitor IB positions and orders
- **execute_prediction_trades.py** - Execute prediction-based trades

## Troubleshooting

**If script freezes:**
```bash
# Kill frozen process
pkill -f "collect_entry_data.py"

# Restart with debug output
python3 v4/scripts/collect_entry_data.py --once
```

**If no data being collected:**
- Check IB Gateway connection
- Verify port 4002 is accessible
- Check market hours (9:30 AM - 4:00 PM ET)

**Database not updating:**
- Check file permissions: `ls -la v4/data/entry_data.db`
- Verify database not corrupted: `python3 v4/scripts/view_entry_data.py`

---

**Last Updated:** 2026-01-12 3:40 PM ET
**Git Commit:** db87746
