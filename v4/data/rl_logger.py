"""
RL Experience Logger - Collects data for future RL training

This module logs all decisions for reinforcement learning training:
- Entry decisions: State, available actions, action taken
- Monitoring snapshots: Greeks, P/L, decisions at each timestep
- Episode completion: Final outcomes and total rewards

Usage:
    from v4.data.rl_logger import RLExperienceLogger

    rl_logger = RLExperienceLogger()

    # Log entry decision
    rl_logger.log_entry_decision(
        timestamp=datetime.now(),
        symbol='SPY',
        state={'price': 450.0, 'iv': 0.18, ...},
        available_actions={'IC': {'credit': 2.0}, 'CS': {'credit': 1.5}, ...},
        action_taken={'strategy': 'IC', 'credit': 2.0},
        decision_reason='highest_net_credit',
        episode_id='SPY_20260118_100000'
    )

    # Link to execution after successful trade
    rl_logger.link_execution_to_episode('SPY_20260118_100000', execution_id=123)

    # Log monitoring snapshot
    rl_logger.log_snapshot(
        timestamp=datetime.now(),
        episode_id='SPY_20260118_100000',
        position_id=123,
        state={'greeks': {...}, 'pnl': {...}, ...},
        decision={'action': 'HOLD', 'rule': 'none'},
        done=False
    )

    # Close episode when position exits
    rl_logger.close_episode('SPY_20260118_100000', final_pnl=150.0, outcome='success')
"""

import sqlite3
import json
import logging
import sys
from pathlib import Path as PathLib
from datetime import datetime
from typing import Dict, Any, Optional

from v4.utils.logging_setup import get_logger

# Import database utility for connection management
project_root = PathLib(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
from v4.utils.db import get_connection, commit_with_retry


class RLExperienceLogger:
    """
    Log all decisions for RL training.

    Creates and maintains three tables:
    1. rl_entry_decisions: Entry decisions with state and available actions
    2. rl_snapshots: Monitoring snapshots with state and decisions
    3. rl_episodes: Episode summaries with outcomes

    Attributes:
        db_path: Path to SQLite database
        logger: Logger instance
        last_episode_id: Most recent episode ID logged
    """

    def __init__(self, db_path: str = 'db/sentiment_data.db'):
        """
        Initialize RL experience logger.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = db_path
        self.logger = get_logger(__name__)
        self.last_episode_id: Optional[str] = None
        self._init_db()

    def _init_db(self) -> None:
        """Create RL tables if they don't exist."""
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        # Entry decisions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS rl_entry_decisions (
                decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME,
                symbol TEXT,
                episode_id TEXT UNIQUE,
                state_json TEXT,
                available_actions_json TEXT,
                action_taken_json TEXT,
                decision_reason TEXT,
                execution_id INTEGER,
                outcome_json TEXT,
                final_pnl REAL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create index on episode_id for faster lookups
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_rl_entry_decisions_episode_id
            ON rl_entry_decisions(episode_id)
        ''')

        # Create index on execution_id for linking to executions
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_rl_entry_decisions_execution_id
            ON rl_entry_decisions(execution_id)
        ''')

        # Monitoring snapshots table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS rl_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME,
                episode_id TEXT,
                position_id INTEGER,
                state_json TEXT,
                decision_json TEXT,
                reward REAL,
                done BOOLEAN,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create index on episode_id for faster lookups
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_rl_snapshots_episode_id
            ON rl_snapshots(episode_id)
        ''')

        # Create index on position_id for linking to positions
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_rl_snapshots_position_id
            ON rl_snapshots(position_id)
        ''')

        # Complete episodes table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS rl_episodes (
                episode_id TEXT PRIMARY KEY,
                environment TEXT,
                start_time DATETIME,
                end_time DATETIME,
                total_reward REAL,
                length INTEGER,
                outcome TEXT,
                entry_decision_id INTEGER,
                snapshots_count INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        conn.commit()
        conn.close()

        self.logger.debug("RL logger database tables initialized")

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

        Example:
            >>> rl_logger.log_entry_decision(
            ...     timestamp=datetime.now(),
            ...     symbol='SPY',
            ...     state={'price': 450.0, 'iv': 0.18, 'vix': 15.0},
            ...     available_actions={'IC': {'credit': 2.0}, 'CS': {'credit': 1.5}},
            ...     action_taken={'strategy': 'IC', 'credit': 2.0},
            ...     decision_reason='highest_net_credit',
            ...     episode_id='SPY_20260118_100000'
            ... )
            42
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO rl_entry_decisions
                (timestamp, symbol, episode_id, state_json, available_actions_json,
                 action_taken_json, decision_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                timestamp,
                symbol,
                episode_id,
                json.dumps(state, default=str),
                json.dumps(available_actions, default=str),
                json.dumps(action_taken, default=str),
                decision_reason
            ))

            decision_id = cursor.lastrowid
            self.last_episode_id = episode_id
            commit_with_retry(conn)

            self.logger.info(
                f"Logged entry decision: {episode_id} | "
                f"Symbol: {symbol} | Action: {action_taken.get('strategy', 'N/A')}"
            )
            return decision_id

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to log entry decision: {e}")
            raise
        finally:
            conn.close()

    def link_execution_to_episode(self, episode_id: str, execution_id: int) -> bool:
        """
        Link execution to episode after successful trade.

        Args:
            episode_id: Episode ID from entry decision
            execution_id: Strategy execution ID from database

        Returns:
            True if linked successfully

        Example:
            >>> rl_logger.link_execution_to_episode('SPY_20260118_100000', 123)
            True
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                UPDATE rl_entry_decisions
                SET execution_id = ?
                WHERE episode_id = ?
            ''', (execution_id, episode_id))

            commit_with_retry(conn)

            if cursor.rowcount > 0:
                self.logger.info(
                    f"Linked execution {execution_id} to episode {episode_id}"
                )
                return True
            else:
                self.logger.warning(
                    f"No entry decision found for episode {episode_id}"
                )
                return False

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to link execution to episode: {e}")
            return False
        finally:
            conn.close()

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

        Example:
            >>> rl_logger.log_snapshot(
            ...     timestamp=datetime.now(),
            ...     episode_id='SPY_20260118_100000',
            ...     position_id=123,
            ...     state={
            ...         'greeks': {'delta': 0.15, 'theta': 5.0},
            ...         'pnl': {'upl': 70.0, 'upl_pct': 28.0}
            ...     },
            ...     decision={'action': 'HOLD', 'rule': 'none'},
            ...     done=False
            ... )
            456
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                INSERT INTO rl_snapshots
                (timestamp, episode_id, position_id, state_json, decision_json, reward, done)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                timestamp,
                episode_id,
                position_id,
                json.dumps(state, default=str),
                json.dumps(decision, default=str),
                reward,
                done
            ))

            snapshot_id = cursor.lastrowid
            commit_with_retry(conn)

            self.logger.debug(
                f"Logged snapshot: {episode_id} | "
                f"Action: {decision.get('action', 'N/A')} | "
                f"Done: {done}"
            )
            return snapshot_id

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to log snapshot: {e}")
            raise
        finally:
            conn.close()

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

        Example:
            >>> rl_logger.close_episode('SPY_20260118_100000', 150.0, 'success')
            True
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            # Get episode length
            cursor.execute('''
                SELECT COUNT(*) as length
                FROM rl_snapshots
                WHERE episode_id = ?
            ''', (episode_id,))
            result = cursor.fetchone()
            length = result[0] if result else 0

            # Get entry decision ID
            cursor.execute('''
                SELECT decision_id FROM rl_entry_decisions
                WHERE episode_id = ?
            ''', (episode_id,))
            entry_result = cursor.fetchone()
            entry_decision_id = entry_result[0] if entry_result else None

            # Insert or replace episode summary
            cursor.execute('''
                INSERT OR REPLACE INTO rl_episodes
                (episode_id, environment, start_time, end_time, total_reward,
                 length, outcome, entry_decision_id, snapshots_count)
                VALUES (?, 'entry',
                    (SELECT timestamp FROM rl_entry_decisions WHERE episode_id = ?),
                    ?,
                    ?,
                    ?,
                    ?,
                    (SELECT COUNT(*) FROM rl_snapshots WHERE episode_id = ?)
                )
            ''', (
                episode_id,
                episode_id,
                datetime.now(),
                final_pnl,
                length,
                outcome,
                episode_id
            ))

            # Update entry decision with outcome
            cursor.execute('''
                UPDATE rl_entry_decisions
                SET final_pnl = ?,
                    outcome_json = ?
                WHERE episode_id = ?
            ''', (
                final_pnl,
                json.dumps({'outcome': outcome, 'total_snapshots': length}),
                episode_id
            ))

            commit_with_retry(conn)

            self.logger.info(
                f"Closed episode: {episode_id} | "
                f"P/L: ${final_pnl:.2f} | "
                f"Outcome: {outcome} | "
                f"Length: {length} snapshots"
            )
            return True

        except Exception as e:
            conn.rollback()
            self.logger.error(f"Failed to close episode: {e}")
            return False
        finally:
            conn.close()

    def get_episode_id_for_position(self, execution_id: int) -> Optional[str]:
        """
        Get episode_id from execution_id.

        Args:
            execution_id: Strategy execution ID

        Returns:
            Episode ID if found, None otherwise

        Example:
            >>> episode_id = rl_logger.get_episode_id_for_position(123)
            >>> print(episode_id)
            'SPY_20260118_100000'
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                SELECT episode_id FROM rl_entry_decisions
                WHERE execution_id = ?
            ''', (execution_id,))

            result = cursor.fetchone()
            return result[0] if result else None

        finally:
            conn.close()

    def get_episode_snapshots(self, episode_id: str) -> list:
        """
        Get all snapshots for an episode.

        Args:
            episode_id: Episode ID

        Returns:
            List of snapshot dictionaries

        Example:
            >>> snapshots = rl_logger.get_episode_snapshots('SPY_20260118_100000')
            >>> print(f"Episode has {len(snapshots)} snapshots")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                SELECT snapshot_id, timestamp, position_id, state_json,
                       decision_json, reward, done
                FROM rl_snapshots
                WHERE episode_id = ?
                ORDER BY timestamp
            ''', (episode_id,))

            rows = cursor.fetchall()
            columns = ['snapshot_id', 'timestamp', 'position_id', 'state_json',
                      'decision_json', 'reward', 'done']

            snapshots = []
            for row in rows:
                snapshot = dict(zip(columns, row))
                snapshot['state'] = json.loads(snapshot['state_json'])
                snapshot['decision'] = json.loads(snapshot['decision_json'])
                snapshots.append(snapshot)

            return snapshots

        finally:
            conn.close()

    def get_open_episodes(self) -> list:
        """
        Get all episodes that haven't been closed yet.

        Returns:
            List of episode dictionaries

        Example:
            >>> open_episodes = rl_logger.get_open_episodes()
            >>> for ep in open_episodes:
            ...     print(f"{ep['episode_id']}: {ep['symbol']}")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute('''
                SELECT ed.episode_id, ed.timestamp, ed.symbol, ed.execution_id,
                       ed.state_json, ed.available_actions_json, ed.action_taken_json
                FROM rl_entry_decisions ed
                LEFT JOIN rl_episodes ep ON ed.episode_id = ep.episode_id
                WHERE ep.episode_id IS NULL
                ORDER BY ed.timestamp DESC
            ''')

            rows = cursor.fetchall()
            columns = ['episode_id', 'timestamp', 'symbol', 'execution_id',
                      'state_json', 'available_actions_json', 'action_taken_json']

            episodes = []
            for row in rows:
                episode = dict(zip(columns, row))
                episode['state'] = json.loads(episode['state_json'])
                episode['available_actions'] = json.loads(episode['available_actions_json'])
                episode['action_taken'] = json.loads(episode['action_taken_json'])
                episodes.append(episode)

            return episodes

        finally:
            conn.close()

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get RL data collection statistics.

        Returns:
            Dictionary with statistics

        Example:
            >>> stats = rl_logger.get_statistics()
            >>> print(f"Total episodes: {stats['total_episodes']}")
        """
        conn = get_connection(self.db_path)
        cursor = conn.cursor()

        try:
            stats = {}

            # Count entry decisions
            cursor.execute('SELECT COUNT(*) FROM rl_entry_decisions')
            stats['total_entry_decisions'] = cursor.fetchone()[0]

            # Count snapshots
            cursor.execute('SELECT COUNT(*) FROM rl_snapshots')
            stats['total_snapshots'] = cursor.fetchone()[0]

            # Count completed episodes
            cursor.execute('SELECT COUNT(*) FROM rl_episodes')
            stats['total_episodes'] = cursor.fetchone()[0]

            # Count open episodes
            cursor.execute('''
                SELECT COUNT(*) FROM rl_entry_decisions ed
                LEFT JOIN rl_episodes ep ON ed.episode_id = ep.episode_id
                WHERE ep.episode_id IS NULL
            ''')
            stats['open_episodes'] = cursor.fetchone()[0]

            # Average episode length
            cursor.execute('SELECT AVG(length) FROM rl_episodes')
            avg_length = cursor.fetchone()[0]
            stats['avg_episode_length'] = round(avg_length, 1) if avg_length else 0

            # Average reward
            cursor.execute('SELECT AVG(total_reward) FROM rl_episodes')
            avg_reward = cursor.fetchone()[0]
            stats['avg_reward'] = round(avg_reward, 2) if avg_reward else 0

            # Outcome distribution
            cursor.execute('''
                SELECT outcome, COUNT(*) as count
                FROM rl_episodes
                GROUP BY outcome
            ''')
            stats['outcome_distribution'] = dict(cursor.fetchall())

            return stats

        finally:
            conn.close()
