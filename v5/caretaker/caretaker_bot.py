"""
V5 Caretaker Bot - Main Orchestration

Main caretaker bot that orchestrates position monitoring, decision-making,
and execution of close/roll actions.

Now uses Delta Lake instead of SQLite for data persistence.

Classes:
    CaretakerBot: Main bot class for position monitoring

Usage:
    from v5.caretaker.caretaker_bot import CaretakerBot

    bot = CaretakerBot()
    await bot.start()
"""

import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo

from v5.caretaker.models import Decision, PositionSnapshot
from v5.caretaker.ib_data_fetcher import IBDataFetcher
from v5.caretaker.decision_engine import DecisionEngine
from v5.caretaker.execution_engine import ExecutionEngine
from v5.caretaker.rolling_logic import RollBuilder
from v5.utils.ib_connection import IBConnectionManager
from v5.utils.trading_calendar import (
    is_trading_day,
    is_market_open,
    validate_before_market_close,
    MarketValidationError
)
from v5.data.strategy_repository import StrategyRepository
from v5.data.rl_logger import RLExperienceLogger  # V5 native implementation
from v5.config.caretaker_config import CARETAKER_CONFIG

logger = logging.getLogger(__name__)


# =============================================================================
# Caretaker Bot
# =============================================================================

class CaretakerBot:
    """
    Main caretaker bot for position monitoring and management.

    Orchestrates:
    1. Reading open positions from Delta Lake
    2. Fetching live Greeks from IB API
    3. Evaluating decision rules
    4. Executing closes/rolls
    5. Logging snapshots and decisions to Delta Lake

    Attributes:
        strategy_repo: V5 StrategyRepository (Delta Lake-based)
        rl_logger: V5 RLExperienceLogger (Delta Lake-based)
        ib_conn: IB connection manager
        data_fetcher: IB data fetcher
        decision_engine: Decision engine
        execution_engine: Execution engine
        config: Caretaker configuration
        dry_run: If True, don't place actual orders
    """

    # Market schedule (ET)
    MARKET_OPEN_HOUR = 9
    MARKET_OPEN_MINUTE = 30
    MARKET_CLOSE_HOUR = 16
    MARKET_CLOSE_MINUTE = 0

    def __init__(
        self,
        lake_dir: Optional[Path] = None,
        config: Dict[str, Any] = None,
        dry_run: bool = False,
        enable_rl_logger: bool = True,
        shutdown_event: Optional[asyncio.Event] = None
    ):
        """
        Initialize caretaker bot.

        Args:
            lake_dir: Optional path to Delta Lake directory
            config: Caretaker configuration (default: CARETAKER_CONFIG)
            dry_run: If True, simulate execution without placing orders
            enable_rl_logger: If False, don't initialize RL logger (for testing)
            shutdown_event: Optional asyncio.Event for graceful shutdown signal
        """
        self.config = config if config else CARETAKER_CONFIG
        self.dry_run = dry_run
        self.shutdown_event = shutdown_event or asyncio.Event()  # Default: never set

        # Initialize components
        self.strategy_repo = StrategyRepository(lake_dir)

        # Initialize V5 RL logger (Delta Lake-based)
        if enable_rl_logger:
            self.rl_logger = RLExperienceLogger(lake_dir)
        else:
            self.rl_logger = None

        self.ib_conn = IBConnectionManager(client_id=103)  # Fixed ID for caretaker
        self.data_fetcher = IBDataFetcher(self.ib_conn)
        self.decision_engine = DecisionEngine(self.config)
        self.roll_builder = RollBuilder(self.config)
        self.execution_engine = ExecutionEngine(
            self.ib_conn,
            self.strategy_repo,
            self.roll_builder,
            dry_run=dry_run
        )

        self.logger = logger

        # VIX tracking (for logging/analysis, not for interval adjustment)
        self.last_vix_check = None
        self.current_vix = None

        if dry_run:
            self.logger.warning("DRY RUN MODE - No actual orders will be placed")

    # -------------------------------------------------------------------------
    # Lifecycle Methods
    # -------------------------------------------------------------------------

    async def start(self) -> None:
        """
        Start caretaker bot monitoring loop.

        Connects to IB, syncs time, waits for market open,
        runs monitoring cycle until market close.
        """
        self.logger.info("=" * 70)
        self.logger.info("CARETAKER BOT STARTING")
        self.logger.info("=" * 70)

        try:
            # Step 1: Connect to IB
            self.logger.info("Step 1: Connecting to IB Gateway...")
            success = await self.ib_conn.connect()

            if not success:
                self.logger.error("Failed to connect to IB Gateway")
                return

            # Step 2: Sync time with IB server
            self.logger.info("Step 2: Synchronizing time with IB server...")
            ib_time = await self.sync_time_with_ib()
            self.logger.info(f"IB Server time: {ib_time}")

            # Step 3: Wait until market open (9:30 AM ET)
            self.logger.info("Step 3: Waiting for market open (9:30 AM ET)...")
            await self.wait_for_market_open(ib_time)

            # Step 4: Start monitoring cycle
            self.logger.info("Step 4: Starting monitoring cycle (9:30 AM - 4:00 PM ET)...")
            await self.start_monitoring_until_close()

            # Step 5: Market close - final cycle
            self.logger.info("Step 5: Market closed - final monitoring cycle...")
            await self.final_monitoring_cycle()

        except Exception as e:
            self.logger.error(f"Fatal error: {e}", exc_info=True)
            raise

        finally:
            # Step 6: Disconnect and exit
            self.logger.info("Step 6: Disconnecting from IB Gateway...")
            await self.ib_conn.disconnect()
            self.logger.info("CARETAKER BOT EXITING")
            self.logger.info("=" * 70)

    def _utc_to_et(self, utc_time: datetime) -> datetime:
        """
        Convert UTC datetime to Eastern Time (ET).

        Args:
            utc_time: UTC datetime (naive or timezone-aware)

        Returns:
            Eastern Time datetime (naive, for local comparisons)
        """
        # Ensure UTC time is timezone-aware
        if utc_time.tzinfo is None:
            utc_time = utc_time.replace(tzinfo=timezone.utc)

        # Convert to Eastern Time (handles DST automatically)
        et_tz = ZoneInfo("America/New_York")
        et_time = utc_time.astimezone(et_tz)

        # Return naive datetime for easy comparison with market hours
        return et_time.replace(tzinfo=None)

    async def sync_time_with_ib(self) -> datetime:
        """
        Synchronize caretaker time with IB server time.

        Returns:
            IB server time converted to Eastern Time (datetime)
        """
        try:
            server_time_utc = await self.ib_conn.ib.reqCurrentTimeAsync()
            server_time_et = self._utc_to_et(server_time_utc)
            self.logger.info(f"IB Server time (UTC): {server_time_utc}")
            self.logger.info(f"IB Server time (ET):  {server_time_et}")
            return server_time_et
        except Exception as e:
            self.logger.error(f"Failed to get IB server time: {e}")
            # Fallback to local system time (assuming server is in ET)
            return datetime.now()

    async def wait_for_market_open(self, ib_time: datetime) -> None:
        """
        Wait until market open (9:30 AM ET).

        Args:
            ib_time: Current IB server time
        """
        market_open = ib_time.replace(
            hour=self.MARKET_OPEN_HOUR,
            minute=self.MARKET_OPEN_MINUTE,
            second=0,
            microsecond=0
        )

        if ib_time < market_open:
            wait_seconds = (market_open - ib_time).total_seconds()
            wait_minutes = wait_seconds / 60

            self.logger.info(
                f"Market not yet open. Waiting {wait_minutes:.1f} minutes..."
            )
            self.logger.info(f"Current time: {ib_time.strftime('%H:%M:%S')}")
            self.logger.info(f"Market opens: {market_open.strftime('%H:%M:%S')}")

            # Wait in 30-second increments to check for shutdown signal
            check_interval = 30  # seconds
            elapsed = 0
            while elapsed < wait_seconds:
                if self.shutdown_event.is_set():
                    self.logger.warning("Shutdown signal received - stopping wait for market open")
                    return

                remaining = wait_seconds - elapsed
                sleep_time = min(check_interval, remaining)
                await asyncio.sleep(sleep_time)
                elapsed += sleep_time

            self.logger.info("Market open! Starting monitoring...")
        else:
            self.logger.warning(
                f"Current time {ib_time.strftime('%H:%M:%S')} is after market open"
            )
            self.logger.info("Starting monitoring immediately...")

    async def start_monitoring_until_close(self) -> None:
        """
        Run monitoring loop until market close (4:00 PM ET).
        """
        while True:
            try:
                # Check for shutdown signal
                if self.shutdown_event.is_set():
                    self.logger.warning("Shutdown signal received - stopping monitoring")
                    break

                # Check current time from IB server (converts UTC → ET)
                server_time_utc = await self.ib_conn.ib.reqCurrentTimeAsync()
                server_time = self._utc_to_et(server_time_utc)

                # Market close time
                market_close = server_time.replace(
                    hour=self.MARKET_CLOSE_HOUR,
                    minute=self.MARKET_CLOSE_MINUTE,
                    second=0,
                    microsecond=0
                )

                # Exit if past market close
                if server_time >= market_close:
                    self.logger.info(
                        f"Market closed at {server_time.strftime('%H:%M:%S')}. "
                        f"Stopping monitoring."
                    )
                    break

                # Log monitoring cycle
                self.logger.debug(f"Monitoring cycle at {server_time.strftime('%H:%M:%S')}")

                # Check and log VIX (every 15 minutes, for analysis only)
                if self.config.get("log_vix", False):
                    await self._check_and_log_vix()

                # Run one monitoring cycle
                await self._monitor_cycle()

                # Adaptive sleep until next cycle
                interval = self._get_adaptive_interval(server_time)
                self.logger.debug(f"Sleeping {interval}s until next cycle...")
                await asyncio.sleep(interval)

            except Exception as e:
                self.logger.error(f"Error in monitoring cycle: {e}", exc_info=True)
                await asyncio.sleep(60)  # Wait 1 minute before retry

    async def final_monitoring_cycle(self) -> None:
        """
        One final monitoring cycle after market close.
        """
        self.logger.info("Running final monitoring cycle...")
        await self._monitor_cycle()
        self.logger.info("Final monitoring cycle complete.")

    # -------------------------------------------------------------------------
    # Monitoring Cycle
    # -------------------------------------------------------------------------

    async def _monitor_cycle(self) -> None:
        """
        Single monitoring cycle - check all positions.
        """
        try:
            # Get open positions from Delta Lake
            open_positions = self.strategy_repo.get_open_positions()

            if not open_positions:
                self.logger.debug("No open positions to monitor")
                return

            self.logger.info(f"Checking {len(open_positions)} open positions")

            for position in open_positions:
                try:
                    await self._monitor_position(position)
                except Exception as e:
                    self.logger.error(
                        f"Error monitoring position {position['id']}: {e}",
                        exc_info=True
                    )

            self.logger.debug("Monitoring cycle complete")

        except Exception as e:
            self.logger.error(f"Error in monitoring cycle: {e}", exc_info=True)

    async def _monitor_position(self, position: Dict[str, Any]) -> None:
        """
        Monitor a single position.

        Args:
            position: Position dict from V4 database
        """
        strategy_id = position['id']
        symbol = position['symbol']
        strategy_type = position['strategy_type']

        self.logger.debug(
            f"Monitoring position {strategy_id}: {symbol} {strategy_type}"
        )

        # Fetch live data from IB
        try:
            snapshot = await self.data_fetcher.fetch_live_position_data(
                strategy_id,
                position,
                self.strategy_repo  # Changed from v4_logger
            )

            # Fetch underlying data (for catastrophe protection)
            underlying_data = await self._fetch_underlying_data(symbol)

            # Evaluate decision rules
            decision = self.decision_engine.evaluate(snapshot, underlying_data)

            # Attach decision to snapshot
            snapshot.decision = decision

            # Log snapshot for RL training
            episode_id = self.rl_logger.get_episode_id_for_position(strategy_id)
            if episode_id:
                # Prepare state for RL
                state = {
                    'greeks': {
                        'delta': snapshot.net_delta,
                        'gamma': snapshot.net_gamma,
                        'theta': snapshot.net_theta,
                        'vega': snapshot.net_vega
                    },
                    'pnl': {
                        'upl': snapshot.upl,
                        'upl_pct': snapshot.upl_percent
                    },
                    'time': {
                        'dte': snapshot.dte_current,
                        'days_in_position': (datetime.now() - datetime.strptime(snapshot.entry_date, '%Y-%m-%d')).days
                    },
                    'market': {
                        'underlying': underlying_data.get('current_price', 0.0),
                        'iv': snapshot.iv_avg,
                        '1h_change': underlying_data.get('1h_change', 0.0)
                    }
                }

                # Prepare decision for RL
                rl_decision = {
                    'action': decision.action.value,
                    'urgency': decision.urgency.value,
                    'rule': decision.rule,
                    'reason': decision.reason,
                    'confidence': self._calculate_confidence(snapshot, decision)
                }

                # Determine if this is a terminal state (position closing)
                is_done = decision.action.value == 'CLOSE'

                # Log snapshot
                self.rl_logger.log_snapshot(
                    timestamp=datetime.now(),
                    episode_id=episode_id,
                    position_id=strategy_id,
                    state=state,
                    decision=rl_decision,
                    done=is_done
                )

            # Execute if not HOLD
            if not decision.is_hold():
                self.logger.info(
                    f"Position {strategy_id}: {decision.action.value} - {decision.reason}"
                )

                # Validate market is open before executing (unless it's an IMMEDIATE urgency)
                if decision.urgency.value != "IMMEDIATE":
                    if not is_market_open():
                        self.logger.warning(
                            f"Market is closed, skipping execution for position {strategy_id}. "
                            f"Will retry when market opens."
                        )
                        continue

                # Check if we're approaching market close (warn)
                if validate_before_market_close(minutes_before_close=30):
                    self.logger.warning(
                        f"Position {strategy_id}: Executing within 30 minutes of market close!"
                    )

                # Get current underlying price for rolls
                current_price = underlying_data.get("current_price", None)

                # Execute decision
                result = await self.execution_engine.execute(
                    snapshot,
                    decision,
                    current_price
                )

                # Log decision to database
                self._log_decision(position, snapshot, decision, result)

                # Close episode if position was closed
                if episode_id and result.success and decision.action.value == 'CLOSE':
                    outcome = 'success' if snapshot.upl > 0 else 'failure' if snapshot.upl < 0 else 'breakeven'
                    self.rl_logger.close_episode(
                        episode_id=episode_id,
                        final_pnl=snapshot.upl,
                        outcome=outcome
                    )

            # Store snapshot in database
            self._log_snapshot(position, snapshot, decision)

        except Exception as e:
            self.logger.error(f"Error monitoring position {strategy_id}: {e}", exc_info=True)

    async def _fetch_underlying_data(self, symbol: str) -> Dict[str, Any]:
        """
        Fetch underlying market data for catastrophe protection.

        Args:
            symbol: Underlying symbol

        Returns:
            Dict with underlying data (1h_change, current_price, etc.)
        """
        try:
            # Fetch current price
            current_price = await self.data_fetcher.fetch_underlying_price(symbol)

            # Fetch 1-hour change
            change_1h = await self.data_fetcher.fetch_underlying_1h_change(symbol)

            return {
                "current_price": current_price,
                "1h_change": change_1h,
                "iv_change_percent": 0.0,  # TODO: Implement IV change tracking
            }
        except Exception as e:
            self.logger.error(f"Error fetching underlying data for {symbol}: {e}")
            return {}

    def _get_adaptive_interval(self, ib_time: datetime) -> int:
        """
        Get adaptive monitoring interval based on time of day.

        Args:
            ib_time: Current IB server time

        Returns:
            Interval in seconds
        """
        # Pre-market (before 9:30): Check every 5 minutes
        if ib_time.hour < self.MARKET_OPEN_HOUR or (
            ib_time.hour == self.MARKET_OPEN_HOUR and
            ib_time.minute < self.MARKET_OPEN_MINUTE
        ):
            return self.config["check_interval_after_hours"]

        # After hours (after 16:00): Check every 10 minutes
        if ib_time.hour >= self.MARKET_CLOSE_HOUR:
            return self.config["check_interval_after_hours"]

        # Market hours (9:30 - 16:00): Check every 5 minutes
        # Bracket orders handle fast shocks, caretaker monitors gradual changes
        return self.config["check_interval_normal"]

    async def _check_and_log_vix(self) -> None:
        """
        Check VIX every 15 minutes and log for analysis.

        VIX is NOT used for monitoring interval adjustment (brackets handle shocks).
        VIX is only logged for historical analysis and correlation studies.
        """
        from datetime import datetime, timedelta

        now = datetime.now()

        # Check if it's time to update VIX (every 15 minutes)
        if self.last_vix_check is None or \
           (now - self.last_vix_check).total_seconds() >= self.config["vix_check_interval"]:

            try:
                vix_value = await self.data_fetcher.fetch_underlying_price('VIX')

                if vix_value:
                    self.current_vix = vix_value
                    self.last_vix_check = now

                    # Log VIX for analysis
                    self.logger.info(
                        f"VIX Update: {vix_value:.2f} "
                        f"(next check in {self.config['vix_check_interval']}s)"
                    )

                    # Optional: Store in database for historical analysis
                    # TODO: Add VIX logging to database if needed
                else:
                    self.logger.warning("Failed to fetch VIX value")

            except Exception as e:
                self.logger.error(f"Error checking VIX: {e}")

    # -------------------------------------------------------------------------
    # Logging Methods
    # -------------------------------------------------------------------------

    def _log_snapshot(
        self,
        position: Dict[str, Any],
        snapshot: PositionSnapshot,
        decision: Decision
    ) -> None:
        """
        Store snapshot in V4 database.

        Args:
            position: Position dict from V4
            snapshot: Position snapshot
            decision: Caretaker decision
        """
        try:
            # TODO: Implement log_snapshot method in V4 StrategyLogger
            # For now, just log to console
            self.logger.debug(
                f"Snapshot: {snapshot.symbol} {snapshot.strategy_type} "
                f"UPL={snapshot.upl_percent:.0f}% DTE={snapshot.dte_current} "
                f"Decision={decision.action.value}"
            )
        except Exception as e:
            self.logger.error(f"Error logging snapshot: {e}")

    def _log_decision(
        self,
        position: Dict[str, Any],
        snapshot: PositionSnapshot,
        decision: Decision,
        result
    ) -> None:
        """
        Store decision in V4 database.

        Args:
            position: Position dict from V4
            snapshot: Position snapshot
            decision: Caretaker decision
            result: Execution result
        """
        try:
            # TODO: Implement log_decision method in V4 StrategyLogger
            # For now, just log to console
            self.logger.info(
                f"Decision: {snapshot.symbol} {snapshot.strategy_type} "
                f"{decision.action.value} ({decision.rule}) "
                f"Success={result.success}"
            )
        except Exception as e:
            self.logger.error(f"Error logging decision: {e}")

    def _calculate_confidence(
        self,
        snapshot: PositionSnapshot,
        decision: Decision
    ) -> float:
        """
        Calculate confidence score for a decision (0.0 to 1.0).

        Confidence is based on:
        1. Signal strength (how far past threshold)
        2. Risk level (higher urgency = higher confidence)
        3. Time to expiration (closer to DTE limits = higher confidence)

        Args:
            snapshot: Position snapshot
            decision: Caretaker decision

        Returns:
            Confidence score between 0.0 and 1.0
        """
        confidence = 0.5  # Base confidence

        # Factor 1: Urgency (higher urgency = higher confidence)
        urgency_weights = {
            'IMMEDIATE': 0.3,
            'HIGH': 0.2,
            'NORMAL': 0.1
        }
        confidence += urgency_weights.get(decision.urgency.value, 0.1)

        # Factor 2: Signal strength for key rules
        if decision.rule == 'take_profit_80pct':
            # How far past 80%? (e.g., 85% = higher confidence than 81%)
            excess = snapshot.upl_percent - 80
            confidence += min(excess / 20, 0.2)  # Max +0.2 for very high profits

        elif decision.rule == 'stop_loss_2x':
            # How far past -200%? (e.g., -250% = higher confidence)
            excess = abs(snapshot.upl_percent) - 200
            confidence += min(excess / 50, 0.15)  # Max +0.15

        elif decision.rule.startswith('delta_risk'):
            # How far past delta limit?
            limit = snapshot.delta_risk_limit
            excess = abs(snapshot.net_delta) - limit
            confidence += min(excess / 0.1, 0.2)  # Max +0.2

        elif decision.rule.startswith('dte_roll'):
            # Closer to DTE limits = higher confidence
            if snapshot.dte_current <= 5:
                confidence += 0.25  # Force roll zone
            elif snapshot.dte_current <= 7:
                confidence += 0.15  # Roll window end

        # Factor 3: Time-based confidence
        # Decisions closer to expiration are more critical
        if snapshot.dte_current <= 7:
            confidence += 0.1

        # Clamp to valid range
        return max(0.0, min(1.0, confidence))


# =============================================================================
# Main (for testing)
# =============================================================================

if __name__ == "__main__":
    import logging

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    async def main():
        print("=" * 70)
        print("Caretaker Bot Test")
        print("=" * 70)

        # Create bot (dry run mode)
        bot = CaretakerBot(dry_run=True)

        # Test connection
        print("\nTesting IB connection...")
        success = await bot.ib_conn.connect()

        if success:
            print("✓ Connected to IB Gateway")

            # Test time sync
            ib_time = await bot.sync_time_with_ib()
            print(f"✓ IB Server time: {ib_time}")

            # Test monitoring cycle (single iteration)
            print("\nRunning one monitoring cycle...")
            await bot._monitor_cycle()

            await bot.ib_conn.disconnect()
            print("✓ Disconnected from IB Gateway")
        else:
            print("✗ Failed to connect to IB Gateway")

        print("\n✓ Test complete")

    asyncio.run(main())
