#!/usr/bin/env python3
"""
V3-V2 Pipeline Integration

V3 uses V2's data pipeline for:
1. Market data updates (via TWS)
2. Feature generation
3. Model predictions

This module provides a clean interface for V3 to interact with V2's pipeline.

V2 Database (db/sentiment_data.db):
  - market_data: Historical market data from IB/TWS
  - targets: Target labels
  - trading: Trading configurations

V2 Pipeline (pipeline.py):
  1. tws_data_fetcher.py - Fetches data from IB/TWS
  2. fgh.py - Generates features from database
  3. create_pca_features_all_targets.py - Creates PCA features

V2 Output Files:
  - features_with_wheel_targets.parquet - Main feature file
  - final_features_all_targets.parquet - Final features
  - pca_features_all_targets.parquet - PCA features

V3 Database (v3/database/trading.db):
  - trades: Paper trade records
  - positions: Open positions
  - daily_summaries: Daily summaries
  - model_predictions: Model predictions
  - system_health: Health checks

CRITICAL: V3 and V2 share the SAME market data and features,
but have SEPARATE databases for trades/positions!
"""

import subprocess
import logging
from datetime import datetime, timedelta
import sqlite3
import os
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class V2PipelineIntegration:
    """
    Interface for V3 to interact with V2's data pipeline.
    """

    def __init__(self):
        """Initialize V2 pipeline integration."""
        # V2 Database (shared)
        self.db_v2_path = "db/sentiment_data.db"

        # V2 Pipeline scripts
        self.pipeline_script = "pipeline.py"
        self.data_fetcher = "tws_data_fetcher.py"

        # V2 Feature files (shared)
        self.features_file = "features_with_wheel_targets.parquet"
        self.final_features_file = "final_features_all_targets.parquet"
        self.pca_features_file = "pca_features_all_targets.parquet"

        # V2 Model (shared)
        self.model_path = "v2/wheel_binary_classifier_v2.pkl"

        logger.info("✓ V2 Pipeline Integration initialized")

    def check_v2_database(self) -> bool:
        """
        Check if V2 database exists and is accessible.

        Returns:
            True if database is accessible
        """
        if not os.path.exists(self.db_v2_path):
            logger.error(f"✗ V2 database not found: {self.db_v2_path}")
            return False

        try:
            conn = sqlite3.connect(self.db_v2_path)
            cursor = conn.cursor()

            # Check for required tables
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]

            required_tables = ['market_data', 'targets', 'trading']
            missing_tables = [t for t in required_tables if t not in tables]

            if missing_tables:
                logger.error(f"✗ Missing tables in V2 database: {missing_tables}")
                return False

            conn.close()

            logger.info(f"✓ V2 database accessible: {self.db_v2_path}")
            logger.info(f"  Tables: {', '.join(tables)}")
            return True

        except Exception as e:
            logger.error(f"✗ Error accessing V2 database: {e}")
            return False

    def check_data_freshness(self, max_age_hours: int = 24) -> bool:
        """
        Check if V2 market data is fresh enough.

        Args:
            max_age_hours: Maximum acceptable data age in hours

        Returns:
            True if data is fresh enough
        """
        try:
            conn = sqlite3.connect(self.db_v2_path)
            cursor = conn.cursor()

            # Check latest market_data timestamp
            cursor.execute("""
                SELECT MAX(date) FROM market_data
            """)
            result = cursor.fetchone()

            if not result or not result[0]:
                logger.warning("⚠ No market data found in V2 database")
                return False

            latest_date = result[0]
            conn.close()

            # Calculate age
            if isinstance(latest_date, str):
                latest_date = datetime.fromisoformat(latest_date)

            now = datetime.now()
            data_age = (now - latest_date).total_seconds() / 3600  # Convert to hours

            is_fresh = data_age <= max_age_hours

            if is_fresh:
                logger.info(f"✓ Market data is fresh: {data_age:.1f} hours old (max {max_age_hours}h)")
            else:
                logger.warning(f"⚠ Market data is stale: {data_age:.1f} hours old (max {max_age_hours}h)")

            return is_fresh

        except Exception as e:
            logger.error(f"✗ Error checking data freshness: {e}")
            return False

    def run_v2_pipeline(
        self,
        update_db: bool = False,
        skip_fetch: bool = True,
        full_mode: bool = False
    ) -> bool:
        """
        Run V2 data pipeline to update features.

        Args:
            update_db: Fetch new data from TWS before generating features
            skip_fetch: Skip TWS fetching, regenerate from existing data
            full_mode: Generate full dataset (default: quick mode with 100 rows)

        Returns:
            True if pipeline succeeded
        """
        logger.info("="*70)
        logger.info("Running V2 Data Pipeline")
        logger.info("="*70)

        # Build command
        cmd = ["python3", self.pipeline_script]

        if update_db and not skip_fetch:
            cmd.append("--update-db")
        elif skip_fetch:
            cmd.append("--skip-fetch")

        if full_mode:
            cmd.append("--full")

        logger.info(f"Command: {' '.join(cmd)}")
        logger.info(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        try:
            result = subprocess.run(
                cmd,
                timeout=600,  # 10 minutes
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                logger.info("✓ V2 pipeline completed successfully")
                return True
            else:
                logger.error(f"✗ V2 pipeline failed with code {result.returncode}")
                logger.error(f"stdout: {result.stdout}")
                logger.error(f"stderr: {result.stderr}")
                return False

        except subprocess.TimeoutExpired:
            logger.error("✗ V2 pipeline timeout (> 10 minutes)")
            return False
        except Exception as e:
            logger.error(f"✗ Error running V2 pipeline: {e}")
            return False

    def get_latest_features(self):
        """
        Get latest feature row from V2 feature file.

        Returns:
            DataFrame with latest features or None
        """
        try:
            import pandas as pd

            if not os.path.exists(self.features_file):
                logger.error(f"✗ Feature file not found: {self.features_file}")
                logger.info("Run: python3 pipeline.py --skip-fetch")
                return None

            df = pd.read_parquet(self.features_file)
            latest_row = df.iloc[[-1]]

            logger.info(f"✓ Loaded features from {latest_row.index[0]}")
            return latest_row

        except Exception as e:
            logger.error(f"✗ Error loading features: {e}")
            return None

    def check_v2_model(self) -> bool:
        """
        Check if V2 model exists.

        Returns:
            True if model exists
        """
        if os.path.exists(self.model_path):
            logger.info(f"✓ V2 model found: {self.model_path}")
            return True
        else:
            logger.error(f"✗ V2 model not found: {self.model_path}")
            logger.info("Train model first: python3 v2/train_xgboost_binary.py")
            return False


def test_v2_integration():
    """Test V2 pipeline integration."""
    logger.info("Testing V2 pipeline integration...")

    integration = V2PipelineIntegration()

    # Test 1: Check V2 database
    logger.info("\n1. Checking V2 database...")
    if not integration.check_v2_database():
        logger.error("✗ V2 database check failed")
        return False

    # Test 2: Check data freshness
    logger.info("\n2. Checking data freshness...")
    integration.check_data_freshness()

    # Test 3: Check V2 model
    logger.info("\n3. Checking V2 model...")
    if not integration.check_v2_model():
        logger.error("✗ V2 model check failed")
        return False

    # Test 4: Get latest features
    logger.info("\n4. Getting latest features...")
    features = integration.get_latest_features()
    if features is not None:
        logger.info(f"✓ Features loaded: {features.shape}")
    else:
        logger.error("✗ Failed to load features")
        return False

    logger.info("\n✓ All tests passed!")
    return True


if __name__ == '__main__':
    test_v2_integration()
