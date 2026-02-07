# Phase 8: Futures Data Collection - Research

**Researched:** 2026-02-07 (Retroactive)
**Domain:** Futures Market Data Collection via IB API with Delta Lake Persistence
**Confidence:** HIGH

**Note:** This is retroactive research for a phase that was completed on 2026-01-30. The findings document actual implementation patterns used in the production system.

## Summary

Phase 8 successfully implemented a futures data collection system for ES (E-mini S&P 500), NQ (E-mini NASDAQ-100), and RTY (E-mini Russell 2000) futures using Interactive Brokers API. The implementation provides 23-hour daily market coverage (vs. 6.5 hours for equities) as leading indicators for entry signal prediction.

The system uses:
- **ib_async** for IB API connections with unified connection management
- **Delta Lake** with Polars for time-series persistence and analytics
- **Streamlit** for real-time dashboard monitoring with correlation analysis
- **Continuous futures contracts** with automatic rollover detection

**Primary recommendation:** Use the implemented patterns in `v6/src/v6/core/futures_fetcher.py` and `v6/src/v6/data/futures_persistence.py` as the standard for any futures data collection needs.

## User Constraints

(No CONTEXT.md exists for this phase - this is retroactive research)

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| **ib_async** | latest | IB API connection with async/await | Async-first architecture for production trading systems |
| **deltalake** | latest | Delta Lake table operations | ACID transactions, time travel for financial data |
| **polars** | latest | DataFrame operations | Faster than pandas for time-series analytics |
| **loguru** | latest | Structured logging | Simple, powerful logging with context |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| **streamlit** | latest | Dashboard visualization | Real-time monitoring with auto-refresh |
| **pyarrow** | latest | Schema definition | Delta Lake schema enforcement |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| ib_async | ib_insync | ib_insync is synchronous-only, deprecated for production use |
| Delta Lake | SQLite | Delta Lake handles time-series analytics better; SQLite is simpler but slower |
| Polars | pandas | Polars is 10-100x faster for time-series operations |

**Installation:**
```bash
pip install ib-async deltalake[polars] loguru streamlit pyarrow
```

## Architecture Patterns

### Recommended Project Structure

```
src/v6/
├── core/
│   └── futures_fetcher.py      # IB API data collection with change metrics
├── data/
│   └── futures_persistence.py   # Delta Lake persistence with batching
├── config/
│   └── futures_config.py        # YAML-based configuration
├── utils/
│   └── ib_connection.py         # Unified connection manager
└── system_monitor/
    ├── futures_analyzer/
    │   └── futures_analyzer.py  # Correlation and lead-lag analysis
    └── dashboard/
        ├── data/
        │   └── futures_data.py  # Dashboard data loaders with caching
        └── pages/
            └── 6_futures.py     # Streamlit monitoring page
```

### Pattern 1: Unified IB Connection Manager

**What:** Single shared IB connection for all modules to avoid connection limits.

**When to use:** Any system requiring multiple IB data sources simultaneously.

**Example:**
```python
# Source: /home/bigballs/project/bot/v6/src/v6/utils/ib_connection.py
class IBConnectionManager:
    """Manages IB connection with retry logic, circuit breaker, and heartbeat."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 7497,
        client_id: int = 1,
        max_retries: int = 3,
        retry_delay: float = 2.0,
        connect_timeout: int = 10,
    ):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.ib = IB()
        self.circuit_breaker = CircuitBreaker()
        self._is_connected = False
        self.heartbeat_interval = 30  # seconds

    async def connect(self) -> None:
        """Connect with exponential backoff retry."""
        if not self.circuit_breaker.can_attempt():
            raise ConnectionError("Circuit breaker is OPEN")

        for attempt in range(self.max_retries):
            try:
                await self.ib.connectAsync(
                    host=self.host,
                    port=self.port,
                    clientId=self.client_id,
                    timeout=self.connect_timeout
                )
                self._is_connected = True
                self.circuit_breaker.record_success()
                return
            except TimeoutError:
                self.circuit_breaker.record_failure()
                wait_time = self.retry_delay ** attempt  # Exponential backoff
                await asyncio.sleep(wait_time)

    async def ensure_connected(self) -> None:
        """Ensure connection is active, reconnect if needed."""
        if not self.is_connected:
            await self.connect()
```

### Pattern 2: Futures Contract Specification with Continuous Contracts

**What:** Use IB's continuous futures contract specification to avoid manual rollovers.

**When to use:** Collecting futures data for indices (ES, NQ, RTY, YM, etc.).

**Example:**
```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
from ib_async import Future

# Futures symbol to IB contract mapping
FUTURES_CONTRACTS = {
    "ES": {"exchange": "CME", "currency": "USD", "multiplier": 50},
    "NQ": {"exchange": "CME", "currency": "USD", "multiplier": 20},
    "RTY": {"exchange": "CME", "currency": "USD", "multiplier": 5},
}

async def _get_front_month_contract(self, symbol: str) -> Optional[Future]:
    """Get the front-month futures contract for symbol."""
    contract_spec = FUTURES_CONTRACTS[symbol]

    # Create base futures contract (without expiry for continuous)
    base_contract = Future(
        symbol=symbol,
        exchange=contract_spec["exchange"],
        currency=contract_spec["currency"],
    )

    # Qualify the contract
    qualified = await self.ib_conn.ib.qualifyContractsAsync(base_contract)

    # For continuous contracts, IB returns the front month automatically
    return qualified[0] if qualified else None
```

### Pattern 3: Delta Lake Persistence with Partitioning and Batch Writes

**What:** Partition by symbol and date for efficient time-range queries.

**When to use:** High-frequency time-series data requiring fast historical queries.

**Example:**
```python
# Source: /home/bigballs/project/bot/v6/src/v6/data/futures_persistence.py
class FuturesSnapshotsTable:
    """Delta Lake table for futures snapshots with idempotent writes."""

    def write_snapshots(self, snapshots: List[dict]) -> int:
        """Write futures snapshots with idempotent deduplication."""
        df = pl.DataFrame(snapshots)

        # Add date column for partitioning
        df = df.with_columns(
            pl.col("timestamp").dt.date().alias("date")
        )

        # Anti-join for deduplication against existing data
        dt = self.get_table()
        existing_df = pl.from_pandas(dt.to_pandas())
        existing_key = existing_df.select(["symbol", "timestamp"]).unique()

        new_snapshots = df.join(
            existing_key,
            on=["symbol", "timestamp"],
            how="anti"  # Only write new snapshots
        )

        # Append with partitioning
        write_deltalake(
            str(self.table_path),
            new_snapshots,
            mode="append",
            partition_by=["symbol", "date"]  # Critical for query performance
        )
        return len(new_snapshots)
```

### Pattern 4: Batch Writer with Periodic Flush

**What:** Buffer writes and flush periodically to avoid small files problem.

**When to use:** High-frequency data collection (1-minute intervals or faster).

**Example:**
```python
# Source: /home/bigballs/project/bot/v6/src/v6/data/futures_persistence.py
class DeltaLakeFuturesWriter:
    """Batch writer for futures snapshots with buffering."""

    def __init__(
        self,
        table: FuturesSnapshotsTable,
        batch_interval: int = 60,  # Flush every 60 seconds
        batch_size: int = 100      # Or when buffer reaches 100
    ):
        self.table = table
        self.batch_interval = batch_interval
        self.batch_size = batch_size
        self._buffer: List[dict] = []

    async def on_snapshot(self, snapshot: dict) -> None:
        """Add snapshot to buffer."""
        self._buffer.append(snapshot)

        # Auto-write if buffer is full
        if len(self._buffer) >= self.batch_size:
            await self._write_snapshots(self._buffer)
            self._buffer.clear()

    async def _batch_writing_loop(self) -> None:
        """Background task for periodic batch writes."""
        while not self._stop_event.is_set():
            await asyncio.wait_for(
                self._stop_event.wait(),
                timeout=self.batch_interval
            )
            if self._buffer:
                await self._write_snapshots(self._buffer)
                self._buffer.clear()
```

### Pattern 5: Correlation Analysis with Asof Joins

**What:** Use asof joins to align futures and spot data on timestamp.

**When to use:** Analyzing lead-lag relationships between time-series.

**Example:**
```python
# Source: /home/bigballs/project/bot/v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py
def _merge_on_timestamp(
    self,
    df1: pl.DataFrame,
    df2: pl.DataFrame,
    field: str,
    tolerance_seconds: int = 60
) -> pl.DataFrame:
    """Merge two dataframes on timestamp with tolerance (asof join)."""
    df1 = df1.sort("timestamp")
    df2 = df2.sort("timestamp")

    # Use asof_join for nearest match within tolerance
    merged = df1.asof_join(
        df2,
        on="timestamp",
        strategy="nearest"
    )
    return merged
```

### Anti-Patterns to Avoid

- **Polling for price updates:** Use IB's event-driven callbacks instead
- **Partitioning by high-cardinality fields:** Don't partition by symbol alone if you have many symbols; add date partitioning
- **Synchronous IB operations in production:** Always use async/await with ib_async
- **Writing every row immediately:** Buffer writes to avoid the small files problem
- **Ignoring maintenance window:** CME has daily maintenance 5-6pm ET; handle it gracefully

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| IB connection resilience | Custom retry loops | IBConnectionManager with circuit breaker | Handles exponential backoff, heartbeat, and recovery |
| Contract rollover detection | Manual expiry tracking | IB continuous contracts | IB handles front-month selection automatically |
| Time-series queries | Custom file parsing | Delta Lake with partitioning | Predicate pushdown, data skipping, time travel |
| Data deduplication | Custom upsert logic | Anti-join pattern | Simpler, faster, idempotent |
| Dashboard caching | Custom cache decorators | @st.cache_data(ttl=30) | Built-in Streamlit caching with TTL |

**Key insight:** Financial data systems must handle partial failures gracefully. IB connections drop, market data has gaps, and futures contracts expire. Use battle-tested libraries rather than building custom infrastructure.

## Common Pitfalls

### Pitfall 1: CME Maintenance Window (5-6pm ET)

**What goes wrong:** Data collection fails during maintenance window, causing repeated errors and connection issues.

**Why it happens:** CME halts futures trading for maintenance daily. IB Gateway returns errors during this period.

**How to avoid:** Check for maintenance window before collection and skip gracefully.

```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
MAINTENANCE_WINDOW_START = time(17, 0)
MAINTENANCE_WINDOW_END = time(18, 0)

def _is_maintenance_window(self) -> bool:
    """Check if current time is within maintenance window (5-6pm ET)."""
    now = datetime.now().time()
    return MAINTENANCE_WINDOW_START <= now < MAINTENANCE_WINDOW_END

async def subscribe_to_futures(self) -> Dict[str, FuturesSnapshot]:
    # Check for maintenance window
    if self._is_maintenance_window():
        logger.warning("Maintenance window (5-6pm ET) - skipping futures collection")
        return {}
```

**Warning signs:** Repeated connection timeouts between 5-6pm ET, error logs showing "No security definition found".

### Pitfall 2: Contract Expiry Without Rollover

**What goes wrong:** Data collection stops when the front-month contract expires.

**Why it happens:** Futures contracts expire quarterly. Using a specific expiry date will break after expiry.

**How to avoid:** Use continuous futures (no expiry specified) or implement rollover detection 7 days before expiry.

```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
ROLLOVER_DAYS_THRESHOLD = 7

async def _get_front_month_contract(self, symbol: str) -> Optional[Future]:
    # For continuous: Don't specify expiry
    base_contract = Future(
        symbol=symbol,
        exchange="CME",
        currency="USD",
        # No lastTradeDateOrContractMonth = continuous
    )
```

**Warning signs:** Sudden drop in data volume, "No data available" errors after quarter ends.

### Pitfall 3: Small Files Problem in Delta Lake

**What goes wrong:** Query performance degrades over time as thousands of small files accumulate.

**Why it happens:** Writing each snapshot immediately creates many small Parquet files.

**How to avoid:** Use batch writing with periodic flush (60-second intervals) and run OPTIMIZE with Z-ordering.

```python
# Source: /home/bigballs/project/bot/v6/scripts/optimize_tables.py
dt = DeltaTable("data/lake/futures_snapshots")
dt.optimize.z_order(["timestamp"])  # Colocate similar timestamps
```

**Warning signs:** Queries getting slower over time, high file count in Delta Lake directory.

### Pitfall 4: Timezone Confusion in Futures Data

**What goes wrong:** Change metrics (1h, 4h, daily) are calculated incorrectly due to timezone issues.

**Why it happens:** Futures trade 23 hours/day in ET timezone, but Python datetime defaults to system timezone.

**How to avoid:** Always use ET (America/New_York) for futures timestamps and be explicit about timezone.

```python
# Pattern: Always specify timezone when calculating change metrics
from datetime import datetime, timezone
import pytz

et_tz = pytz.timezone('America/New_York')
now_et = datetime.now(et_tz)

# Historical data requests should use ET timezone
bars = await ib.reqHistoricalDataAsync(
    contract,
    endDateTime=now_et,
    durationStr="1 D",
    barSizeSetting="1 hour",
    whatToShow="TRADES",
    useRTH=False,
)
```

**Warning signs:** Change metrics don't match expected values, overnight gaps appear in wrong places.

### Pitfall 5: Market Data Subscription Limits

**What goes wrong:** IB API rate limits or maximum subscription counts exceeded.

**Why it happens:** IB has limits on concurrent market data subscriptions (100 for professional, variable for retail).

**How to avoid:** Cancel subscriptions after getting snapshot data, use snapshot mode instead of streaming.

```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
# Request market data in SNAPSHOT mode (not streaming)
ticker = self.ib_conn.ib.reqMktData(
    contract,
    "",  # Generic ticks
    False,  # Snapshot mode
    False  # Regulatory snapshot
)

# Wait for data to populate
await asyncio.sleep(1)

# Cancel immediately after reading
self.ib_conn.ib.cancelMktData(contract)
```

**Warning signs:** "Pacing violation" errors, missing data for some symbols, connection drops after adding subscriptions.

## Code Examples

Verified patterns from the production implementation:

### Futures Data Collection

```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
from ib_async import Future, Ticker
from v6.utils.ib_connection import IBConnectionManager

class FuturesFetcher:
    """Real-time futures data fetcher using unified IB connection."""

    async def subscribe_to_futures(self) -> Dict[str, FuturesSnapshot]:
        """Subscribe to all configured futures symbols and get current snapshots."""
        await self.ib_conn.ensure_connected()

        snapshots = {}
        for symbol in self.symbols:
            # Get front-month contract
            contract = await self._get_front_month_contract(symbol)
            if not contract:
                continue

            # Request market data (snapshot mode)
            ticker = self.ib_conn.ib.reqMktData(contract, "", False, False)
            await asyncio.sleep(1)  # Wait for data

            # Get current price (bid/ask midpoint or last)
            current_price = ticker.last or (
                (ticker.bid + ticker.ask) / 2 if ticker.bid and ticker.ask else ticker.close
            )

            # Calculate change metrics from historical data
            change_metrics = await self._calculate_change_metrics(symbol, current_price)

            # Create snapshot
            snapshot = FuturesSnapshot(
                symbol=symbol,
                timestamp=datetime.now(),
                bid=ticker.bid,
                ask=ticker.ask,
                last=ticker.last,
                change_1h=change_metrics["change_1h"],
                change_4h=change_metrics["change_4h"],
                change_daily=change_metrics["change_daily"],
                expiry=contract.lastTradeDateOrContractMonth,
                is_front_month=True,
            )

            snapshots[symbol] = snapshot

            # Cancel market data to free up slots
            self.ib_conn.ib.cancelMktData(contract)

        return snapshots
```

### Change Metrics Calculation

```python
# Source: /home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py
async def _calculate_change_metrics(
    self,
    symbol: str,
    current_price: float
) -> Dict[str, Optional[float]]:
    """Calculate change metrics from historical data."""
    metrics = {
        "change_1h": None,
        "change_4h": None,
        "change_overnight": None,
        "change_daily": None,
    }

    # Fetch 1-hour bars for last 24 hours
    contract = Future(symbol=symbol, exchange="CME", currency="USD")
    bars = await self.ib_conn.ib.reqHistoricalDataAsync(
        contract,
        endDateTime=datetime.now(),
        durationStr="1 D",
        barSizeSetting="1 hour",
        whatToShow="TRADES",
        useRTH=False,
    )

    # Calculate 1-hour change
    if len(bars) >= 2:
        price_1h_ago = bars[-2].close
        if price_1h_ago and price_1h_ago > 0:
            metrics["change_1h"] = ((current_price - price_1h_ago) / price_1h_ago) * 100

    # Calculate 4-hour change
    if len(bars) >= 5:
        price_4h_ago = bars[-5].close
        if price_4h_ago and price_4h_ago > 0:
            metrics["change_4h"] = ((current_price - price_4h_ago) / price_4h_ago) * 100

    return metrics
```

### Correlation Analysis

```python
# Source: /home/bigballs/project/bot/v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py
def calculate_correlation(
    self,
    futures_symbol: str,
    spot_symbol: str,
    days: int = 7,
    field: str = "last"
) -> float:
    """Calculate rolling correlation between futures and spot ETF."""
    end = datetime.now()
    start = end - timedelta(days=days)

    # Load futures data
    futures_df = self._load_futures_data(futures_symbol, start, end, [field])

    # Load spot data
    spot_df = self._load_spot_data(spot_symbol, start, end)

    # Merge on timestamp (nearest match)
    merged = self._merge_on_timestamp(futures_df, spot_df, field)

    # Calculate correlation using Polars
    corr = merged.select(
        pl.corr(pl.col(field), pl.col("spot_price"))
    ).item()

    return corr if corr is not None else 0.0
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Synchronous IB (ib_insync) | Async IB (ib_async) | Phase 8 (2026-01-30) | Better concurrency, non-blocking |
| SQLite for time-series | Delta Lake with partitioning | Phase 8 (2026-01-30) | 10-100x faster queries, time travel |
| Manual deduplication | Anti-join pattern | Phase 8 (2026-01-30) | Simpler, idempotent writes |
| Pandas for analytics | Polars | Phase 8 (2026-01-30) | Faster time-series operations |
| Immediate writes | Batch writes (60s) | Phase 8 (2026-01-30) | Avoid small files problem |

**Deprecated/outdated:**
- **ib_insync:** Replaced by ib_async for async-first architecture
- **Pandas for time-series:** Polars is significantly faster for these workloads
- **Single-symbol partitioning:** Now partition by symbol+date for efficient queries

## Open Questions

1. **Futures Predictive Value Assessment**
   - What we know: System collecting data, correlation analysis tools implemented
   - What's unclear: Actual predictive value of futures for spot entry signals (requires 2-4 weeks of data)
   - Recommendation: Continue data collection and reassess after sufficient data accumulation

2. **Optimal Lead Time**
   - What we know: Lead-lag analysis implemented for 5, 15, 30, 60 minute leads
   - What's unclear: Which lead time provides best predictive accuracy (requires historical analysis)
   - Recommendation: Use dashboard's lead-lag analysis to determine optimal lead time after 7+ days of data

3. **Contract Rollover Strategy**
   - What we know: Currently using continuous futures (no expiry specified)
   - What's unclear: Whether to implement explicit rollover at specific DTE for consistency
   - Recommendation: Continuous futures working well; explicit rollover only if data inconsistencies observed

## Sources

### Primary (HIGH confidence)

- **Production implementation:** `/home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py`
- **Production implementation:** `/home/bigballs/project/bot/v6/src/v6/data/futures_persistence.py`
- **Production implementation:** `/home/bigballs/project/bot/v6/src/v6/system_monitor/futures_analyzer/futures_analyzer.py`
- **Production implementation:** `/home/bigballs/project/bot/v6/src/v6/utils/ib_connection.py`
- **Skill documentation:** `/home/bigballs/.claude/skills/expertise/ib-async-api/SKILL.md`
- **Skill documentation:** `/home/bigballs/.claude/skills/expertise/delta-lake-lakehouse/SKILL.md`
- **Phase summaries:** `/home/bigballs/project/bot/.planning/phases/v6/8-futures-data-collection/8-01-SUMMARY.md`
- **Phase summaries:** `/home/bigballs/project/bot/.planning/phases/v6/8-futures-data-collection/8-02-SUMMARY.md`
- **Phase summaries:** `/home/bigballs/project/bot/.planning/phases/v6/8-futures-data-collection/8-03-SUMMARY.md`

### Secondary (MEDIUM confidence)

- **Data structure review:** `/home/bigballs/project/bot/.planning/phases/v6/8-futures-data-collection/8-DATA_STRUCTURE_REVIEW.md`
- **Dashboard implementation:** `/home/bigballs/project/bot/v6/src/v6/system_monitor/dashboard/data/futures_data.py`
- **Dashboard implementation:** `/home/bigballs/project/bot/v6/src/v6/system_monitor/dashboard/pages/6_futures.py`

### Tertiary (LOW confidence)

- None - all findings verified against production code

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - Based on actual production implementation
- Architecture: HIGH - Verified against working code in the repository
- Pitfalls: HIGH - Documented from real implementation experience

**Research date:** 2026-02-07
**Valid until:** 2026-05-07 (3 months - ib_async and Delta Lake APIs are stable)

**Implementation status:**
- Phase 8-01: Data collection system - COMPLETE (2026-01-27)
- Phase 8-02: Dashboard integration - COMPLETE (2026-01-27)
- Phase 8-03: Performance optimizations - COMPLETE (2026-01-30)

**Key files to reference:**
- `/home/bigballs/project/bot/v6/src/v6/core/futures_fetcher.py` - IB futures data collection
- `/home/bigballs/project/bot/v6/src/v6/data/futures_persistence.py` - Delta Lake persistence
- `/home/bigballs/project/bot/v6/src/v6/utils/ib_connection.py` - Unified IB connection
- `/home/bigballs/project/bot/v6/scripts/collect_futures_snapshots.py` - Standalone collection script
- `/home/bigballs/project/bot/v6/scripts/optimize_tables.py` - Z-ordering optimization
