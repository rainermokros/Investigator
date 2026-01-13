# Trading Bot Schedulers

This directory contains automated scheduler scripts for data collection.

## Morning Scheduler

### Overview

The morning scheduler runs at 9:00 AM ET (Monday-Friday) to collect historical ETF data for 70+ ETFs. This establishes the baseline for each day including prices, volume, Greeks, IV, and historical volatility.

### Files

- `morning_scheduler.py` - Main scheduler script
- `start_morning_scheduler.sh` - Cron wrapper with logging
- `test_morning_scheduler.py` - Test script

### Usage

#### Manual Execution

To run the scheduler manually (outside the time window):

```bash
python v4/schedulers/morning_scheduler.py --force
```

To run within the time window (9:00-9:45 AM ET, Monday-Friday):

```bash
python v4/schedulers/morning_scheduler.py
```

#### Automated Execution via Cron

Add the following to your crontab (`crontab -e`):

```bash
# Run morning scheduler Monday-Friday at 9:00 AM ET
0 9 * * 1-5 /home/bigballs/project/bot/v4/schedulers/start_morning_scheduler.sh
```

**Note:** Adjust the path if your project is located elsewhere.

### Time Window

- **Normal execution**: 9:00 AM - 9:45 AM ET, Monday-Friday
- **With --force flag**: Any time (useful for testing)
- **Cron schedule**: 9:00 AM ET, Monday-Friday (market days only)

### Logging

Logs are written to two locations:

1. `/tmp/morning_scheduler.log` - Detailed runtime logs
2. `logs/morning_scheduler_YYYYMMDD.log` - Daily execution logs (30-day retention)

### Features

- **Time zone validation**: Only runs during valid time window (unless forced)
- **Retry logic**: Attempts to reconnect to IB Gateway twice with 30-second delay
- **Incremental updates**: Checks `last_updates` view to avoid redundant fetches
- **Comprehensive logging**: Tracks contracts fetched, bars received, and errors
- **Exit codes**: Returns 0 for success, 1 for failure (useful for monitoring)

### Requirements

- IB Gateway running on port 4002 (or configured port in config)
- Database: `db/sentiment_data.db`
- Python packages: ib_async, pytz, sqlite3
- Trading table populated with ETF configurations (completed in Phase 1)

### Troubleshooting

#### Scheduler exits with "outside valid window" error

Use the `--force` flag to run outside the 9:00-9:45 AM ET window:

```bash
python v4/schedulers/morning_scheduler.py --force
```

#### IB Gateway connection fails

1. Verify IB Gateway is running on the configured port
2. Check IB Gateway logs for errors
3. Ensure API connections are enabled in IB Gateway settings

#### No contracts need data updates

This is normal if data was recently updated. Check the `last_updates` view:

```bash
sqlite3 db/sentiment_data.db "SELECT * FROM last_updates LIMIT 10"
```

To force an update, you can update the `last_update` timestamp in the database or use the `--force` flag when testing.

## Development

### Testing

Run the test script to verify scheduler functionality:

```bash
python v4/schedulers/test_morning_scheduler.py
```

### Adding New Schedulers

1. Create a new scheduler script following the pattern in `morning_scheduler.py`
2. Create a corresponding startup shell script
3. Update this README with scheduler details
4. Add cron configuration instructions

## Related Files

- `tws_data_fetcher.py` - Core data fetching logic (reused by scheduler)
- `v4/config/` - Configuration management
- `db/sentiment_data.db` - Main database
- `trading` table - Contract configurations
- `last_updates` view - Tracks last update times
