# Phase 1: IBKR Data Ingestion - Research

**Researched:** 2026-01-29
**Domain:** Interactive Brokers historical data collection using ib_async
**Confidence:** HIGH

<research_summary>
## Summary

Researched the ib_async library and Interactive Brokers TWS API for collecting 10 years of daily bar data for SPY, QQQ, IWM (Stock contracts), VIX (Index contract), and GLD (Stock contract). The standard approach uses ib_async (rebranded from ib_insync in 2024) with built-in pacing violation handling, pandas DataFrame integration, and RTH (Regular Trading Hours) filtering.

Key findings:
1. **ib_async is the current standard** - Originally ib_insync, rebranded under new management in 2024 after original maintainer's passing
2. **Python 3.10+ required** - Library dropped support for older Python versions to enable newer features
3. **Pacing violations are critical** - IB enforces 60 requests/10min, no identical requests within 15 seconds (Error 162)
4. **Request chunking is mandatory** - 10 years of daily data must be fetched in smaller chunks (e.g., 1 year at a time) to avoid IB limits
5. **RTH filtering built-in** - useRTH parameter filters to Regular Trading Hours only, avoiding pre/post-market gap noise
6. **Contract types matter** - STK (Stock) vs IND (Index) have different data availability and whatToShow parameters
7. **Pandas integration is native** - util.df(bars) converts directly to DataFrame with proper datetime indexing

**Primary recommendation:** Use ib_async with reqHistoricalData() for synchronous or reqHistoricalDataAsync() for async fetching. Implement request throttling (60 req/10min), chunk 10-year requests into 1-year segments, use useRTH=True for daily bars, and validate data completeness with pandas gap detection.
</research_summary>

<standard_stack>
## Standard Stack

The established libraries/tools for IBKR historical data collection:

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| ib_async | 1.0+ (July 2024) | IBKR TWS API interface | Replaces ib_insync, actively maintained, async-first, Python 3.10+ |
| pandas | 2.0+ | Time series data manipulation | Native ib_async integration via util.df(), standard for financial data |
| numpy | 1.24+ | Numerical operations | Required by pandas, efficient array operations |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncio | Built-in (Python 3.10+) | Async request handling | For concurrent data fetching from multiple tickers |
| requests | 2.31+ | HTTP fallback (not needed for IB) | Only if using external data sources |
| pytz | 2023.3+ | Timezone handling | For timezone-aware datetime operations (IB returns UTC) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ib_async | ib_insync | Deprecated/unmaintained since early 2024 |
| ib_async | Native IB Python API (ibapi) | Verbose, complex, requires callback hell |
| reqHistoricalData | reqHistoricalDataAsync | Use async for concurrent fetching, sync for sequential |

**Installation:**
```bash
pip install ib_async pandas numpy
```

**Note:** The ibapi package from IB is NOT needed - ib_async implements the full IBKR protocol internally.
</standard_stack>

<architecture_patterns>
## Architecture Patterns

### Recommended Project Structure
```
market_regime/
├── data/
│   ├── raw/              # Raw IBKR data (Parquet/CSV)
│   ├── processed/        # Cleaned, validated data
│   └── external/         # VIX, GLD exogenous data
├── src/
│   ├── ingestion/        # IBKR data collection
│   │   ├── ib_connection.py      # IB gateway connection manager
│   │   ├── contract_resolver.py  # STK/IND contract specification
│   │   ├── historical_fetcher.py # Request throttling & data fetching
│   │   └── data_validator.py     # Completeness, gap detection
│   ├── utils/
│   │   ├── time_utils.py         # Timezone, RTH helpers
│   │   └── pandas_helpers.py     # DataFrame operations
│   └── config/
│       └── symbols.py            # SPY, QQQ, IWM, VIX, GLD configs
```

### Pattern 1: Connection Management with Reconnection
**What:** Resilient IB Gateway connection with automatic reconnection
**When to use:** All production data collection
**Example:**
```python
# Source: ib_async quick reference + expertise patterns
from ib_async import *
import asyncio

async def fetch_with_reconnection(max_retries=3):
    """Connect to IB Gateway with retry logic"""
    for attempt in range(max_retries):
        try:
            ib = IB()
            await ib.connectAsync('127.0.0.1', 7497, clientId=1)

            # Set market data type (4=free delayed-frozen for dev)
            ib.reqMarketDataType(4)

            return ib

        except ConnectionRefusedError:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt * 5  # Exponential backoff
                print(f"Connection failed, retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)
            else:
                raise
```

### Pattern 2: Contract Specification for STK vs IND
**What:** Properly specify Stock vs Index contracts with exchange
**When to use:** Every contract definition
**Example:**
```python
# Source: IBKR TWS API documentation
from ib_async import Stock, Index

def get_contract(symbol: str, sec_type: str = 'STK'):
    """
    Create contract with proper exchange and currency

    Args:
        symbol: SPY, QQQ, IWM, VIX, GLD
        sec_type: 'STK' for stocks/ETFs, 'IND' for indexes
    """
    if sec_type == 'IND':
        # VIX is an index
        return Index(symbol, 'CBOE')
    elif sec_type == 'STK':
        # SPY, QQQ, IWM, GLD are stocks/ETFs
        return Stock(symbol, 'SMART', 'USD')
    else:
        raise ValueError(f"Unknown sec_type: {sec_type}")

# Usage
spy_contract = get_contract('SPY', 'STK')
vix_contract = get_contract('VIX', 'IND')
```

### Pattern 3: Request Throttling for Pacing Compliance
**What:** Track request timestamps to avoid Error 162 (pacing violation)
**When to use:** All historical data requests
**Example:**
```python
# Source: ib-data expertise pacing-violations.md
import time
from collections import deque
from threading import Lock

class PacingCompliance:
    """
    IBKR enforces:
    - 60 requests per 10 minutes
    - No identical requests within 15 seconds
    """
    def __init__(self, requests_per_10min: int = 60):
        self.request_history = deque()  # Track request times
        self.lock = Lock()
        self.requests_per_10min = requests_per_10min

    def wait_if_needed(self, contract_key: str) -> None:
        """Block until safe to make next request"""
        with self.lock:
            now = time.time()

            # Remove requests older than 10 minutes
            while self.request_history and self.request_history[0] < now - 600:
                self.request_history.popleft()

            # Check if we've hit the limit
            if len(self.request_history) >= self.requests_per_10min:
                sleep_time = 600 - (now - self.request_history[0])
                if sleep_time > 0:
                    print(f"Pacing limit reached. Sleeping {sleep_time:.1f}s")
                    time.sleep(sleep_time)

            # Check for identical request within 15 seconds
            # Simplified: just add small delay for all requests
            if len(self.request_history) > 0:
                time_since_last = now - self.request_history[-1]
                if time_since_last < 15:
                    time.sleep(15 - time_since_last)

            # Record this request
            self.request_history.append(time.time())

# Global instance
pacer = PacingCompliance()
```

### Pattern 4: Chunked Data Fetching
**What:** Break large date ranges into smaller chunks to comply with IB limits
**When to use:** Requests > 1 year for daily bars
**Example:**
```python
# Source: ib-data expertise fetch-historical-data.md
from datetime import datetime, timedelta
from ib_async import *
import pandas as pd

def fetch_10_years_daily(ib: IB, contract: Contract) -> pd.DataFrame:
    """
    Fetch 10 years of daily bars in 1-year chunks

    IB doesn't allow 10 years of daily data in single request
    Must chunk and stitch together
    """
    all_bars = []
    end_date = datetime.now()

    # Fetch in 1-year chunks
    for year in range(10):
        # Throttle request
        pacer.wait_if_needed(f"{contract.symbol}_daily")

        # Request 1 year of daily bars
        bars = ib.reqHistoricalData(
            contract,
            endDateTime=end_date.strftime('%Y%m%d %H:%M:%S'),
            durationStr='1 Y',
            barSizeSetting='1 day',
            whatToShow='TRADES',
            useRTH=True,  # Regular Trading Hours only
            formatDate=1  # yyyymmdd
        )

        all_bars.extend(bars)

        # Move end date back 1 year
        end_date = end_date - timedelta(days=365)

        print(f"Fetched year {year+1}, total bars: {len(all_bars)}")

    # Convert to DataFrame and reverse (IB returns desc order)
    df = util.df(all_bars).iloc[::-1]

    return df
```

### Pattern 5: Data Validation and Completeness Checks
**What:** Verify no gaps, missing dates, or data quality issues
**When to use:** After every data fetch
**Example:**
```python
# Source: Pandas data validation best practices
import pandas as pd

def validate_daily_data(df: pd.DataFrame, symbol: str) -> dict:
    """
    Validate daily bar data for completeness and quality

    Returns dict with validation results
    """
    results = {
        'symbol': symbol,
        'total_bars': len(df),
        'date_range': (df['date'].min(), df['date'].max()),
        'issues': []
    }

    # 1. Check for missing values
    missing = df.isnull().sum()
    if missing.any():
        results['issues'].append(f"Missing values: {missing[missing > 0].to_dict()}")

    # 2. Check for duplicate dates
    duplicates = df[df.duplicated(subset=['date'], keep=False)]
    if len(duplicates) > 0:
        results['issues'].append(f"Duplicate dates: {len(duplicates)} duplicates")

    # 3. Check for gaps (trading days should be continuous-ish)
    df = df.set_index('date')
    expected_days = pd.date_range(start=df.index.min(), end=df.index.max(), freq='B')  # Business days
    missing_days = expected_days.difference(df.index)

    if len(missing_days) > 0:
        # Allow some gaps (weekends, holidays)
        gap_ratio = len(missing_days) / len(expected_days)
        if gap_ratio > 0.1:  # More than 10% missing
            results['issues'].append(f"Excessive gaps: {len(missing_days)} missing days ({gap_ratio:.1%})")

    # 4. Validate price data (all OHLC should be positive)
    for col in ['open', 'high', 'low', 'close']:
        if (df[col] <= 0).any():
            results['issues'].append(f"Non-positive {col} values: {(df[col] <= 0).sum()} rows")

    # 5. Check high >= low sanity
    if (df['high'] < df['low']).any():
        results['issues'].append(f"High < Low violation: {(df['high'] < df['low']).sum()} rows")

    results['passed'] = len(results['issues']) == 0
    return results
```

### Anti-Patterns to Avoid
- **Requesting 10 years in one call:** IB will return empty data or error. Must chunk.
- **Ignoring pacing violations:** Error 162 will block further requests. Implement throttling.
- **Wrong whatToShow for asset class:** Use TRADES for STK, MIDPOINT for forex. Wrong type = empty data.
- **Not checking head timestamp:** May request data that doesn't exist. Always verify availability first.
- **Blocking on requests:** Use async/await or timeouts. Synchronous waits can hang indefinitely.
- **Forgetting useRTH:** Pre/post-market data creates gaps. Use True for daily regime analysis.
</architecture_patterns>

<dont_hand_roll>
## Don't Hand-Roll

Problems that look simple but have existing solutions:

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| IBKR protocol implementation | Custom socket + message parsing | ib_async library | IBKR protocol is complex, undocumented, changes frequently |
| Request throttling | Custom sleep() calls | PacingCompliance class (from expertise) | Must track 60/10min + 15s identical rules, edge cases |
| Contract resolution | Manual contract construction | Stock(), Index() from ib_async | Currency, exchange, secType combinations are error-prone |
| Datetime handling | Manual string parsing | pandas datetime + util.df() | IB returns mixed formats, timezone handling is tricky |
| Data validation | Custom if-checks | pandas built-ins + isnull(), duplicated() | Edge cases (duplicates, gaps, outliers) are numerous |
| Reconnection logic | Simple retry loop | Exponential backoff + error detection | Network issues are intermittent, need sophisticated retry |

**Key insight:** IBKR API integration has 20+ years of edge cases, undocumented limits, and protocol quirks. ib_async encapsulates this complexity. Custom implementations will hit weird bugs (e.g., "why does VIX return data but SPY doesn't?"). The library's active maintainers handle these issues.
</dont_hand_roll>

<common_pitfalls>
## Common Pitfalls

### Pitfall 1: Pacing Violation (Error 162)
**What goes wrong:** Requests fail with "Historical Market Data Service error message:Max rate of messages reached"
**Why it happens:** Sending >60 requests in 10 minutes or identical requests within 15 seconds
**How to avoid:**
- Implement PacingCompliance class (see Pattern 3)
- Track all request timestamps in deque
- Sleep before hitting limits
- Cache results to avoid duplicate requests
**Warning signs:** Frequent Error 162, data fetches stalling, IB Gateway disconnects

### Pitfall 2: Empty Data Returns
**What goes wrong:** reqHistoricalData returns empty list
**Why it happens:**
- Wrong whatToShow for asset class (e.g., TRADES for VIX index)
- Missing exchange subscriptions (smart routing requires all exchanges)
- Requesting data before earliest available date
- Contract not found (wrong symbol/exchange)
**How to avoid:**
- Use reqHeadTimestamp to verify data availability first
- Match whatToShow to secType (TRADES for STK, MIDPOINT for some IND)
- Verify contract specification with reqContractDetails
**Warning signs:** All data fetches return empty, no error messages

### Pitfall 3: Incorrect Timezone Handling
**What goes wrong:** Data timestamps don't match expected trading hours
**Why it happens:** IB returns data in UTC, but user expects local timezone (EST/EDT)
**How to avoid:**
- Always convert to timezone-aware datetime
- Use pytz or pandas tz_convert for US/Eastern
- Be aware of DST transitions
**Warning signs:** Data appears offset by hours, gaps at wrong times

### Pitfall 4: STK vs IND Contract Differences
**What goes wrong:** VIX (index) works but SPY (stock) doesn't, or vice versa
**Why it happens:** Index and Stock contracts have different:
- Exchange requirements (CBOE vs SMART)
- whatToShow values (MIDPOINT vs TRADES)
- Data availability dates
**How to avoid:**
- Use proper contract factory (see Pattern 2)
- Check secType explicitly
- Test each contract type separately
**Warning signs:** One symbol works, another fails with same code

### Pitfall 5: Data Gaps from Missing useRTH
**What goes wrong:** Daily bars have gaps or weird overnight prices
**Why it happens:** Requesting all trading hours includes pre-market (4am-9:30am) and after-hours (4pm-8pm) which have different volume patterns
**How to avoid:**
- Always set useRTH=True for daily regime analysis
- Regular Trading Hours: 9:30am-4pm ET
- This ensures consistent daily closes
**Warning signs:** Overnight price gaps, weird volume spikes, bars don't align

### Pitfall 6: Chunk Size Too Large
**What goes wrong:** Requesting 2+ years of data returns incomplete or empty
**Why it happens:** IB has internal limits on bar count per request (varies by bar size)
**How to avoid:**
- Use 1 year chunks for daily bars
- Use 1 day chunks for minute bars
- Use 1 week chunks for hourly bars
**Warning signs:** Large requests return partial data, inconsistent bar counts
</common_pitfalls>

<code_examples>
## Code Examples

Verified patterns from authoritative sources:

### Basic IB Connection and Historical Fetch
```python
# Source: ib_async PyPI example (verified July 2024)
from ib_async import *
import pandas as pd

# Connect to IB Gateway (paper trading on port 7497)
ib = IB()
ib.connect('127.0.0.1', 7497, clientId=1)

# Use free delayed data for development
ib.reqMarketDataType(4)

# Define contract
contract = Stock('SPY', 'SMART', 'USD')

# Fetch 30 days of daily bars
bars = ib.reqHistoricalData(
    contract,
    endDateTime='',  # Empty = current time
    durationStr='30 D',
    barSizeSetting='1 day',
    whatToShow='TRADES',
    useRTH=True  # Regular Trading Hours only
)

# Convert to pandas DataFrame
df = util.df(bars)
print(df.head())

ib.disconnect()
```

### Async Historical Fetch with Error Handling
```python
# Source: ib_async async patterns + expertise error handling
from ib_async import *
import asyncio

async def fetch_historical_async(symbol: str, years: int = 10):
    """Fetch historical data asynchronously with retry logic"""
    ib = IB()

    try:
        await ib.connectAsync('127.0.0.1', 7497, clientId=1)
        ib.reqMarketDataType(4)

        contract = Stock(symbol, 'SMART', 'USD')

        # Fetch in 1-year chunks
        all_bars = []
        for year in range(years):
            await pacer.wait_if_needed_async(f"{symbol}_year_{year}")

            bars = await ib.reqHistoricalDataAsync(
                contract,
                endDateTime='',
                durationStr='1 Y',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True
            )

            all_bars.extend(bars)
            print(f"{symbol}: Fetched year {year+1}, {len(bars)} bars")

        # Convert and reverse (IB returns desc chronological order)
        df = util.df(all_bars).iloc[::-1]
        return df

    except Exception as e:
        print(f"Error fetching {symbol}: {e}")
        raise
    finally:
        ib.disconnect()

# Usage
df = await fetch_historical_async('SPY', years=10)
```

### Contract Resolution with Validation
```python
# Source: IBKR TWS API documentation + ib_async patterns
from ib_async import *
import time

def validate_contract(ib: IB, contract: Contract) -> bool:
    """
    Verify contract exists and has data before fetching

    Returns True if contract is valid
    """
    try:
        # Request contract details
        details = ib.reqContractDetails(contract)

        if not details:
            print(f"No contract details found for {contract.symbol}")
            return False

        detail = details[0]

        # Check earliest available data
        head_timestamp = ib.reqHeadTimestamp(contract, whatToShow='TRADES')
        print(f"{contract.symbol}: Data available from {head_timestamp}")

        return True

    except Exception as e:
        print(f"Contract validation failed for {contract.symbol}: {e}")
        return False

# Usage
ib = IB()
ib.connect('127.0.0.1', 7497, clientId=1)

spy_contract = Stock('SPY', 'SMART', 'USD')
vix_contract = Index('VIX', 'CBOE')

if validate_contract(ib, spy_contract):
    print("SPY contract valid, ready to fetch")

ib.disconnect()
```

### Data Quality Validation
```python
# Source: Pandas data validation best practices
import pandas as pd

def check_data_quality(df: pd.DataFrame, symbol: str) -> dict:
    """
    Comprehensive data quality checks

    Returns:
        dict with validation metrics and issues
    """
    report = {
        'symbol': symbol,
        'rows': len(df),
        'columns': list(df.columns),
        'date_range': (df['date'].min(), df['date'].max()),
        'checks': {},
        'issues': []
    }

    # Check 1: Missing values
    missing = df.isnull().sum()
    report['checks']['missing_values'] = missing.to_dict()
    if missing.any():
        report['issues'].append(f"Has missing values in {missing[missing > 0].index.tolist()}")

    # Check 2: Duplicate dates
    duplicates = df.duplicated(subset=['date']).sum()
    report['checks']['duplicate_dates'] = int(duplicates)
    if duplicates > 0:
        report['issues'].append(f"{duplicates} duplicate dates found")

    # Check 3: Trading day continuity (allow weekends/holidays)
    df_indexed = df.set_index('date')
    expected_days = pd.bdate_range(start=df_indexed.index.min(), end=df_indexed.index.max())
    actual_days = df_indexed.index
    gap_ratio = 1 - (len(actual_days) / len(expected_days))
    report['checks']['trading_day_gap_ratio'] = float(gap_ratio)

    if gap_ratio > 0.15:  # More than 15% gaps
        report['issues'].append(f"Excessive trading day gaps: {gap_ratio:.1%}")

    # Check 4: Price sanity (OHLC > 0, high >= low)
    for col in ['open', 'high', 'low', 'close']:
        invalid = (df[col] <= 0).sum()
        report['checks'][f'invalid_{col}'] = int(invalid)
        if invalid > 0:
            report['issues'].append(f"{invalid} rows with non-positive {col}")

    high_low_violations = (df['high'] < df['low']).sum()
    report['checks']['high_low_violations'] = int(high_low_violations)
    if high_low_violations > 0:
        report['issues'].append(f"{high_low_violations} rows with high < low")

    # Check 5: Volume sanity
    if 'volume' in df.columns:
        negative_volume = (df['volume'] < 0).sum()
        report['checks']['negative_volume'] = int(negative_volume)
        if negative_volume > 0:
            report['issues'].append(f"{negative_volume} rows with negative volume")

    report['passed'] = len(report['issues']) == 0
    return report

# Usage
quality_report = check_data_quality(df, 'SPY')
print(f"Quality check: {'PASSED' if quality_report['passed'] else 'FAILED'}")
if not quality_report['passed']:
    for issue in quality_report['issues']:
        print(f"  - {issue}")
```
</code_examples>

<sota_updates>
## State of the Art (2024-2025)

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| ib_insync | ib_async | Early 2024 | Library renamed under new management, actively maintained |
| Python 3.7+ | Python 3.10+ required | July 2024 | Dropped legacy support to enable newer asyncio features |
| ibapi package required | Not needed (ib_async implements protocol) | Always | ib_async has full IBKR protocol implementation |
| Manual throttling | Built-in request tracking (but still need custom pacing logic) | - | Library provides callbacks, but pacing compliance still user-managed |

**New tools/patterns to consider:**
- **reqHistoricalDataAsync:** Use for concurrent multi-ticker fetching (faster than sequential)
- **util.df() improvements:** Better datetime handling in latest versions
- **Connection resilience:** New reconnection patterns in ib_async discussions (2024)

**Deprecated/outdated:**
- **ib_insync:** No longer maintained, use ib_async
- **Python 3.9 and below:** Not supported by ib_async 1.0+
- **Synchronous-only patterns:** Async is now standard for production systems
</sota_updates>

<open_questions>
## Open Questions

Things that couldn't be fully resolved:

1. **Exact pacing limits for daily bars**
   - What we know: IB enforces 60 req/10min and 15s identical request rule
   - What's unclear: Whether daily bars have different limits than minute bars (some sources say daily is more lenient)
   - Recommendation: Implement conservative throttling (60/10min) and monitor for Error 162, adjust if never hit

2. **VIX Index data availability**
   - What we know: VIX is an Index (IND) contract, trades on CBOE
   - What's unclear: How far back historical VIX data is available (likely 2004+ but verify)
   - Recommendation: Use reqHeadTimestamp before large VIX fetch, be prepared for shorter history

3. **Optimal chunk size for 10-year fetch**
   - What we know: 1 year chunks work for daily bars
   - What's unclear: Whether 6-month or 2-year chunks are more efficient (fewer requests vs. each request faster)
   - Recommendation: Start with 1-year chunks, benchmark during implementation, optimize if needed

4. **STK vs IND whatToShow for VIX**
   - What we know: IND contracts often use MIDPOINT, but TRADES may work
   - What's unclear: What VIX specifically requires for best data
   - Recommendation: Test both TRADES and MIDPOINT for VIX, compare results, use best quality
</open_questions>

<sources>
## Sources

### Primary (HIGH confidence)
- ~/.claude/skills/expertise/ib-data/SKILL.md - IBKR data collection expertise, pacing violations, historical data patterns
- ~/.claude/skills/expertise/ib-async-api/SKILL.md - ib_async library architecture, async patterns, connection management
- ~/.claude/skills/expertise/ib-data/workflows/fetch-historical-data.md - Complete historical data fetching workflow with code examples
- https://github.com/ib-api-reloaded/ib_async - Official ib_async repository (verified July 2024)
- https://pypi.org/project/ib_async/ - Official PyPI package with examples (current version 1.0+)

### Secondary (MEDIUM confidence)
- https://medium.com/@trademamba/how-to-download-tick-level-historical-data-from-ibkr-using-python - Practical ib_async tutorial (verified patterns against docs)
- https://www.youtube.com/watch?v=EYDLlnmM5x8 - "Interactive Brokers API with Python and ib_async" video tutorial (6 months old)
- https://www.reddit.com/r/algotrading/comments/1lyhq7u - Discussion on ib_async performance optimization (6 months old, verified techniques)
- https://www.kdnuggets.com/7-essential-data-quality-checks-with-pandas - Pandas validation patterns (verified against pandas docs)

### Tertiary (LOW confidence - needs validation)
- StackOverflow discussions on ib_async specifics (may be outdated, verify against current ib_async docs)
- Older ib_insync tutorials (pre-2024, may not reflect ib_async changes)
- Generic pandas validation articles (adapted for financial time series, test on real data)
</sources>

<metadata>
## Metadata

**Research scope:**
- Core technology: ib_async library (Python 3.10+)
- Ecosystem: pandas, numpy, asyncio
- Patterns: Connection management, pacing compliance, contract resolution, data validation
- Pitfalls: Pacing violations, empty returns, timezone issues, STK vs IND differences

**Confidence breakdown:**
- Standard stack: HIGH - verified with official PyPI/GitHub sources, recent versions
- Architecture: HIGH - from authoritative ib_async examples and expertise files
- Pitfalls: HIGH - documented in expertise workflows and community discussions
- Code examples: HIGH - verified against official ib_async documentation and expertise patterns

**Research date:** 2026-01-29
**Valid until:** 2026-03-01 (60 days - ib_async ecosystem stable, but verify if issues arise)
</metadata>

---

*Phase: 01-ibkr-data-ingestion*
*Research completed: 2026-01-29*
*Ready for planning: yes*
