# Sentiment Analysis Trading Bot

A machine learning pipeline for analyzing market sentiment and generating trading features using options data, volatility indicators, and PCA-based feature reduction.

## Overview

This project fetches market data from Interactive Brokers TWS API, calculates technical indicators, and generates PCA-reduced features for machine learning models. The pipeline processes data from multiple symbols (SPY, VIX, GLD, TLT, GC, BTC) to predict market movements.

## Key Features

- **Data Fetching**: Automated historical data fetching via Interactive Brokers API
- **Feature Engineering**: 100+ technical indicators including:
  - Implied Volatility (IV) indicators
  - Volume and price indicators
  - Spread calculations between symbols
  - Historical volatility metrics
- **PCA Dimensionality Reduction**: Reduces feature space to 50 principal components
- **Database Storage**: SQLite database for efficient data management
- **ML Pipeline**: Ready for classification and regression tasks

## Project Structure

```
.
├── pipeline.py                              # Main pipeline script
├── fgh.py                                   # Feature generation from database
├── create_pca_features_all_targets.py      # PCA transformation
├── tws_data_fetcher.py                     # IB TWS data fetching
├── database-checkpoint.py                  # Database management
├── requirements.txt                         # Python dependencies
├── .gitignore                              # Git ignore rules
└── db/
    └── sentiment_data.db                   # SQLite database (local only)
```

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set up Interactive Brokers TWS

1. Install Interactive Brokers TWS or IB Gateway
2. Enable API connections in TWS settings
3. Configure port 7496 (paper trading) or 7497 (live trading)

### 3. Run the Pipeline

**Option A: Full pipeline with data update**
```bash
python pipeline.py --update-db
```

**Option B: Regenerate features from existing data**
```bash
python pipeline.py --skip-fetch
```

**Option C: Default (update database if needed)**
```bash
python pipeline.py
```

## Pipeline Steps

The pipeline executes three main steps:

### Step 1: Update Database (Optional)
- Fetches new market data from Interactive Brokers
- Updates `db/sentiment_data.db` with latest OHLCV data
- Runs IV indicator calculations

### Step 2: Generate Features
- Reads data from database views and tables
- Creates `final_features_all_targets.parquet` with:
  - 72 symbols × multiple features per symbol
  - Target columns: `target_high`, `target_low`, `target_event`
  - Spread features between symbols

### Step 3: PCA Transformation
- Applies StandardScaler to normalize features
- Reduces dimensionality to 50 principal components
- Outputs `pca_features_all_targets.parquet`

## Database Schema

The SQLite database contains:

### Tables
- `market_data`: Raw OHLCV data
- `targets`: Target values for ML training
- `last_updates`: Tracking of data updates

### Views
- `ask_indicators`: Technical indicators from ASK data
- `bid_indicators`: Technical indicators from BID data
- `iv_indicators`: Implied volatility indicators
- `trades_indicators`: Volume and price indicators
- Various spread views (iv_spy_tlt_*, v_spy_vix_*, etc.)

## Output Files

| File | Description | Size |
|------|-------------|------|
| `final_features_all_targets.parquet` | Full feature set | ~160 MB |
| `pca_features_all_targets.parquet` | PCA-reduced features | ~40 MB |

**Note**: These files are NOT committed to Git (see `.gitignore`)

## Configuration

### Database Path
Default: `db/sentiment_data.db`

Modify in scripts:
```python
db_path = "db/sentiment_data.db"
```

### TWS Connection
Default: `127.0.0.1:7496`

Modify in `tws_data_fetcher.py`:
```python
fetcher = TWSDataFetcher(db_path, tws_port=7496)
```

## Development

### Running Individual Scripts

```bash
# Update database only
python tws_data_fetcher.py

# Generate features only
python fgh.py

# Apply PCA only
python create_pca_features_all_targets.py
```

### Adding New Features

1. Create new view in database
2. Add view name to `fgh.py` in `feature_table_queries`
3. Re-run pipeline

## Data Privacy

This project is designed to keep sensitive data local:
- Database files are gitignored
- Parquet files are gitignored
- Model files are gitignored
- Only code is committed to GitHub

## Requirements

- Python 3.9+
- Interactive Brokers account (for data fetching)
- 4GB+ RAM recommended
- 500MB+ disk space for database

## License

This project is provided as-is for educational and research purposes.

## Troubleshooting

### TWS Connection Issues
- Verify TWS is running
- Check API is enabled in TWS configuration
- Confirm port number (7496 for paper, 7497 for live)

### Database Errors
- Ensure `db/` directory exists
- Check file permissions
- Verify database is not locked by another process

### Memory Issues
- Reduce `DATE_CHUNK_SIZE` in `fgh.py`
- Close other applications
- Use machine with more RAM

## Next Steps

After running the pipeline:
1. Use `pca_features_all_targets.parquet` for ML model training
2. See `train_*.py` scripts for model training examples
3. Backtest strategies using generated features
