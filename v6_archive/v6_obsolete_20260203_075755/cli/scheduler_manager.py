"""
Scheduler Manager CLI

Command-line tool to manage the V6 scheduler configuration.

Usage:
    # Show all tasks
    python -m v6.cli.scheduler_manager list

    # Show current schedule
    python -m v6.cli.scheduler_manager show

    # Enable/disable task
    python -m v6.cli.scheduler_manager enable load_historical_data
    python -m v6.cli.scheduler_manager disable load_historical_data

    # Set schedule time
    python -m v6.cli.scheduler_manager set_time load_historical_data 08:00

    # Set frequency
    python -m v6.cli.scheduler_manager set_frequency load_historical_data daily

    # Update task
    python -m v6.cli.scheduler_manager update load_historical_data --enabled true --frequency daily --time 08:00
"""

import argparse
import sys
from pathlib import Path

# Add v6 to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from v6.data.scheduler_config import SchedulerConfigTable
import polars as pl


def list_tasks(args):
    """List all tasks."""
    table = SchedulerConfigTable()
    tasks = table.get_all_tasks()

    print("\n" + "=" * 70)
    print("V6 SCHEDULER - ALL TASKS")
    print("=" * 70)

    for task in tasks.to_dicts():
        status = "✓" if task["enabled"] else "✗"
        print(f"\n{status} [{task['priority']:3d}] {task['task_name']}")
        print(f"    Description: {task['description']}")
        print(f"    Schedule: {task['frequency']} @ {task['schedule_time'] or 'N/A'}")
        print(f"    Phase: {task['market_phase']}")
        print(f"    Script: {task['script_path']}")
        print(f"    Timeout: {task['timeout_seconds']}s | Retries: {task['max_retries']}")

    print(f"\nTotal: {len(tasks)} tasks")


def show_schedule(args):
    """Show enabled tasks schedule."""
    table = SchedulerConfigTable()
    tasks = table.get_enabled_tasks()

    print("\n" + "=" * 70)
    print("V6 SCHEDULER - ACTIVE SCHEDULE")
    print("=" * 70)
    print("\nPre-Market (Before 9:30 AM ET):")
    print("-" * 70)

    pre_market = tasks.filter(pl.col("market_phase") == "pre_market")
    for task in pre_market.to_dicts():
        print(f"  {task['schedule_time']} - {task['task_name']}")
        print(f"    {task['description']}")

    print("\nMarket Hours (9:30 AM - 4:00 PM ET):")
    print("-" * 70)

    market_open = tasks.filter(pl.col("market_phase") == "market_open")
    for task in market_open.to_dicts():
        print(f"  {task['frequency']} - {task['task_name']}")
        print(f"    {task['description']}")

    print("\nPost-Market (After 4:00 PM ET):")
    print("-" * 70)

    post_market = tasks.filter(pl.col("market_phase") == "post_market")
    for task in post_market.to_dicts():
        print(f"  {task['schedule_time']} - {task['task_name']}")
        print(f"    {task['description']}")

    print("\nAny Time:")
    print("-" * 70)

    any_phase = tasks.filter(pl.col("market_phase") == "any")
    for task in any_phase.to_dicts():
        print(f"  {task['frequency']} - {task['task_name']}")
        print(f"    {task['description']}")

    print(f"\nTotal active tasks: {len(tasks)}")


def enable_task(args):
    """Enable a task."""
    table = SchedulerConfigTable()
    if table.enable_task(args.task_name):
        print(f"✓ Enabled task: {args.task_name}")
    else:
        print(f"✗ Failed to enable task: {args.task_name}")


def disable_task(args):
    """Disable a task."""
    table = SchedulerConfigTable()
    if table.disable_task(args.task_name):
        print(f"✓ Disabled task: {args.task_name}")
    else:
        print(f"✗ Failed to disable task: {args.task_name}")


def set_time(args):
    """Set task schedule time."""
    table = SchedulerConfigTable()
    if table.set_schedule_time(args.task_name, args.time):
        print(f"✓ Set {args.task_name} schedule time to {args.time}")
    else:
        print(f"✗ Failed to set schedule time")


def set_frequency(args):
    """Set task frequency."""
    table = SchedulerConfigTable()
    if table.set_frequency(args.task_name, args.frequency):
        print(f"✓ Set {args.task_name} frequency to {args.frequency}")
    else:
        print(f"✗ Failed to set frequency")


def update_task(args):
    """Update task fields."""
    table = SchedulerConfigTable()

    updates = {}
    if args.enabled is not None:
        updates["enabled"] = args.enabled.lower() == "true"
    if args.frequency:
        updates["frequency"] = args.frequency
    if args.time:
        updates["schedule_time"] = args.time

    if table.update_task(args.task_name, updates):
        print(f"✓ Updated task: {args.task_name}")
    else:
        print(f"✗ Failed to update task")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="V6 Scheduler Manager - Edit schedule configuration"
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # List command
    subparsers.add_parser("list", help="List all tasks")

    # Show command
    subparsers.add_parser("show", help="Show active schedule")

    # Enable command
    enable_parser = subparsers.add_parser("enable", help="Enable a task")
    enable_parser.add_argument("task_name", help="Task name to enable")

    # Disable command
    disable_parser = subparsers.add_parser("disable", help="Disable a task")
    disable_parser.add_argument("task_name", help="Task name to disable")

    # Set time command
    time_parser = subparsers.add_parser("set_time", help="Set schedule time")
    time_parser.add_argument("task_name", help="Task name")
    time_parser.add_argument("time", help="Schedule time (HH:MM format)")

    # Set frequency command
    freq_parser = subparsers.add_parser("set_frequency", help="Set frequency")
    freq_parser.add_argument("task_name", help="Task name")
    freq_parser.add_argument("frequency", choices=["once", "hourly", "5min", "15min", "daily", "weekly"],
                           help="Frequency")

    # Update command
    update_parser = subparsers.add_parser("update", help="Update task")
    update_parser.add_argument("task_name", help="Task name")
    update_parser.add_argument("--enabled", help="Enable/disable (true/false)")
    update_parser.add_argument("--frequency", help="Frequency")
    update_parser.add_argument("--time", help="Schedule time (HH:MM)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Execute command
    if args.command == "list":
        list_tasks(args)
    elif args.command == "show":
        show_schedule(args)
    elif args.command == "enable":
        enable_task(args)
    elif args.command == "disable":
        disable_task(args)
    elif args.command == "set_time":
        set_time(args)
    elif args.command == "set_frequency":
        set_frequency(args)
    elif args.command == "update":
        update_task(args)


if __name__ == "__main__":
    main()
