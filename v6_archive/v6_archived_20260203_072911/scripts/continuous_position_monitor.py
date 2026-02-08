#!/usr/bin/env python3
"""
Continuous Position Monitoring Service

Monitors open option positions continuously during market hours.
Uses Advanced PositionMonitoringWorkflow with decision engine and alerts.

This service:
1. Starts at market open (scheduler launch)
2. Connects to IB Gateway once
3. Monitors positions every 30 seconds
4. Evaluates decision rules and generates alerts
5. Manages trailing stops
6. Stops at market close (scheduler stops service)

Usage:
    # Start manually (for testing)
    python scripts/continuous_position_monitor.py

    # Start via scheduler (recommended)
    Scheduler will launch at market open and stop at market close
"""

import asyncio
import signal
import sys
from datetime import datetime
from pathlib import Path

from loguru import logger

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from v6.config.paper_config import PaperTradingConfig
from v6.utils.ib_connection import IBConnectionManager
from v6.strategies.repository import StrategyRepository
from v6.decisions.engine import DecisionEngine
from v6.alerts import AlertManager
from v6.workflows.monitoring import PositionMonitoringWorkflow
from v6.risk import TrailingStopManager


class ContinuousPositionMonitor:
    """Continuous position monitoring service."""

    def __init__(
        self,
        ib_conn: IBConnectionManager,
        monitoring_workflow: PositionMonitoringWorkflow,
        monitoring_interval: int = 30,  # 30 seconds
    ):
        self.ib_conn = ib_conn
        self.monitoring_workflow = monitoring_workflow
        self.monitoring_interval = monitoring_interval
        self.running = False
        self._monitoring_task = None

        logger.info(
            f"✓ ContinuousMonitor initialized: "
            f"interval={self.monitoring_interval}s"
        )

    async def start(self):
        """Start continuous monitoring."""
        if self.running:
            logger.warning("ContinuousMonitor already running")
            return

        self.running = True
        self._monitoring_task = asyncio.create_task(self._monitoring_loop())
        logger.info("✓ Continuous position monitor started")

    async def stop(self):
        """Stop continuous monitoring."""
        if not self.running:
            logger.warning("ContinuousMonitor not running")
            return

        logger.info("Stopping continuous position monitor...")
        self.running = False

        # Cancel monitoring task
        if self._monitoring_task and not self._monitoring_task.done():
            self._monitoring_task.cancel()
            try:
                await self._monitoring_task
            except asyncio.CancelledError:
                pass

        logger.info("✓ Continuous position monitor stopped")

    async def _monitoring_loop(self):
        """Continuous monitoring loop - keeps connection alive."""
        logger.info(f"Starting continuous monitoring (interval: {self.monitoring_interval}s)")

        while self.running:
            try:
                # Run monitoring cycle
                await self._monitor_all_positions()

                # Wait for next interval (but check running flag periodically)
                for _ in range(self.monitoring_interval):
                    if not self.running:
                        break
                    await asyncio.sleep(1)

            except asyncio.CancelledError:
                logger.info("Monitoring loop cancelled")
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}", exc_info=True)
                # Wait before retrying (but keep checking running flag)
                for _ in range(60):
                    if not self.running:
                        break
                    await asyncio.sleep(1)

    async def _monitor_all_positions(self):
        """Monitor all open positions."""
        logger.info(f"Starting monitoring cycle...")

        start_time = datetime.now()

        try:
            # Use the monitoring workflow to check all positions
            decisions = await self.monitoring_workflow.monitor_positions()

            # Log results
            if decisions:
                logger.info(f"✓ Monitored {len(decisions)} positions")

                # Log any non-HOLD decisions (alerts)
                for strategy_id, decision in decisions.items():
                    if decision.action != "HOLD":
                        logger.warning(
                            f"⚠️  ALERT: {strategy_id} | {decision.action} | "
                            f"Urgency: {decision.urgency} | {decision.reason}"
                        )
            else:
                logger.info("No open positions to monitor")

        except Exception as e:
            logger.error(f"Error monitoring positions: {e}")

        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(f"✓ Monitoring cycle complete in {elapsed:.1f}s")

    def get_stats(self) -> dict:
        """Get monitor statistics."""
        return {
            "running": self.running,
            "monitoring_interval": self.monitoring_interval,
        }


async def main():
    """Main entry point for continuous position monitor."""
    # Configure logging
    logger.remove()
    logger.add(
        lambda msg: print(msg, end=""),
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )
    logger.add(
        "logs/continuous_monitor.log",
        rotation="10 MB",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}"
    )

    print("=" * 70)
    print("CONTINUOUS POSITION MONITORING SERVICE")
    print("=" * 70)

    # Load config
    try:
        config = PaperTradingConfig.load_from_file("config/paper_trading.yaml")
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        sys.exit(1)

    # Create IB connection
    ib_conn = IBConnectionManager(
        host=config.ib_host,
        port=config.ib_port,
        client_id=998,  # Different from data collector (999)
    )

    # Create strategy repository
    strategy_repo = StrategyRepository()

    # Create decision engine
    decision_engine = DecisionEngine()

    # Create alert manager
    alert_manager = AlertManager()

    # Create trailing stop manager (optional)
    trailing_stop_manager = TrailingStopManager()

    # Create monitoring workflow
    monitoring_workflow = PositionMonitoringWorkflow(
        decision_engine=decision_engine,
        alert_manager=alert_manager,
        strategy_repo=strategy_repo,
        trailing_stops=trailing_stop_manager,
        monitoring_interval=30,
    )

    # Create continuous monitor
    monitor = ContinuousPositionMonitor(
        ib_conn=ib_conn,
        monitoring_workflow=monitoring_workflow,
        monitoring_interval=30,  # 30 seconds
    )

    # Setup signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()

    def signal_handler():
        logger.info("Received shutdown signal")
        asyncio.create_task(shutdown())

    async def shutdown():
        await monitor.stop()
        await ib_conn.disconnect()
        logger.info("Shutdown complete")
        sys.exit(0)

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)

    try:
        # Connect to IB
        logger.info(f"Connecting to IB Gateway at {config.ib_host}:{config.ib_port}...")
        await ib_conn.connect()
        logger.info("✓ Connected")

        # Start continuous monitoring
        await monitor.start()

        logger.info("=" * 70)
        logger.info("CONTINUOUS POSITION MONITOR RUNNING")
        logger.info("Monitoring all positions every 30 seconds...")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 70)

        # Run until stopped
        while monitor.running:
            await asyncio.sleep(1)

    except Exception as e:
        logger.error(f"Monitor error: {e}")
        import traceback
        logger.error(traceback.format_exc())
    finally:
        # Cleanup
        await monitor.stop()
        await ib_conn.disconnect()
        logger.info("✓ Disconnected")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n✓ Monitor stopped by user")
        sys.exit(0)
