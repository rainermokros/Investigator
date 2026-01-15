# Market Data Table Structure - CORRECTED

## Single Source of Truth

The `market_data` table uses a `what_to_show` column to differentiate data types:

## Query Patterns

### 1. Trade Prices (for momentum, trend, volume features)
```sql
SELECT date, close
FROM market_data
WHERE symbol = ? AND what_to_show = 'TRADES'
ORDER BY date DESC
```

### 2. Option Implied Volatility (for alpha calculation)
```sql
SELECT date, close as implied_volatility
FROM market_data
WHERE symbol = ? AND what_to_show = 'OPTION_IMPLIED_VOLATILITY'
ORDER BY date DESC
```

### 3. Historical Volatility (pre-calculated in database)
```sql
SELECT date, close as historical_volatility
FROM market_data
WHERE symbol = ? AND what_to_show = 'HISTORICAL_VOLATILITY'
ORDER BY date DESC
```

### 4. Bid Prices
```sql
SELECT date, close as bid
FROM market_data
WHERE symbol = ? AND what_to_show = 'BID'
ORDER BY date DESC
```

### 5. Ask Prices
```sql
SELECT date, close as ask
FROM market_data
WHERE symbol = ? AND what_to_show = 'ASK'
ORDER BY date DESC
```

## Implementation for 40 New Features

### load_market_data() Method
```python
def load_market_data(self, symbol: str, days_back: int = 120) -> dict:
    """Load all required data from market_data table."""

    # 1. Load trade prices (TRADES)
    query_trades = f"""
        SELECT date, close
        FROM market_data
        WHERE symbol = ? AND what_to_show = 'TRADES'
        ORDER BY date DESC
        LIMIT {days_back}
    """
    df_trades = pd.read_sql_query(query_trades, self.conn, params=(symbol,))
    df_trades['date'] = pd.to_datetime(df_trades['date'])
    df_trades = df_trades.sort_values('date').reset_index(drop=True)

    # 2. Load IV (OPTION_IMPLIED_VOLATILITY)
    query_iv = f"""
        SELECT date, close as implied_volatility
        FROM market_data
        WHERE symbol = ? AND what_to_show = 'OPTION_IMPLIED_VOLATILITY'
        ORDER BY date DESC
        LIMIT {days_back}
    """
    df_iv = pd.read_sql_query(query_iv, self.conn, params=(symbol,))
    df_iv['date'] = pd.to_datetime(df_iv['date'])
    df_iv = df_iv.sort_values('date').reset_index(drop=True)

    # 3. Load historical vol (HISTORICAL_VOLATILITY) - if available
    query_hv = f"""
        SELECT date, close as historical_volatility
        FROM market_data
        WHERE symbol = ? AND what_to_show = 'HISTORICAL_VOLATILITY'
        ORDER BY date DESC
        LIMIT {days_back}
    """
    df_hv = pd.read_sql_query(query_hv, self.conn, params=(symbol,))
    df_hv['date'] = pd.to_datetime(df_hv['date'])
    df_hv = df_hv.sort_values('date').reset_index(drop=True)

    # Merge all dataframes on date
    df = pd.merge(df_trades, df_iv, on='date', how='inner')
    df = pd.merge(df, df_hv, on='date', how='inner')

    return df
```

### calculate_alpha() Method - TWO OPTIONS

#### Option A: Use Pre-Calculated Historical Vol from Database
```python
def calculate_alpha(self, df: pd.DataFrame) -> dict:
    """Calculate alpha using pre-calculated historical vol."""
    features = {}

    # Get today's values
    iv_today = df['implied_volatility'].iloc[-1]
    hv_today = df['historical_volatility'].iloc[-1]

    for days in range(1, 11):
        if len(df) > days:
            # Use historical vol from n days ago
            hv_n_days_ago = df['historical_volatility'].iloc[-(days+1)]

            # Alpha = IV - Historical Vol
            alpha = iv_today - hv_n_days_ago
            features[f'alpha_{days}d'] = alpha
        else:
            features[f'alpha_{days}d'] = None

    return features
```

#### Option B: Calculate Historical Vol from Trade Prices
```python
def calculate_alpha(self, df: pd.DataFrame) -> dict:
    """Calculate alpha by computing historical vol from trade prices."""
    features = {}

    # Get today's IV
    iv_today = df['implied_volatility'].iloc[-1]

    for days in range(1, 11):
        if len(df) > days:
            # Calculate historical vol from trade prices for n-day window
            window_prices = df['close'].iloc[-(days+1):]

            # Historical vol = std of log returns
            log_returns = np.log(window_prices / window_prices.shift(1))
            hist_vol = log_returns.std() * np.sqrt(252)  # Annualized

            # Alpha = IV - Historical Vol
            alpha = iv_today - hist_vol
            features[f'alpha_{days}d'] = alpha
        else:
            features[f'alpha_{days}d'] = None

    return features
```

## Which Option to Use?

**Option A** (use pre-calculated hist vol from database):
- Faster (no calculation needed)
- Uses historical vol as stored in market_data
- Alpha = IV_today - HV_n_days_ago

**Option B** (calculate hist vol from trades):
- More consistent (same calculation method)
- Alpha = IV_today - calculated_HV_for_window

**Recommendation**: Use Option A if HISTORICAL_VOLATILITY data is reliable and available.
Otherwise use Option B to calculate it yourself.

## Volume Features

Note: Volume data might also be in the market_data table:
```sql
SELECT date, close as volume
FROM market_data
WHERE symbol = ? AND what_to_show = 'VOLUME'
ORDER BY date DESC
```

Or volume might be a separate column in TRADES rows. Need to verify actual schema.
