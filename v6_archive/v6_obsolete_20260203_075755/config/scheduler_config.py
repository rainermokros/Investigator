"""
Scheduler Configuration for V6 Trading System

Defines all scheduled tasks with their timing, dependencies, and execution options.
All times are in ET (Eastern Timezone - NYSE timezone).

Configuration is loaded from:
1. config/production.yaml (scheduler section)
2. Environment variables (SCHEDULER_* prefix)
3. Default values (this file)

Usage:
    from v6.config.scheduler_config import SchedulerConfig, TaskSchedule

    config = SchedulerConfig.load()
    task = config.get_task("collect_option_snapshots")

    if task.enabled and config.should_run_now(task):
        # Execute task
        pass
"""

from dataclasses import dataclass, field
from datetime import time
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel, Field
import yaml


class MarketPhase(str, Enum):
    """Market phases for scheduling."""
    PRE_MARKET = "pre_market"      # 4:00 AM - 9:30 AM ET
    MARKET_OPEN = "market_open"     # 9:30 AM - 4:00 PM ET
    POST_MARKET = "post_market"     # 4:00 PM - 8:00 PM ET
    CLOSED = "closed"               # After 8:00 PM ET
    ANY = "any"                     # Any time


class FrequencyType(str, Enum):
    """Task frequency types."""
    ONCE = "once"                   # Run once per day
    HOURLY = "hourly"               # Run every hour
    MINUTES_5 = "5min"              # Every 5 minutes
    MINUTES_15 = "15min"            # Every 15 minutes
    DAILY = "daily"                 # Once per day at specific time
    WEEKLY = "weekly"               # Once per week


@dataclass
class TaskSchedule:
    """
    Configuration for a single scheduled task.

    Attributes:
        name: Unique task identifier
        description: Human-readable description
        script_path: Path to Python script to execute
        enabled: Whether task is currently enabled
        frequency: How often to run
        schedule_time: Time to run (for daily/weekly tasks)
        market_phase: Which market phase to run during
        require_market_open: Must market be open to run
        max_retries: Number of retry attempts on failure
        retry_delay_seconds: Delay between retries
        timeout_seconds: Maximum execution time before kill
        environment_vars: Extra environment variables for script
    """
    name: str
    description: str
    script_path: str
    enabled: bool = True
    frequency: FrequencyType = FrequencyType.ONCE
    schedule_time: Optional[time] = None
    market_phase: MarketPhase = MarketPhase.ANY
    require_market_open: bool = False
    max_retries: int = 2
    retry_delay_seconds: int = 60
    timeout_seconds: int = 600
    environment_vars: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary for YAML serialization."""
        return {
            "name": self.name,
            "description": self.description,
            "script_path": self.script_path,
            "enabled": self.enabled,
            "frequency": self.frequency.value,
            "schedule_time": self.schedule_time.strftime("%H:%M") if self.schedule_time else None,
            "market_phase": self.market_phase.value,
            "require_market_open": self.require_market_open,
            "max_retries": self.max_retries,
            "retry_delay_seconds": self.retry_delay_seconds,
            "timeout_seconds": self.timeout_seconds,
            "environment_vars": self.environment_vars,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TaskSchedule":
        """Create from dictionary."""
        schedule_time = None
        if data.get("schedule_time"):
            hour, minute = map(int, data["schedule_time"].split(":"))
            schedule_time = time(hour=hour, minute=minute)

        return cls(
            name=data["name"],
            description=data["description"],
            script_path=data["script_path"],
            enabled=data.get("enabled", True),
            frequency=FrequencyType(data.get("frequency", "once")),
            schedule_time=schedule_time,
            market_phase=MarketPhase(data.get("market_phase", "any")),
            require_market_open=data.get("require_market_open", False),
            max_retries=data.get("max_retries", 2),
            retry_delay_seconds=data.get("retry_delay_seconds", 60),
            timeout_seconds=data.get("timeout_seconds", 600),
            environment_vars=data.get("environment_vars", {}),
        )


class SchedulerConfig(BaseModel):
    """
    Main scheduler configuration.

    Contains all task schedules and global settings.
    """

    tasks: Dict[str, TaskSchedule] = Field(default_factory=dict)
    timezone: str = "America/New_York"
    log_directory: str = "logs/scheduler"
    enable_holiday_check: bool = True
    enable_logging: bool = True
    dashboard_port: int = 8501

    class Config:
        arbitrary_types_allowed = True

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> "SchedulerConfig":
        """
        Load scheduler configuration from YAML file.

        Args:
            config_path: Path to config file (default: config/production.yaml)

        Returns:
            SchedulerConfig instance
        """
        if config_path is None:
            config_path = Path("config/production.yaml")

        # Default tasks
        config = cls.get_default_config()

        # Load from file if exists
        if config_path.exists():
            with open(config_path) as f:
                data = yaml.safe_load(f)

            if data and "scheduler" in data:
                scheduler_data = data["scheduler"]

                # Update global settings
                if "timezone" in scheduler_data:
                    config.timezone = scheduler_data["timezone"]
                if "log_directory" in scheduler_data:
                    config.log_directory = scheduler_data["log_directory"]
                if "enable_holiday_check" in scheduler_data:
                    config.enable_holiday_check = scheduler_data["enable_holiday_check"]

                # Load tasks
                if "tasks" in scheduler_data:
                    for task_name, task_data in scheduler_data["tasks"].items():
                        task = TaskSchedule.from_dict(task_data)
                        config.tasks[task_name] = task

        # Override with environment variables
        config._apply_env_overrides()

        return config

    def _apply_env_overrides(self):
        """Override configuration with environment variables."""
        import os

        # Check for SCHEDULER_ENABLE_ALL
        if os.getenv("SCHEDULER_ENABLE_ALL") == "false":
            for task in self.tasks.values():
                task.enabled = False

        # Check for individual task overrides
        for task_name, task in self.tasks.items():
            env_prefix = f"SCHEDULER_{task_name.upper()}"
            if os.getenv(f"{env_prefix}_ENABLED") == "false":
                task.enabled = False
            if os.getenv(f"{env_prefix}_ENABLED") == "true":
                task.enabled = True

    def save(self, config_path: Optional[Path] = None):
        """
        Save configuration to YAML file.

        Args:
            config_path: Path to save config (default: config/production.yaml)
        """
        if config_path is None:
            config_path = Path("config/production.yaml")

        # Load existing config to preserve other sections
        if config_path.exists():
            with open(config_path) as f:
                existing_data = yaml.safe_load(f) or {}
        else:
            existing_data = {}

        # Update scheduler section
        existing_data["scheduler"] = {
            "timezone": self.timezone,
            "log_directory": self.log_directory,
            "enable_holiday_check": self.enable_holiday_check,
            "tasks": {
                name: task.to_dict()
                for name, task in self.tasks.items()
            }
        }

        # Save to file
        with open(config_path, "w") as f:
            yaml.dump(existing_data, f, default_flow_style=False, sort_keys=False)

    def get_task(self, name: str) -> Optional[TaskSchedule]:
        """Get task by name."""
        return self.tasks.get(name)

    def get_enabled_tasks(self) -> List[TaskSchedule]:
        """Get all enabled tasks."""
        return [task for task in self.tasks.values() if task.enabled]

    def get_tasks_for_phase(self, phase: MarketPhase) -> List[TaskSchedule]:
        """Get all tasks for a specific market phase."""
        return [
            task for task in self.tasks.values()
            if task.enabled and task.market_phase == phase
        ]

    def should_run_now(self, task: TaskSchedule) -> bool:
        """
        Check if a task should run now based on schedule.

        Args:
            task: Task to check

        Returns:
            True if task should run now
        """
        from datetime import datetime
        from v6.scheduler.nyse_calendar import NYSECalendar

        # Check if enabled
        if not task.enabled:
            return False

        # Check trading day
        if self.enable_holiday_check:
            nyse = NYSECalendar()
            if not nyse.is_trading_day():
                return False

        # Check market open requirement
        if task.require_market_open:
            nyse = NYSECalendar()
            if not nyse.is_market_open():
                return False

        # Check market phase
        if task.market_phase != MarketPhase.ANY:
            nyse = NYSECalendar()
            current_phase = nyse.get_market_phase()
            if current_phase != task.market_phase.value:
                return False

        # Check schedule time (for daily/weekly tasks)
        if task.frequency in [FrequencyType.DAILY, FrequencyType.WEEKLY]:
            if task.schedule_time:
                now = datetime.now()
                current_time = now.time()
                # Allow 5 minute window
                if abs((current_time.hour * 60 + current_time.minute) -
                       (task.schedule_time.hour * 60 + task.schedule_time.minute)) > 5:
                    return False

        return True

    @classmethod
    def get_default_config(cls) -> "SchedulerConfig":
        """
        Get default scheduler configuration with all predefined tasks.

        Returns:
            SchedulerConfig with all default tasks
        """
        config = cls()

        # Pre-Market Tasks (Before 9:30 AM ET)
        config.tasks["queue_option_contracts"] = TaskSchedule(
            name="queue_option_contracts",
            description="Queue all option contracts >20 DTE for consulting",
            script_path="scripts/queue_option_contracts.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(8, 0),  # 8:00 AM ET
            market_phase=MarketPhase.PRE_MARKET,
            max_retries=2,
            timeout_seconds=600,  # 10 minutes
        )

        config.tasks["load_enhanced_market_data"] = TaskSchedule(
            name="load_enhanced_market_data",
            description="Fetch overnight market data",
            script_path="scripts/load_enhanced_market_data.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(8, 30),  # 8:30 AM ET
            market_phase=MarketPhase.PRE_MARKET,
            max_retries=3,
            timeout_seconds=600,
        )

        config.tasks["validate_ib_connection"] = TaskSchedule(
            name="validate_ib_connection",
            description="Verify IB Gateway is ready",
            script_path="scripts/validate_ib_connection.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(8, 45),  # 8:45 AM ET
            market_phase=MarketPhase.PRE_MARKET,
            max_retries=1,
            timeout_seconds=60,
        )

        config.tasks["schedule_935_et"] = TaskSchedule(
            name="schedule_935_et",
            description="Queue option contracts for trading day",
            script_path="scripts/schedule_935_et.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(9, 35),  # 9:35 AM ET
            market_phase=MarketPhase.MARKET_OPEN,
            max_retries=2,
            timeout_seconds=300,  # 5 minutes
        )

        # During Market Hours (9:30 AM - 4:00 PM ET)
        config.tasks["collect_option_snapshots"] = TaskSchedule(
            name="collect_option_snapshots",
            description="Collect option chains (258 contracts)",
            script_path="scripts/collect_option_snapshots.py",
            frequency=FrequencyType.MINUTES_5,
            market_phase=MarketPhase.MARKET_OPEN,
            max_retries=2,
            timeout_seconds=300,  # 5 minutes
        )

        config.tasks["collect_futures_snapshots"] = TaskSchedule(
            name="collect_futures_snapshots",
            description="Collect ES/NQ/RTY futures data",
            script_path="scripts/collect_futures_snapshots.py",
            frequency=FrequencyType.MINUTES_5,
            market_phase=MarketPhase.MARKET_OPEN,
            max_retries=2,
            timeout_seconds=60,
        )

        config.tasks["calculate_intraday_statistics"] = TaskSchedule(
            name="calculate_intraday_statistics",
            description="Update intraday statistics",
            script_path="scripts/calculate_intraday_statistics.py",
            frequency=FrequencyType.HOURLY,
            market_phase=MarketPhase.MARKET_OPEN,
            max_retries=2,
            timeout_seconds=120,
        )

        # Post-Market Tasks (After 4:00 PM ET)
        config.tasks["final_data_collection"] = TaskSchedule(
            name="final_data_collection",
            description="Final market snapshot of the day",
            script_path="scripts/final_data_collection.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(16, 15),  # 4:15 PM ET
            market_phase=MarketPhase.POST_MARKET,
            max_retries=2,
            timeout_seconds=300,
        )

        config.tasks["calculate_daily_statistics"] = TaskSchedule(
            name="calculate_daily_statistics",
            description="End-of-day statistics calculation",
            script_path="scripts/calculate_daily_statistics.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(18, 0),  # 6:00 PM ET
            market_phase=MarketPhase.POST_MARKET,
            max_retries=2,
            timeout_seconds=300,
        )

        config.tasks["validate_data_quality"] = TaskSchedule(
            name="validate_data_quality",
            description="Data quality checks",
            script_path="scripts/validate_data_quality.py",
            frequency=FrequencyType.DAILY,
            schedule_time=time(18, 30),  # 6:30 PM ET
            market_phase=MarketPhase.POST_MARKET,
            max_retries=1,
            timeout_seconds=120,
        )

        # Weekly/Maintenance Tasks
        config.tasks["load_historical_data"] = TaskSchedule(
            name="load_historical_data",
            description="Fill missing historical data",
            script_path="scripts/load_historical_data.py",
            frequency=FrequencyType.WEEKLY,
            schedule_time=time(10, 0),  # 10 AM ET
            market_phase=MarketPhase.ANY,
            max_retries=3,
            timeout_seconds=1200,  # 20 minutes
        )

        config.tasks["audit_data_integrity"] = TaskSchedule(
            name="audit_data_integrity",
            description="Weekly data audit",
            script_path="scripts/audit_data_integrity.py",
            frequency=FrequencyType.WEEKLY,
            schedule_time=time(11, 0),  # 11 AM ET
            market_phase=MarketPhase.ANY,
            max_retries=1,
            timeout_seconds=300,
        )

        config.tasks["cleanup_old_data"] = TaskSchedule(
            name="cleanup_old_data",
            description="Remove stale data (>90 days)",
            script_path="scripts/cleanup_old_data.py",
            frequency=FrequencyType.WEEKLY,
            schedule_time=time(8, 0),  # 8 AM ET
            market_phase=MarketPhase.ANY,
            max_retries=1,
            timeout_seconds=120,
        )

        # Monitoring Tasks
        config.tasks["health_check"] = TaskSchedule(
            name="health_check",
            description="System health check",
            script_path="scripts/health_check.py",
            frequency=FrequencyType.MINUTES_15,
            market_phase=MarketPhase.ANY,
            max_retries=1,
            timeout_seconds=60,
        )

        config.tasks["validate_positions"] = TaskSchedule(
            name="validate_positions",
            description="Position reconciliation",
            script_path="scripts/validate_positions.py",
            frequency=FrequencyType.HOURLY,
            market_phase=MarketPhase.ANY,
            max_retries=2,
            timeout_seconds=60,
        )

        return config


def main():
    """Test scheduler configuration."""
    config = SchedulerConfig.load()

    print("=" * 70)
    print("SCHEDULER CONFIGURATION")
    print("=" * 70)
    print(f"Timezone: {config.timezone}")
    print(f"Log Directory: {config.log_directory}")
    print(f"Holiday Check: {config.enable_holiday_check}")
    print()
    print("Scheduled Tasks:")
    print("-" * 70)

    for name, task in config.tasks.items():
        status = "✓" if task.enabled else "✗"
        print(f"{status} {name}")
        print(f"  {task.description}")
        print(f"  Schedule: {task.frequency.value} @ {task.schedule_time or 'N/A'}")
        print(f"  Phase: {task.market_phase.value}")
        print(f"  Script: {task.script_path}")
        print()


if __name__ == "__main__":
    main()
