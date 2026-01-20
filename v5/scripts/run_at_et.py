#!/usr/bin/env python3
"""
ET-Time-Aware Cron Wrapper

Runs a target script at a specific Eastern Time (ET), accounting for DST.
This solves the problem of server being in fixed GMT-5 (no DST) while NYSE
observes DST (GMT-5 in winter, GMT-4 in summer).

Usage in crontab:
    0 7 * * 1-5 /usr/bin/python3 /path/to/run_at_et.py 7:0 /path/to/target_script.py [args...]

The wrapper will:
1. Calculate current time in America/New_York (handles DST automatically)
2. Wait until target ET time is reached
3. Execute the target script

Examples:
    # Run at 9:40 AM ET (DST-aware)
    35 9 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python /home/bigballs/project/bot/v5/scripts/run_at_et.py 9:40 /home/bigballs/project/bot/v5/scripts/fetch_daily_option_snapshots.py

    # Run at 7:00 AM ET (DST-aware)
    0 7 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python /home/bigballs/project/bot/v5/scripts/run_at_et.py 7:0 /home/bigballs/project/bot/v5/scripts/run_caretaker.py
"""

import sys
import subprocess
import time as time_module
from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo
from pathlib import Path


def parse_target_time(time_str: str) -> time:
    """
    Parse target time string (e.g., "9:40", "7:0", "15:30").

    Args:
        time_str: Time in "H:M" or "H:MM" format

    Returns:
        datetime.time object
    """
    try:
        parts = time_str.split(":")
        hour = int(parts[0])
        minute = int(parts[1])
        return time(hour, minute)
    except Exception as e:
        print(f"ERROR: Invalid time format '{time_str}': {e}")
        print("Expected format: 'H:M' or 'H:MM' (e.g., '9:40', '7:0')")
        sys.exit(1)


def get_et_now() -> datetime:
    """Get current datetime in Eastern Time (America/New_York)."""
    utc_now = datetime.now(timezone.utc)
    et_tz = ZoneInfo("America/New_York")
    return utc_now.astimezone(et_tz)


def wait_until_et_time(target_time: time, check_interval: int = 60):
    """
    Wait until target time in ET.

    Args:
        target_time: Target time (e.g., time(9, 40))
        check_interval: Check interval in seconds (default: 60)
    """
    et_now = get_et_now()
    target_datetime = datetime.combine(et_now.date(), target_time, tzinfo=et_now.tzinfo)

    # If target time has already passed today, we want to run tomorrow
    # But for cron jobs, we typically want to run "today" if we're close
    # Let's check if we're within 2 hours BEFORE target time
    time_until_target = (target_datetime - et_now).total_seconds()

    if time_until_target < 0:
        # Target time already passed today
        # In a cron context, this means we should probably run NOW
        # (cron might have started us a bit late due to system load, etc.)
        print(f"INFO: Target time {target_time.strftime('%H:%M')} ET has already passed")
        print(f"INFO: Current ET time: {et_now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        print(f"INFO: Proceeding immediately (cron may have started late)")
        return
    elif time_until_target < 7200:  # Within 2 hours
        # Normal case: wait for target time
        wait_seconds = int(time_until_target)
        wait_minutes = wait_seconds // 60

        print(f"Waiting for target time: {target_time.strftime('%H:%M')} ET")
        print(f"Current ET time: {et_now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        print(f"Waiting {wait_minutes} minutes ({wait_seconds} seconds)...")

        # Check every minute
        while wait_seconds > 0:
            time_module.sleep(min(check_interval, wait_seconds))
            wait_seconds -= check_interval

            if wait_seconds % 60 == 0:
                et_now = get_et_now()
                print(f"[{wait_seconds // 60}m remaining] Current ET: {et_now.strftime('%H:%M:%S')}")

        et_now = get_et_now()
        print(f"✓ Reached target time: {et_now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    else:
        # More than 2 hours until target time
        # This might indicate a configuration error
        print(f"WARNING: Target time is {time_until_target / 3600:.1f} hours away")
        print(f"Current ET time: {et_now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
        print(f"Target time: {target_time.strftime('%H:%M')} ET")
        print(f"Proceeding anyway...")


def run_target_script(script_path: str, script_args: list):
    """
    Execute the target script with arguments.

    Args:
        script_path: Path to target Python script
        script_args: List of arguments to pass to script

    Returns:
        Exit code from script
    """
    # Verify script exists
    script_path_obj = Path(script_path)
    if not script_path_obj.exists():
        print(f"ERROR: Script not found: {script_path}")
        return 1

    print(f"Executing: {script_path} {' '.join(script_args)}")
    print("=" * 70)

    # Build command
    cmd = [sys.executable, script_path] + script_args

    try:
        # Run script and forward output
        result = subprocess.run(cmd, check=False)
        print("=" * 70)
        print(f"Script exited with code: {result.returncode}")
        return result.returncode
    except Exception as e:
        print(f"ERROR: Failed to execute script: {e}")
        return 1


def main():
    """Main entry point."""
    if len(sys.argv) < 3:
        print("USAGE: run_at_et.py HH:MM /path/to/script.py [script_args...]")
        print("\nExamples:")
        print("  run_at_et.py 9:40 /path/to/fetch_snapshots.py")
        print("  run_at_et.py 7:0 /path/to/caretaker.py --dry-run")
        sys.exit(1)

    # Parse arguments
    target_time_str = sys.argv[1]
    target_script = sys.argv[2]
    script_args = sys.argv[3:] if len(sys.argv) > 3 else []

    # Parse target time
    target_time = parse_target_time(target_time_str)

    print("=" * 70)
    print(f"ET-Time-Aware Cron Wrapper")
    print("=" * 70)
    print(f"Target time: {target_time.strftime('%H:%M')} ET (DST-aware)")
    print(f"Target script: {target_script}")
    if script_args:
        print(f"Script args: {' '.join(script_args)}")
    print("=" * 70)

    # Show current timezone info
    et_now = get_et_now()
    utc_now = datetime.now(timezone.utc)
    server_now = datetime.now()
    print(f"\nCurrent times:")
    print(f"  Server (local): {server_now.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  UTC:           {utc_now.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"  Eastern Time:  {et_now.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"  DST active:    {'Yes' if et_now.dst() else 'No'} ({et_now.strftime('%Z')})")
    print("=" * 70)

    # Wait until target ET time
    wait_until_et_time(target_time)

    # Run target script
    exit_code = run_target_script(target_script, script_args)

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
