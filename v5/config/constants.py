"""
V5 Configuration Constants

Project rules (fixed):
1. Python 3.11
2. Interactive Brokers (only data source)
3. ib_async (IB connection library)
4. Delta Lake (storage)
5. Fault Tolerance (error recovery)
6. Custom Collectors (functions define what to collect)
"""

import os
from pathlib import Path

# =============================================================================
# Project Paths
# =============================================================================

PROJECT_ROOT = Path(__file__).parent.parent.parent
V5_ROOT = PROJECT_ROOT / "v5"
V4_ROOT = PROJECT_ROOT / "v4"

# Data paths
V5_DATA_DIR = V5_ROOT / "data"
V5_LAKE_DIR = V5_DATA_DIR / "lake"
V5_LOGS_DIR = V5_ROOT / "logs"

# Create directories if they don't exist
V5_DATA_DIR.mkdir(parents=True, exist_ok=True)
V5_LAKE_DIR.mkdir(parents=True, exist_ok=True)
V5_LOGS_DIR.mkdir(parents=True, exist_ok=True)

# =============================================================================
# Database Paths
# =============================================================================

# V4 SQLite (for migration)
SQLITE_DB_PATH = PROJECT_ROOT / "db" / "sentiment_data.db"

# V5 Delta Lake tables
DELTA_TABLES = {
    "option_snapshots": V5_LAKE_DIR / "option_snapshots",
    "market_data_daily": V5_LAKE_DIR / "market_data_daily",
    "features_normalized": V5_LAKE_DIR / "features_normalized",
    "features_technical": V5_LAKE_DIR / "features_technical",
    "predictions": V5_LAKE_DIR / "predictions",
    "strategy_executions": V5_LAKE_DIR / "strategy_executions",
    "option_legs": V5_LAKE_DIR / "option_legs",
    # RL training tables
    "rl_entry_decisions": V5_LAKE_DIR / "rl_entry_decisions",
    "rl_snapshots": V5_LAKE_DIR / "rl_snapshots",
    "rl_episodes": V5_LAKE_DIR / "rl_episodes",
}

# =============================================================================
# Interactive Brokers Configuration
# =============================================================================

# Connection settings
IB_HOST = "127.0.0.1"
IB_PORT = 4002  # IB Gateway (use 7497 for TWS)
IB_CLIENT_ID_MIN = 4096
IB_CLIENT_ID_MAX = 8192

# Connection resilience
IB_MAX_RETRIES = 3
IB_RETRY_DELAY_INITIAL = 2.0  # Initial retry delay (seconds)
IB_HEARTBEAT_INTERVAL = 60  # Check connection health every 60 seconds
IB_CONNECTION_TIMEOUT = 30  # Connection timeout (seconds)

# Rate limiting
IB_RATE_LIMIT_REQUESTS = 60  # Max requests per time window
IB_RATE_LIMIT_WINDOW = 600  # Time window in seconds (10 minutes)
IB_PACING_VIOLATION_WAIT = 15  # Wait after error 162 (seconds)

# Parallel processing
IB_BATCH_SIZE = 10  # Concurrent requests per batch
IB_MAX_PARALLEL = 10  # Max parallel requests

# =============================================================================
# Data Collection Configuration
# =============================================================================

# Target symbols for options data
TARGET_SYMBOLS = ["SPY", "QQQ", "IWM"]

# Option chain settings
TARGET_DTE = 45  # Target days to expiration
STRIKE_RANGE_DOWN = 10  # Strikes below ATM
STRIKE_RANGE_UP = 30  # Strikes above ATM
MIN_DTE = 21  # Minimum DTE for monitoring
MAX_DTE = 45  # Maximum DTE for monitoring

# =============================================================================
# Delta Lake Configuration
# =============================================================================

# Delta Lake table properties
DELTA_CONFIG = {
    # Prevent data corruption
    "delta.schema.enforcement": "true",  # Reject bad data
    "delta.enableSchemaEvolution": "false",  # No auto-changes

    # Time travel settings
    "delta.logRetentionDuration": "interval 90 days",  # Keep 90 days of history
    "delta.deletedFileRetentionDuration": "interval 7 days",

    # Performance tuning
    "delta.autoOptimize.optimizeWrite": "true",  # Auto-optimize small files
    "delta.autoOptimize.autoCompact": "true",  # Auto-compaction
    "delta.targetFileSize": "1073741824",  # 1GB target file size

    # Concurrency
    "delta.enableChangeDataFeed": "false",  # Disable CDF (not needed)
    "delta.isolationLevel": "snapshotIsolation",  # MVCC for concurrent reads
}

# Write configuration
DELTA_WRITE_MODES = {
    "append": "append",  # Add new data
    "overwrite": "overwrite",  # Replace table
    "merge": "merge",  # Upsert (requires custom implementation)
}

# =============================================================================
# Feature Engineering Configuration
# =============================================================================

# Z-score normalization
Z_SCORE_WINDOW = 126  # Rolling window size (days)
Z_SCORE_MIN_PERIODS = 60  # Minimum periods for calculation
Z_SCORE_LAG = 1  # Shift by 1 day to prevent data leakage

# Technical indicators
MOMENTUM_DAYS = list(range(1, 11))  # 1-10 days
TREND_WINDOWS = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
ALPHA_DAYS = list(range(1, 11))  # 1-10 days
VOLUME_DAYS = list(range(1, 11))  # 1-10 days

# =============================================================================
# ML Model Configuration
# =============================================================================

# V4 model paths
V4_MODELS_DIR = V4_ROOT / "models"
V4_FEATURES_DIR = V4_ROOT / "data" / "approved_features"

# Model files
MODEL_FILES = {
    "SPY": V4_MODELS_DIR / "spy_binary_model.pkl",
    "QQQ": V4_MODELS_DIR / "qqq_binary_model.pkl",
    "IWM": V4_MODELS_DIR / "iwm_binary_model.pkl",
}

# Feature lists
FEATURE_FILES = {
    "SPY": V4_FEATURES_DIR / "SPY_feature_names.txt",
    "QQQ": V4_FEATURES_DIR / "QQQ_feature_names.txt",
    "IWM": V4_FEATURES_DIR / "IWM_feature_names.txt",
}

# Prediction threshold
PREDICTION_THRESHOLD = 0.5  # Binary classification threshold

# =============================================================================
# Pipeline Configuration
# =============================================================================

# Parallel processing
MAX_WORKERS = 8  # For feature engineering (SQLite WAL mode)

# Retry configuration
DB_MAX_RETRIES = 5
DB_RETRY_DELAY = 0.1  # Initial retry delay (seconds)

# =============================================================================
# Logging Configuration
# =============================================================================

# Log levels
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL

# Log formats
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# =============================================================================
# Environment Variables (optional overrides)
# =============================================================================

# Override IB Gateway configuration
IB_HOST = os.getenv("IB_HOST", IB_HOST)
IB_PORT = int(os.getenv("IB_PORT", IB_PORT))
IB_CLIENT_ID_MIN = int(os.getenv("IB_CLIENT_ID_MIN", IB_CLIENT_ID_MIN))
IB_CLIENT_ID_MAX = int(os.getenv("IB_CLIENT_ID_MAX", IB_CLIENT_ID_MAX))

# Override data directory
if os.getenv("V5_DATA_DIR"):
    V5_DATA_DIR = Path(os.getenv("V5_DATA_DIR"))
    V5_LAKE_DIR = V5_DATA_DIR / "lake"

# Override log level
LOG_LEVEL = os.getenv("LOG_LEVEL", LOG_LEVEL)
