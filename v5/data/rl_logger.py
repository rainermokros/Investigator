"""
V5 RL Experience Logger - Delta Lake Implementation

Logs all decisions for reinforcement learning training using Delta Lake storage.
This replaces v4.data.rl_logger with a native V5 implementation.

Classes:
    RLExperienceLogger: Delta Lake-based RL experience logger

Usage:
    from v5.data.rl_logger import RLExperienceLogger

    rl_logger = RLExperienceLogger()

    # Log entry decision
    rl_logger.log_entry_decision(
        timestamp=datetime.now(),
        symbol='SPY',
        state={'price': 450.0, 'iv': 0.18},
        available_actions={'IC': {'credit': 2.0}},
        action_taken={'strategy': 'IC', 'credit': 2.0},
        decision_reason='highest_net_credit',
        episode_id='SPY_20260119_100000'
    )

    # Link to execution after successful trade
    rl_logger.link_execution_to_episode('SPY_20260119_100000', 123)

    # Log monitoring snapshot
    rl_logger.log_snapshot(
        timestamp=datetime.now(),
        episode_id='SPY_20260119_100000',
        position_id=123,
        state={'greeks': {'delta': 0.15}},
        decision={'action': 'HOLD'},
        done=False
    )

    # Close episode when position exits
    rl_logger.close_episode('SPY_20260119_100000', final_pnl=150.0, outcome='success')
"""

import json
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from pathlib import Path

import polars as pl
import deltalake as dl

from v5.config.constants import DELTA_TABLES


logger = logging.getLogger(__name__)


class RLExperienceLogger:
    """
    Log all decisions for RL training using Delta Lake.

    Creates and maintains three Delta Lake tables:
    1. rl_entry_decisions: Entry decisions with state and available actions
    2. rl_snapshots: Monitoring snapshots with state and decisions
    3. rl_episodes: Episode summaries with outcomes

    This is a V5-native implementation that replaces v4.data.rl_logger.

    Attributes:
        lake_dir: Path to Delta Lake directory
        logger: Logger instance
        last_episode_id: Most recent episode ID logged
    """

    def __init__(self, lake_dir: Optional[Path] = None):
        """
        Initialize RL experience logger.

        Args:
            lake_dir: Path to Delta Lake directory (default: from constants)
        """
        if lake_dir is None:
            lake_dir = DELTA_TABLES["rl_entry_decisions"].parent

        self.lake_dir = lake_dir
        self.entry_decisions_path = self.lake_dir / "rl_entry_decisions"
        self.snapshots_path = self.lake_dir / "rl_snapshots"
        self.episodes_path = self.lake_dir / "rl_episodes"
        self.last_episode_id: Optional[str] = None

        # Initialize tables
        self._init_tables()

    def _init_tables(self) -> None:
        """Create Delta Lake tables if they don't exist."""
        # Entry decisions table
        self._create_entry_decisions_table()

        # Snapshots table
        self._create_snapshots_table()

        # Episodes table
        self._create_episodes_table()

        logger.debug("RL logger Delta Lake tables initialized")

    def _create_entry_decisions_table(self) -> None:
        """Create rl_entry_decisions table if it doesn't exist."""
        if (self.entry_decisions_path / "_delta_log").exists():
            return

        schema = {
            'decision_id': pl.Int64,
            'timestamp': pl.Datetime,
            'symbol': pl.Utf8,
            'episode_id': pl.Utf8,
            'state_json': pl.Utf8,
            'available_actions_json': pl.Utf8,
            'action_taken_json': pl.Utf8,
            'decision_reason': pl.Utf8,
            'execution_id': pl.Int64,
            'outcome_json': pl.Utf8,
            'final_pnl': pl.Float64,
            'created_at': pl.Datetime,
        }

        # Create empty table with schema
        df = pl.DataFrame(schema)
        dl.write_deltatable(
            str(self.entry_decisions_path),
            df,
            mode='overwrite',
            schema=schema
        )

        logger.info(f"Created rl_entry_decisions table at {self.entry_decisions_path}")

    def _create_snapshots_table(self) -> None:
        """Create rl_snapshots table if it doesn't exist."""
        if (self.snapshots_path / "_delta_log").exists():
            return

        schema = {
            'snapshot_id': pl.Int64,
            'timestamp': pl.Datetime,
            'episode_id': pl.Utf8,
            'position_id': pl.Int64,
            'state_json': pl.Utf8,
            'decision_json': pl.Utf8,
            'reward': pl.Float64,
            'done': pl.Boolean,
            'created_at': pl.Datetime,
        }

        df = pl.DataFrame(schema)
        dl.write_deltatable(
            str(self.snapshots_path),
            df,
            mode='overwrite',
            schema=schema
        )

        logger.info(f"Created rl_snapshots table at {self.snapshots_path}")

    def _create_episodes_table(self) -> None:
        """Create rl_episodes table if it doesn't exist."""
        if (self.episodes_path / "_delta_log").exists():
            return

        schema = {
            'episode_id': pl.Utf8,
            'environment': pl.Utf8,
            'start_time': pl.Datetime,
            'end_time': pl.Datetime,
            'total_reward': pl.Float64,
            'length': pl.Int64,
            'outcome': pl.Utf8,
            'entry_decision_id': pl.Int64,
            'snapshots_count': pl.Int64,
            'created_at': pl.Datetime,
        }

        df = pl.DataFrame(schema)
        dl.write_deltatable(
            str(self.episodes_path),
            df,
            mode='overwrite',
            schema=schema
        )

        logger.info(f"Created rl_episodes table at {self.episodes_path}")

    def log_entry_decision(
        self,
        timestamp: datetime,
        symbol: str,
        state: Dict[str, Any],
        available_actions: Dict[str, Any],
        action_taken: Dict[str, Any],
        decision_reason: str,
        episode_id: str
    ) -> int:
        """
        Log entry decision for RL training.

        Args:
            timestamp: Decision timestamp
            symbol: Underlying symbol (SPY, QQQ, IWM)
            state: Market state (price, IV, VIX, features, etc.)
            available_actions: All strategies evaluated with their credits
            action_taken: Selected strategy and its details
            decision_reason: Why this action was taken
            episode_id: Unique episode ID to link entry → monitoring → exit

        Returns:
            decision_id: Primary key of the logged decision
        """
        try:
            # Get next decision_id
            decision_id = self._get_next_id('decision_id', self.entry_decisions_path)

            # Create record
            record = {
                'decision_id': decision_id,
                'timestamp': timestamp,
                'symbol': symbol,
                'episode_id': episode_id,
                'state_json': json.dumps(state, default=str),
                'available_actions_json': json.dumps(available_actions, default=str),
                'action_taken_json': json.dumps(action_taken, default=str),
                'decision_reason': decision_reason,
                'execution_id': None,
                'outcome_json': None,
                'final_pnl': None,
                'created_at': datetime.now(),
            }

            df = pl.DataFrame([record])
            dl.write_deltatable(
                str(self.entry_decisions_path),
                df,
                mode='append'
            )

            self.last_episode_id = episode_id
            logger.info(
                f"Logged entry decision: {episode_id} | "
                f"Symbol: {symbol} | Action: {action_taken.get('strategy', 'N/A')}"
            )
            return decision_id

        except Exception as e:
            logger.error(f"Failed to log entry decision: {e}", exc_info=True)
            raise

    def link_execution_to_episode(self, episode_id: str, execution_id: int) -> bool:
        """
        Link execution to episode after successful trade.

        Args:
            episode_id: Episode ID from entry decision
            execution_id: Strategy execution ID

        Returns:
            True if linked successfully
        """
        try:
            dt = dl.DeltaTable(str(self.entry_decisions_path))

            # Read existing record
            existing = pl.from_pandas(
                dt.to_pandas(filters=f"episode_id = '{episode_id}'")
            )

            if existing.is_empty():
                logger.warning(f"No entry decision found for episode {episode_id}")
                return False

            # Update execution_id
            updated = existing.with_columns([
                pl.lit(execution_id).alias('execution_id')
            ])

            # Delete old and write new (Delta Lake workaround for updates)
            dt.delete(f"episode_id = '{episode_id}'")
            dl.write_deltatable(
                str(self.entry_decisions_path),
                updated,
                mode='append'
            )

            logger.info(f"Linked execution {execution_id} to episode {episode_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to link execution to episode: {e}", exc_info=True)
            return False

    def log_snapshot(
        self,
        timestamp: datetime,
        episode_id: str,
        position_id: int,
        state: Dict[str, Any],
        decision: Dict[str, Any],
        reward: float = 0.0,
        done: bool = False
    ) -> int:
        """
        Log monitoring snapshot for RL training.

        Args:
            timestamp: Snapshot timestamp
            episode_id: Episode ID to link with entry decision
            position_id: Strategy execution ID
            state: Current state (Greeks, P/L, market conditions)
            decision: Decision made (CLOSE, ROLL, HOLD)
            reward: Reward for this step (optional)
            done: True if position closed (terminal state)

        Returns:
            snapshot_id: Primary key of the logged snapshot
        """
        try:
            # Get next snapshot_id
            snapshot_id = self._get_next_id('snapshot_id', self.snapshots_path)

            # Create record
            record = {
                'snapshot_id': snapshot_id,
                'timestamp': timestamp,
                'episode_id': episode_id,
                'position_id': position_id,
                'state_json': json.dumps(state, default=str),
                'decision_json': json.dumps(decision, default=str),
                'reward': reward,
                'done': done,
                'created_at': datetime.now(),
            }

            df = pl.DataFrame([record])
            dl.write_deltatable(
                str(self.snapshots_path),
                df,
                mode='append'
            )

            logger.debug(
                f"Logged snapshot: {episode_id} | "
                f"Action: {decision.get('action', 'N/A')} | "
                f"Done: {done}"
            )
            return snapshot_id

        except Exception as e:
            logger.error(f"Failed to log snapshot: {e}", exc_info=True)
            raise

    def close_episode(
        self,
        episode_id: str,
        final_pnl: float,
        outcome: str
    ) -> bool:
        """
        Complete episode and calculate summary.

        Args:
            episode_id: Episode ID to close
            final_pnl: Final profit/loss in dollars
            outcome: Outcome category ('success', 'failure', 'breakeven')

        Returns:
            True if episode closed successfully
        """
        try:
            # Get episode length
            dt_snapshots = dl.DeltaTable(str(self.snapshots_path))
            snapshots = pl.from_pandas(
                dt_snapshots.to_pandas(filters=f"episode_id = '{episode_id}'")
            )
            length = len(snapshots)

            # Get entry decision
            dt_entry = dl.DeltaTable(str(self.entry_decisions_path))
            entry = pl.from_pandas(
                dt_entry.to_pandas(filters=f"episode_id = '{episode_id}'")
            )

            if entry.is_empty():
                logger.warning(f"No entry decision found for episode {episode_id}")
                return False

            entry_decision_id = entry['decision_id'][0]
            start_time = entry['timestamp'][0]

            # Update entry decision with outcome
            updated_entry = entry.with_columns([
                pl.lit(final_pnl).alias('final_pnl'),
                pl.lit(json.dumps({'outcome': outcome, 'total_snapshots': length})).alias('outcome_json')
            ])

            dt_entry.delete(f"episode_id = '{episode_id}'")
            dl.write_deltatable(
                str(self.entry_decisions_path),
                updated_entry,
                mode='append'
            )

            # Create or update episode summary
            episode_record = {
                'episode_id': episode_id,
                'environment': 'entry',
                'start_time': start_time,
                'end_time': datetime.now(),
                'total_reward': final_pnl,
                'length': length,
                'outcome': outcome,
                'entry_decision_id': entry_decision_id,
                'snapshots_count': length,
                'created_at': datetime.now(),
            }

            episode_df = pl.DataFrame([episode_record])

            # Check if episode already exists
            dt_episodes = dl.DeltaTable(str(self.episodes_path))
            existing = pl.from_pandas(
                dt_episodes.to_pandas(filters=f"episode_id = '{episode_id}'")
            )

            if not existing.is_empty():
                dt_episodes.delete(f"episode_id = '{episode_id}'")

            dl.write_deltatable(
                str(self.episodes_path),
                episode_df,
                mode='append'
            )

            logger.info(
                f"Closed episode: {episode_id} | "
                f"P/L: ${final_pnl:.2f} | "
                f"Outcome: {outcome} | "
                f"Length: {length} snapshots"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to close episode: {e}", exc_info=True)
            return False

    def get_episode_id_for_position(self, execution_id: int) -> Optional[str]:
        """
        Get episode_id from execution_id.

        Args:
            execution_id: Strategy execution ID

        Returns:
            Episode ID if found, None otherwise
        """
        try:
            dt = dl.DeltaTable(str(self.entry_decisions_path))
            result = pl.from_pandas(
                dt.to_pandas(filters=f"execution_id = {execution_id}")
            )

            if result.is_empty():
                return None

            return result['episode_id'][0]

        except Exception as e:
            logger.error(f"Failed to get episode_id for execution {execution_id}: {e}")
            return None

    def get_episode_snapshots(self, episode_id: str) -> List[Dict[str, Any]]:
        """
        Get all snapshots for an episode.

        Args:
            episode_id: Episode ID

        Returns:
            List of snapshot dictionaries
        """
        try:
            dt = dl.DeltaTable(str(self.snapshots_path))
            snapshots = pl.from_pandas(
                dt.to_pandas(filters=f"episode_id = '{episode_id}'")
            ).sort('timestamp')

            if snapshots.is_empty():
                return []

            result = []
            for row in snapshots.iter_rows(named=True):
                result.append({
                    'snapshot_id': row['snapshot_id'],
                    'timestamp': row['timestamp'],
                    'position_id': row['position_id'],
                    'state': json.loads(row['state_json']),
                    'decision': json.loads(row['decision_json']),
                    'reward': row['reward'],
                    'done': row['done'],
                })

            return result

        except Exception as e:
            logger.error(f"Failed to get snapshots for episode {episode_id}: {e}")
            return []

    def get_open_episodes(self) -> List[Dict[str, Any]]:
        """
        Get all episodes that haven't been closed yet.

        Returns:
            List of episode dictionaries
        """
        try:
            # Get all entry decisions
            dt_entry = dl.DeltaTable(str(self.entry_decisions_path))
            all_entries = pl.from_pandas(dt_entry.to_pandas())

            # Get all closed episodes
            dt_episodes = dl.DeltaTable(str(self.episodes_path))
            closed_episodes = pl.from_pandas(dt_episodes.to_pandas())
            closed_ids = closed_episodes['episode_id'].to_list() if not closed_episodes.is_empty() else []

            # Filter out closed episodes
            if closed_ids:
                open_entries = all_entries.filter(
                    ~pl.col('episode_id').is_in(closed_ids)
                )
            else:
                open_entries = all_entries

            result = []
            for row in open_entries.iter_rows(named=True):
                result.append({
                    'episode_id': row['episode_id'],
                    'timestamp': row['timestamp'],
                    'symbol': row['symbol'],
                    'execution_id': row['execution_id'],
                    'state': json.loads(row['state_json']),
                    'available_actions': json.loads(row['available_actions_json']),
                    'action_taken': json.loads(row['action_taken_json']),
                })

            return result

        except Exception as e:
            logger.error(f"Failed to get open episodes: {e}")
            return []

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get RL data collection statistics.

        Returns:
            Dictionary with statistics
        """
        try:
            stats = {}

            # Entry decisions
            dt_entry = dl.DeltaTable(str(self.entry_decisions_path))
            entry_data = pl.from_pandas(dt_entry.to_pandas())
            stats['total_entry_decisions'] = len(entry_data)

            # Snapshots
            dt_snapshots = dl.DeltaTable(str(self.snapshots_path))
            snapshot_data = pl.from_pandas(dt_snapshots.to_pandas())
            stats['total_snapshots'] = len(snapshot_data)

            # Episodes
            dt_episodes = dl.DeltaTable(str(self.episodes_path))
            episode_data = pl.from_pandas(dt_episodes.to_pandas())
            stats['total_episodes'] = len(episode_data)

            # Open episodes
            open_episodes = self.get_open_episodes()
            stats['open_episodes'] = len(open_episodes)

            # Average episode length
            if not episode_data.is_empty():
                avg_length = episode_data['length'].mean()
                stats['avg_episode_length'] = round(avg_length, 1) if avg_length else 0
            else:
                stats['avg_episode_length'] = 0

            # Average reward
            if not episode_data.is_empty():
                avg_reward = episode_data['total_reward'].mean()
                stats['avg_reward'] = round(avg_reward, 2) if avg_reward else 0
            else:
                stats['avg_reward'] = 0

            # Outcome distribution
            if not episode_data.is_empty():
                outcome_dist = episode_data.group_by('outcome').agg(
                    pl.len().alias('count')
                ).to_dict(as_series=False)
                stats['outcome_distribution'] = dict(zip(
                    outcome_dist['outcome'],
                    outcome_dist['count']
                ))
            else:
                stats['outcome_distribution'] = {}

            return stats

        except Exception as e:
            logger.error(f"Failed to get statistics: {e}")
            return {}

    def _get_next_id(self, id_column: str, table_path: Path) -> int:
        """
        Get next ID for a table.

        Args:
            id_column: Name of the ID column
            table_path: Path to Delta Lake table

        Returns:
            Next ID to use
        """
        try:
            dt = dl.DeltaTable(str(table_path))
            data = pl.from_pandas(dt.to_pandas())

            if data.is_empty():
                return 1

            max_id = data[id_column].max()
            return int(max_id) + 1 if max_id is not None else 1

        except Exception as e:
            logger.warning(f"Could not get max ID for {id_column}, using 1: {e}")
            return 1


# =============================================================================
# Convenience Functions
# =============================================================================

def get_rl_logger() -> RLExperienceLogger:
    """Get an RLExperienceLogger instance (convenience function)."""
    return RLExperienceLogger()
