# Trading Bot Schedulers

This directory contains automated scheduler scripts for data collection.

## Intraday Scheduler

### Overview

The intraday scheduler runs every 10 minutes from 9:30 AM - 4:00 PM ET (Monday-Friday) to collect option legs data for ML training. This collects ALL available data (price, volume, IV, Greeks, etc.) for 24 option legs per strategy across SPY, QQQ, and IWM.

### Files

- `intraday_scheduler.py` - Main scheduler script with continuous loop
- `start_intraday_scheduler.sh` - Start script with logging
- `intraday_scheduler.service` - Systemd service file for auto-start on boot
- `test_intraday_scheduler.py` - Test script

### Usage

#### Manual Execution

To run a single collection test (any time):

```bash
python v4/schedulers/intraday_scheduler.py --test
```

To run continuous collection outside market hours:

```bash
python v4/schedulers/intraday_scheduler.py --force
```

To run continuous collection during market hours (9:30 AM - 4:00 PM ET):

```bash
python v4/schedulers/intraday_scheduler.py
```

Using the start script (recommended for production):

```bash
./v4/schedulers/start_intraday_scheduler.sh
```

#### Automated Execution via Systemd (Recommended)

Enable the systemd service to auto-start on boot:

```bash
# Copy service file to systemd directory
sudo cp v4/schedulers/intraday_scheduler.service /etc/systemd/system/

# Reload systemd configuration
sudo systemctl daemon-reload

# Enable service to start on boot
sudo systemctl enable intraday_scheduler.service

# Start service now
sudo systemctl start intraday_scheduler.service

# Check service status
sudo systemctl status intraday_scheduler.service

# View logs
sudo journalctl -u intraday_scheduler.service -f
```

**Alternative: Cron with @reboot**

If you prefer cron over systemd:

```bash
# Add to crontab (crontab -e)
@reboot /home/bigballs/project/bot/v4/schedulers/start_intraday_scheduler.sh
```

**Note:** Adjust the path if your project is located elsewhere.

### Time Window

- **Normal execution**: 9:30 AM - 4:00 PM ET, Monday-Friday
- **Auto-start**: If started before 9:30 AM, sleeps until 9:30 AM
- **Auto-stop**: Stops execution at 4:00 PM ET
- **Collection interval**: Every 10 minutes
- **With --test flag**: Single collection, any time
- **With --force flag**: Continuous loop, any time

### Logging

Logs are written to two locations:

1. `/tmp/intraday_scheduler.log` - Detailed runtime logs
2. `logs/intraday_scheduler_YYYYMMDD.log` - Daily execution logs

Systemd service logs:
- Standard output: `logs/intraday_scheduler.log`
- Standard error: `logs/intraday_scheduler_error.log`

### Features

- **Market hours check**: Only runs during market hours (unless forced)
- **Auto-start**: Waits until 9:30 AM if started early
- **Auto-stop**: Graceful shutdown at 4:00 PM ET
- **Connection pool**: Uses pool_size=4 from Phase 2 for 4x speedup
- **Retry logic**: Attempts collection twice with 30-second delay on errors
- **Graceful shutdown**: Handles SIGTERM/SIGINT for clean shutdown
- **Comprehensive logging**: Tracks collections, records, errors, duration
- **Exit codes**: Returns 0 for success, 1 for failure

### Data Collected

- **Symbols**: SPY, QQQ, IWM
- **Strategies**: Iron Condor, Credit Call Spread, Credit Put Spread
- **Legs per strategy**: 2-4 legs (depending on strategy)
- **Total legs**: 24 individual option legs
- **Features per leg**: 50+ (Greeks, prices, volume, IV, technical indicators, market regime)
- **Records per collection**: ~72 records (24 legs × 3 ETFs)
- **Records per day**: ~2,808 records (72 × 39 collections)

### Requirements

- IB Gateway running on port 4002 (or configured port in config)
- Database: `db/sentiment_data.db` with `option_leg_features` table
- Python packages: ib_async, pytz, asyncio, sqlite3
- Connection pool from Phase 2 (v4/execution/connection_pool.py)

### Troubleshooting

#### Scheduler exits with "outside market hours" error

Use the `--force` flag to run outside the 9:30 AM - 4:00 PM ET window:

```bash
python v4/schedulers/intraday_scheduler.py --force
```

For testing, use the `--test` flag to run a single collection:

```bash
python v4/schedulers/intraday_scheduler.py --test
```

#### IB Gateway connection fails

1. Verify IB Gateway is running on the configured port
2. Check IB Gateway logs for errors
3. Ensure API connections are enabled in IB Gateway settings
4. The scheduler will retry twice with 30-second delays

#### Collection takes too long

The connection pool should provide ~4x speedup. Verify it's enabled:

```bash
# Check logs for "Connection Pool: ENABLED (4 connections)"
grep "Connection Pool" /tmp/intraday_scheduler.log
```

#### No data collected

Check if option chains are available:

```bash
# Check logs for "Got X PUTs" and "Got X CALLs"
grep "Got.*PUTs\|Got.*CALLs" /tmp/intraday_scheduler.log
```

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
