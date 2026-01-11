#!/usr/bin/env python3
"""
V3 Feature Versioning System

Tracks version history for models, features, and configurations.
Enables rollback and comparison across different versions.

Features:
- Model version tracking with metadata
- Feature set versioning
- Configuration version control
- Performance comparison across versions
- Rollback capability

Usage:
    from v3.feature_versioning import FeatureVersionManager

    manager = FeatureVersionManager()
    manager.register_model_version('SPY', 'v3.1', features, metadata)
    versions = manager.get_version_history('SPY')
"""

import sqlite3
import logging
import pickle
import json
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)


class FeatureVersionManager:
    """
    Manages versioning for models, features, and configurations.
    """

    def __init__(self, db_path: str = 'v3/database/trading.db', models_dir: str = 'v3/models'):
        """
        Initialize feature version manager.

        Args:
            db_path: Path to trading database
            models_dir: Directory containing model files
        """
        self.db_path = db_path
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)

        # Initialize database schema
        self._init_schema()

    def _init_schema(self):
        """Create versioning tables if they don't exist."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Model versions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS model_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT NOT NULL UNIQUE,
                    symbol TEXT NOT NULL,
                    version TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    model_file_path TEXT,
                    feature_count INTEGER,
                    feature_names TEXT,
                    hyperparameters TEXT,
                    training_data_start TEXT,
                    training_data_end TEXT,
                    training_samples INTEGER,
                    validation_accuracy REAL,
                    test_accuracy REAL,
                    is_active BOOLEAN DEFAULT 0,
                    notes TEXT,
                    metadata TEXT
                )
            """)

            # Feature set versions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS feature_set_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT NOT NULL UNIQUE,
                    version_name TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    feature_file_path TEXT,
                    feature_count INTEGER,
                    feature_names TEXT,
                    source_files TEXT,
                    generation_parameters TEXT,
                    checksum TEXT,
                    metadata TEXT
                )
            """)

            # Configuration versions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS config_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version_id TEXT NOT NULL UNIQUE,
                    version TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL,
                    config_file_path TEXT,
                    config_content TEXT,
                    changes TEXT,
                    is_active BOOLEAN DEFAULT 0,
                    notes TEXT
                )
            """)

            # Model performance history table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS model_performance_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TIMESTAMP NOT NULL,
                    model_version_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    date_range_start TEXT,
                    date_range_end TEXT,
                    total_trades INTEGER,
                    win_rate REAL,
                    total_pnl REAL,
                    sharpe_ratio REAL,
                    max_drawdown REAL,
                    notes TEXT,
                    FOREIGN KEY (model_version_id) REFERENCES model_versions(version_id)
                )
            """)

            conn.commit()
            logger.debug("Versioning schema initialized")

        except Exception as e:
            logger.error(f"Error initializing schema: {e}")
        finally:
            conn.close()

    def generate_version_id(self, symbol: str, version: str) -> str:
        """
        Generate unique version ID.

        Args:
            symbol: Asset symbol
            version: Version string

        Returns:
            Unique version ID
        """
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        return f"{symbol}_{version}_{timestamp}"

    def register_model_version(
        self,
        symbol: str,
        version: str,
        model_file_path: str,
        feature_names: List[str],
        hyperparameters: Dict,
        training_data_range: tuple,
        training_samples: int,
        validation_accuracy: float,
        test_accuracy: float = None,
        notes: str = None,
        metadata: Dict = None
    ) -> str:
        """
        Register a new model version.

        Args:
            symbol: Asset symbol
            version: Version string (e.g., 'v3.1')
            model_file_path: Path to model file
            feature_names: List of feature names
            hyperparameters: Model hyperparameters dict
            training_data_range: (start_date, end_date) tuple
            training_samples: Number of training samples
            validation_accuracy: Validation accuracy
            test_accuracy: Test accuracy (optional)
            notes: Optional notes
            metadata: Additional metadata dict

        Returns:
            Version ID
        """
        version_id = self.generate_version_id(symbol, version)

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Deactivate previous active versions for this symbol
            cursor.execute("""
                UPDATE model_versions
                SET is_active = 0
                WHERE symbol = ? AND is_active = 1
            """, (symbol,))

            # Insert new version
            cursor.execute("""
                INSERT INTO model_versions (
                    version_id, symbol, version, created_at, model_file_path,
                    feature_count, feature_names, hyperparameters,
                    training_data_start, training_data_end, training_samples,
                    validation_accuracy, test_accuracy, is_active, notes, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """, (
                version_id,
                symbol,
                version,
                datetime.now().isoformat(),
                model_file_path,
                len(feature_names),
                json.dumps(feature_names),
                json.dumps(hyperparameters),
                training_data_range[0],
                training_data_range[1],
                training_samples,
                validation_accuracy,
                test_accuracy,
                notes,
                json.dumps(metadata or {})
            ))

            conn.commit()
            logger.info(f"Registered model version: {version_id}")

            return version_id

        except Exception as e:
            logger.error(f"Error registering model version: {e}")
            conn.rollback()
            return None
        finally:
            conn.close()

    def register_feature_set(
        self,
        version_name: str,
        feature_file_path: str,
        feature_names: List[str],
        source_files: List[str] = None,
        generation_parameters: Dict = None,
        metadata: Dict = None
    ) -> str:
        """
        Register a new feature set version.

        Args:
            version_name: Version name (e.g., 'features_v3.1')
            feature_file_path: Path to features file
            feature_names: List of feature names
            source_files: List of source files used
            generation_parameters: Generation parameters dict
            metadata: Additional metadata dict

        Returns:
            Version ID
        """
        version_id = f"features_{version_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Calculate checksum
        try:
            df = pd.read_parquet(feature_file_path)
            checksum = hashlib.md5(pd.util.hash_pandas_object(df).values).hexdigest()
        except:
            checksum = None

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO feature_set_versions (
                    version_id, version_name, created_at, feature_file_path,
                    feature_count, feature_names, source_files,
                    generation_parameters, checksum, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                version_id,
                version_name,
                datetime.now().isoformat(),
                feature_file_path,
                len(feature_names),
                json.dumps(feature_names),
                json.dumps(source_files or []),
                json.dumps(generation_parameters or {}),
                checksum,
                json.dumps(metadata or {})
            ))

            conn.commit()
            logger.info(f"Registered feature set version: {version_id}")

            return version_id

        except Exception as e:
            logger.error(f"Error registering feature set: {e}")
            conn.rollback()
            return None
        finally:
            conn.close()

    def register_config_version(
        self,
        version: str,
        config_file_path: str,
        changes: List[str] = None,
        notes: str = None
    ) -> str:
        """
        Register a new configuration version.

        Args:
            version: Version string (e.g., 'v3.1')
            config_file_path: Path to config file
            changes: List of changes made
            notes: Optional notes

        Returns:
            Version ID
        """
        version_id = f"config_{version}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Read config file
        try:
            with open(config_file_path, 'r') as f:
                config_content = f.read()
        except Exception as e:
            logger.error(f"Error reading config file: {e}")
            config_content = None

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Deactivate previous active config
            cursor.execute("""
                UPDATE config_versions
                SET is_active = 0
                WHERE is_active = 1
            """)

            cursor.execute("""
                INSERT INTO config_versions (
                    version_id, version, created_at, config_file_path,
                    config_content, changes, is_active, notes
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """, (
                version_id,
                version,
                datetime.now().isoformat(),
                config_file_path,
                config_content,
                json.dumps(changes or []),
                notes
            ))

            conn.commit()
            logger.info(f"Registered config version: {version_id}")

            return version_id

        except Exception as e:
            logger.error(f"Error registering config version: {e}")
            conn.rollback()
            return None
        finally:
            conn.close()

    def log_model_performance(
        self,
        model_version_id: str,
        symbol: str,
        date_range: tuple,
        metrics: Dict
    ):
        """
        Log performance metrics for a model version.

        Args:
            model_version_id: Model version ID
            symbol: Asset symbol
            date_range: (start_date, end_date) tuple
            metrics: Performance metrics dict
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO model_performance_history (
                    timestamp, model_version_id, symbol, date_range_start,
                    date_range_end, total_trades, win_rate, total_pnl,
                    sharpe_ratio, max_drawdown, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(),
                model_version_id,
                symbol,
                date_range[0],
                date_range[1],
                metrics.get('total_trades'),
                metrics.get('win_rate'),
                metrics.get('total_pnl'),
                metrics.get('sharpe_ratio'),
                metrics.get('max_drawdown'),
                metrics.get('notes')
            ))

            conn.commit()
            logger.debug(f"Logged performance for {model_version_id}")

        except Exception as e:
            logger.error(f"Error logging performance: {e}")
        finally:
            conn.close()

    def get_version_history(self, symbol: str, limit: int = 10) -> List[Dict]:
        """
        Get version history for a symbol.

        Args:
            symbol: Asset symbol
            limit: Maximum number of versions to return

        Returns:
            List of version dicts
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT *
                FROM model_versions
                WHERE symbol = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (symbol, limit))

            versions = []
            for row in cursor.fetchall():
                versions.append({
                    'version_id': row['version_id'],
                    'version': row['version'],
                    'created_at': row['created_at'],
                    'feature_count': row['feature_count'],
                    'validation_accuracy': row['validation_accuracy'],
                    'test_accuracy': row['test_accuracy'],
                    'is_active': row['is_active'],
                    'notes': row['notes']
                })

            return versions

        except Exception as e:
            logger.error(f"Error getting version history: {e}")
            return []
        finally:
            conn.close()

    def get_active_version(self, symbol: str) -> Optional[Dict]:
        """
        Get active model version for a symbol.

        Args:
            symbol: Asset symbol

        Returns:
            Version dict or None
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT *
                FROM model_versions
                WHERE symbol = ? AND is_active = 1
                ORDER BY created_at DESC
                LIMIT 1
            """, (symbol,))

            row = cursor.fetchone()

            if not row:
                return None

            return {
                'version_id': row['version_id'],
                'version': row['version'],
                'created_at': row['created_at'],
                'model_file_path': row['model_file_path'],
                'feature_count': row['feature_count'],
                'validation_accuracy': row['validation_accuracy'],
                'test_accuracy': row['test_accuracy'],
                'hyperparameters': json.loads(row['hyperparameters']) if row['hyperparameters'] else {},
                'notes': row['notes']
            }

        except Exception as e:
            logger.error(f"Error getting active version: {e}")
            return None
        finally:
            conn.close()

    def compare_versions(self, version_id_1: str, version_id_2: str) -> Dict:
        """
        Compare two model versions.

        Args:
            version_id_1: First version ID
            version_id_2: Second version ID

        Returns:
            Comparison dict
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT * FROM model_versions WHERE version_id = ?
            """, (version_id_1,))
            v1 = cursor.fetchone()

            cursor.execute("""
                SELECT * FROM model_versions WHERE version_id = ?
            """, (version_id_2,))
            v2 = cursor.fetchone()

            if not v1 or not v2:
                return {'error': 'One or both versions not found'}

            # Compare
            comparison = {
                'version_1': {
                    'version_id': v1['version_id'],
                    'version': v1['version'],
                    'validation_accuracy': v1['validation_accuracy'],
                    'test_accuracy': v1['test_accuracy'],
                    'feature_count': v1['feature_count']
                },
                'version_2': {
                    'version_id': v2['version_id'],
                    'version': v2['version'],
                    'validation_accuracy': v2['validation_accuracy'],
                    'test_accuracy': v2['test_accuracy'],
                    'feature_count': v2['feature_count']
                },
                'differences': {}
            }

            # Calculate differences
            if v1['validation_accuracy'] and v2['validation_accuracy']:
                comparison['differences']['val_accuracy_diff'] = \
                    v2['validation_accuracy'] - v1['validation_accuracy']

            if v1['test_accuracy'] and v2['test_accuracy']:
                comparison['differences']['test_accuracy_diff'] = \
                    v2['test_accuracy'] - v1['test_accuracy']

            comparison['differences']['feature_count_diff'] = \
                v2['feature_count'] - v1['feature_count']

            return comparison

        except Exception as e:
            logger.error(f"Error comparing versions: {e}")
            return {'error': str(e)}
        finally:
            conn.close()

    def rollback_to_version(self, symbol: str, version_id: str) -> bool:
        """
        Rollback to a previous model version.

        Args:
            symbol: Asset symbol
            version_id: Version ID to rollback to

        Returns:
            True if successful
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Deactivate current version
            cursor.execute("""
                UPDATE model_versions
                SET is_active = 0
                WHERE symbol = ? AND is_active = 1
            """, (symbol,))

            # Activate target version
            cursor.execute("""
                UPDATE model_versions
                SET is_active = 1
                WHERE version_id = ?
            """, (version_id,))

            conn.commit()
            logger.info(f"Rolled back {symbol} to version {version_id}")

            return True

        except Exception as e:
            logger.error(f"Error rolling back: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()

    def print_version_summary(self, symbol: str = None):
        """Print formatted version summary."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        try:
            if symbol:
                cursor.execute("""
                    SELECT * FROM model_versions
                    WHERE symbol = ?
                    ORDER BY created_at DESC
                """, (symbol,))
            else:
                cursor.execute("""
                    SELECT * FROM model_versions
                    ORDER BY symbol, created_at DESC
                """)

            versions = cursor.fetchall()

            if not versions:
                print("\nNo versions found")
                return

            print("\n" + "=" * 70)
            print("MODEL VERSION SUMMARY".center(70))
            print("=" * 70)

            current_symbol = None
            for v in versions:
                if v['symbol'] != current_symbol:
                    current_symbol = v['symbol']
                    print(f"\n{current_symbol}:")
                    print("-" * 70)

                active = " ★ ACTIVE" if v['is_active'] else ""
                print(f"  {v['version']}{active}")
                print(f"    Created: {v['created_at']}")
                print(f"    Features: {v['feature_count']}")
                print(f"    Val Acc: {v['validation_accuracy']:.3f}" if v['validation_accuracy'] else "    Val Acc: N/A")
                if v['test_accuracy']:
                    print(f"    Test Acc: {v['test_accuracy']:.3f}")
                if v['notes']:
                    print(f"    Notes: {v['notes']}")
                print()

            print("=" * 70)

        except Exception as e:
            logger.error(f"Error printing summary: {e}")
        finally:
            conn.close()


# Convenience functions

def register_current_model(
    symbol: str,
    version: str,
    model_path: str,
    metadata: Dict = None
) -> str:
    """
    Register the current model for a symbol.

    Args:
        symbol: Asset symbol
        version: Version string
        model_path: Path to model file
        metadata: Additional metadata

    Returns:
        Version ID
    """
    manager = FeatureVersionManager()
    return manager.register_model_version(
        symbol=symbol,
        version=version,
        model_file_path=model_path,
        feature_names=metadata.get('feature_names', []) if metadata else [],
        hyperparameters=metadata.get('hyperparameters', {}) if metadata else {},
        training_data_range=metadata.get('training_data_range', ('', '')) if metadata else ('', ''),
        training_samples=metadata.get('training_samples', 0) if metadata else 0,
        validation_accuracy=metadata.get('validation_accuracy', 0.0) if metadata else 0.0,
        test_accuracy=metadata.get('test_accuracy', 0.0) if metadata else None,
        notes=metadata.get('notes', '') if metadata else None,
        metadata=metadata
    )


if __name__ == '__main__':
    import sys

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    manager = FeatureVersionManager()

    # Show version history
    if len(sys.argv) > 1 and sys.argv[1] == '--history':
        symbol = sys.argv[2] if len(sys.argv) > 2 else None
        manager.print_version_summary(symbol)

    # Compare versions
    elif len(sys.argv) > 1 and sys.argv[1] == '--compare':
        if len(sys.argv) < 4:
            print("Usage: python3 feature_versioning.py --compare <version_id_1> <version_id_2>")
            sys.exit(1)

        comparison = manager.compare_versions(sys.argv[2], sys.argv[3])
        print(json.dumps(comparison, indent=2))

    else:
        print("Usage:")
        print("  python3 feature_versioning.py --history [symbol]    # Show version history")
        print("  python3 feature_versioning.py --compare <v1> <v2>    # Compare versions")
