# Market Data Table Structure

## Single Source of Truth

The `market_data` table uses a `what_to_show` column to differentiate data types:
There are several registers for the same `symbol` and `what_to_show` for the same `date` you need to use the last one and ignore the others 

## Column description

symbol: ticker symbol base on NYSE standards
data: Data of the register format yyyy-mm-dd hh:mm:00.00  no timezone but time local time NYSE

| sec_type  | Description                        |
|---------|--------------------------------------|
| `STK`   | Stock                                |
| `OPT`   | Option                               |
| `FUT`   | Future                               |
| `IND`   | Index                                |
| `BOND`  | Bond                                 |

| what_to_show (column)    | open (column)                | high  (column)              | low  (column)               | close  (column)             | volume  (column)      |
|--------------------------|------------------------------|-----------------------------|-----------------------------|-----------------------------|-----------------------|
| TRADES                   | First traded price           | Highest traded price        | Lowest traded price         | Last traded price           | Total traded volume   |
| BID                      | Starting bid price           | Highest bid price           | Lowest bid price            | Last bid price              | N/A                   |
| ASK                      | Starting ask price           | Highest ask price           | Lowest ask price            | Last ask price              | N/A                   |
| HISTORICAL_VOLATILITY    | Starting volatility          | Highest volatility          | Lowest volatility           | Last volatility             | N/A                   |
| OPTION_IMPLIED_VOLATILITY| Starting implied volatility  | Highest implied volatility  | Lowest implied volatility   | Last implied volatility     | N/A                   |
| AGGTRADES                | First traded price           | Highest traded price        | Lowest traded price         | Last traded price           | Total traded volume   |

> **Notes:**
> - `TRADES` data is adjusted for splits, but not dividends.
> - `AGGTRADES` data should only be used with Crypto contracts this replace the 'TRADES' which does not work with this type of contract.

### **Available Data per Product**

| Product Type      | TRADES | BID | ASK | HISTORICAL_VOLATILITY | OPTION_IMPLIED_VOLATILITY | AGGTRADES |
|-------------------|--------|-----|-----|-----------------------|---------------------------|-----------|
| Stocks            | Y      | Y   | Y   | Y                     | Y                         | N         |
| Options           | Y      | Y   | Y   | N                     | N                         | N         |
| ETFs              | Y      | Y   | Y   | Y                     | Y                         | N         |
| Indices           | Y      | N   | N   | Y                     | Y                         | N         |
| Bonds             | Y      | Y   | Y   | N                     | N                         | N         |
| Cryptocurrency    | N      | Y   | Y   | N                     | N                         | Y         |

## Query Patterns

### 1. Trade Prices and Volume Features (for momentum, trend, volume features)
```sql
SELECT date, close, volume
FROM (
    SELECT 
        date,
        close,
        volume,
        ROW_NUMBER() OVER (
            PARTITION BY strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE symbol = ? AND what_to_show = 'TRADES'
)
WHERE rn = 1
ORDER BY date DESC;
```

### 2. Option Implied Volatility (for alpha calculation)
```sql
SELECT date, implied_volatility
FROM (
    SELECT 
        date,
        close AS implied_volatility,
        ROW_NUMBER() OVER (
            PARTITION BY strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE symbol = ? 
      AND what_to_show = 'OPTION_IMPLIED_VOLATILITY'
)
WHERE rn = 1
ORDER BY date DESC;
```

### 3. Historical Volatility (pre-calculated in database)
```sql
SELECT date, historical_volatility
FROM (
    SELECT 
        date,
        close AS historical_volatility,
        ROW_NUMBER() OVER (
            PARTITION BY strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE symbol = ? 
      AND what_to_show = 'HISTORICAL_VOLATILITY'
)
WHERE rn = 1
ORDER BY date DESC;
```

### 4. Bid Prices
```sql
SELECT date, bid
FROM (
    SELECT 
        date,
        close AS bid,
        ROW_NUMBER() OVER (
            PARTITION BY strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE symbol = ? 
      AND what_to_show = 'BID'
)
WHERE rn = 1
ORDER BY date DESC;
```

### 5. Ask Prices
```sql
SELECT date, ask
FROM (
    SELECT 
        date,
        close AS ask,
        ROW_NUMBER() OVER (
            PARTITION BY strftime('%Y-%m-%d', date)
            ORDER BY date DESC
        ) AS rn
    FROM market_data
    WHERE symbol = ? 
      AND what_to_show = 'ASK'
)
WHERE rn = 1
ORDER BY date DESC;
```

## Implementation for 40 New Features

### load_market_data() Method
```python
def load_market_data(self, symbol: str, days_back: int = 120) -> dict:
    """Load all required data from market_data table."""

    # 1. Load trade prices AND volume (TRADES has both columns)
    query_trades = f"""
        SELECT date, close, volume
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

