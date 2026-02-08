# Production Enhancements: Feature Integration Plan

**Created:** 2026-02-07
**Status:** Planning
**Related:** Phase 10 gap closure, Phase 11, Phase 12

## Overview

Seven production-ready enhancements proposed for the V6 Trading Bot. These features address execution reliability, autonomy, and operational visibility.

---

## Feature Details

### 1. Live IBKR Strike Verification ⭐ P0

**Description:** Before final order placement, verify "ATM Strike" and "Underlying Price" using live IBKR market data instead of Delta Lake snapshots.

**Benefit:** Eliminates "stale data" execution errors where strike prices have moved.

**Integration Point:** `src/v6/risk_manager/trading_workflows/entry.py`

**Implementation:**
```python
# In EntryWorkflow, before order submission:
async def verify_strike_freshness(self, symbol: str, strike: float) -> bool:
    """Verify strike price against live IBKR data."""
    live_price = await self.ib_conn.get_live_underlying_price(symbol)
    stored_price = self.delta_lake.get_latest_underlying(symbol)

    # If difference > 0.5%, data is stale
    if abs(live_price - stored_price) / stored_price > 0.005:
        logger.warning(f"Stale data detected for {symbol}: live={live_price}, stored={stored_price}")
        return False
    return True
```

**Files to Modify:**
- `src/v6/risk_manager/trading_workflows/entry.py` - Add verification step
- `src/v6/utils/ib_connection.py` - Add `get_live_underlying_price()` method

**Testing:**
- Simulate stale data scenario
- Verify order rejection when data is >0.5% stale
- Verify order proceeds when data is fresh

---

### 2. Unified Scheduler Integration ⭐ P0

**Description:** Officially integrate `execute_best_strategies.py` into the UnifiedScheduler via Delta Lake config table.

**Benefit:** Enables truly autonomous trading - no manual script execution.

**Integration Point:** `src/v6/system_monitor/scheduler/scheduler.py`

**Implementation:**
```python
# Add to scheduler_config table in Delta Lake:
{
    "job_id": "execute_best_strategies",
    "script_path": "scripts/execute_best_strategies.py",
    "schedule": "cron:0 10 * * 1-5",  # 10:00 AM, weekdays
    "enabled": True,
    "requires": ["strategy_analysis_complete"],
    "params": {
        "dry_run": False,
        "max_positions": 5
    }
}
```

**Files to Create:**
- `src/v6/system_monitor/data/scheduler_jobs.py` - Scheduler job CRUD operations

**Files to Modify:**
- `src/v6/system_monitor/scheduler/scheduler.py` - Read jobs from Delta Lake
- `scripts/execute_best_strategies.py` - Add job completion marker

**Testing:**
- Verify job appears in scheduler UI
- Verify execution at scheduled time
- Verify dependency checking (strategy_analysis_complete)

---

### 3. Dynamic Client ID Management 🟡 P1

**Description:** Implement central registry or environment-based Client ID allocation to prevent connection conflicts.

**Benefit:** Eliminates "Client ID already in use" errors when multiple components connect.

**Integration Point:** `src/v6/utils/ib_connection.py`

**Implementation:**
```python
# Client ID registry in Delta Lake or SQLite:
class ClientIDRegistry:
    """Allocate and track IBKR Client IDs."""

    def __init__(self, registry_path: str = "data/client_ids.json"):
        self.registry_path = registry_path
        self.lock = asyncio.Lock()

    async def allocate_client_id(self, component: str) -> int:
        """Allocate a unique Client ID for component."""
        async with self.lock:
            registry = self._load_registry()
            allocated = set(registry.values())

            # Find available ID (start from base + 100)
            base_id = 100  # Leave 1-99 for manual connections
            for client_id in range(base_id, base_id + 1000):
                if client_id not in allocated:
                    registry[component] = client_id
                    self._save_registry(registry)
                    return client_id

            raise RuntimeError("No available Client IDs")

    def release_client_id(self, component: str):
        """Release a Client ID when component shuts down."""
        registry = self._load_registry()
        if component in registry:
            del registry[component]
            self._save_registry(registry)
```

**Files to Create:**
- `src/v6/utils/client_id_registry.py` - Client ID allocation logic

**Files to Modify:**
- `src/v6/utils/ib_connection.py` - Use ClientIDRegistry

**Environment Variables:**
```bash
# .env
CLIENT_ID_REGISTRY_PATH="data/client_ids.json"
CLIENT_ID_BASE=100
```

---

### 4. Real-Time Opportunity Scanner 🟢 P2

**Description:** Background scanner that looks for "Score > 80" opportunities across wider universe of liquid ETFs (instead of fixed symbols at fixed times).

**Benefit:** Discovers opportunities the fixed-time approach misses.

**Integration Point:** New component `src/v6/scanners/opportunity_scanner.py`

**Implementation:**
```python
class OpportunityScanner:
    """Continuous background scanner for high-score opportunities."""

    def __init__(self, score_threshold: float = 80.0):
        self.score_threshold = score_threshold
        self.universe = self._load_liquid_etf_universe()  # 70+ ETFs

    async def scan_universe(self) -> list[Opportunity]:
        """Scan all symbols for Score > 80 opportunities."""
        opportunities = []

        for symbol in self.universe:
            # Get latest ML prediction
            prediction = await self.get_latest_prediction(symbol)

            if prediction.score >= self.score_threshold:
                # Analyze best strategy for this symbol
                strategy = await self.analyze_best_strategy(symbol, prediction)
                opportunities.append(strategy)

        # Sort by score descending
        return sorted(opportunities, key=lambda x: x.score, reverse=True)

    async def run_continuous_scan(self, interval_seconds: int = 300):
        """Run scanner every 5 minutes during market hours."""
        while self.is_market_hours():
            opportunities = await self.scan_universe()

            if opportunities:
                logger.info(f"Found {len(opportunities)} Score > {self.score_threshold} opportunities")
                await self.notify_opportunities(opportunities)

            await asyncio.sleep(interval_seconds)
```

**Files to Create:**
- `src/v6/scanners/opportunity_scanner.py` - Scanner logic
- `src/v6/scanners/universe_loader.py` - Liquid ETF universe definition

**Delta Lake Table:**
```sql
CREATE TABLE opportunities_detected (
    timestamp TIMESTAMP,
    symbol STRING,
    score FLOAT,
    strategy_type STRING,
    executed BOOLEAN DEFAULT FALSE
);
```

---

### 5. Automated Delta Hedging 🟡 P1

**Description:** Add Priority 1.5 rule that hedges delta-exposure of existing positions using shares or options, rather than just closing.

**Benefit:** Maintains positions while managing directional risk.

**Integration Point:** `src/v6/strategy_builder/decision_engine/engine.py`

**Implementation:**
```python
# Add to DecisionEngine priorities:
class Priority_1_5_DeltaHedge(DecisionRule):
    """Hedge delta exposure instead of closing position."""

    priority = 1.5

    def evaluate(self, position: Position) -> Decision:
        current_delta = position.greeks.delta
        delta_threshold = 10  # Configurable

        if abs(current_delta) > delta_threshold:
            # Calculate hedge quantity
            hedge_qty = self.calculate_hedge_quantity(position)

            # Create hedge order
            if current_delta > 0:
                # Delta positive -> hedge with short shares or long puts
                hedge_order = self.create_short_share_hedge(position, hedge_qty)
            else:
                # Delta negative -> hedge with long shares or long calls
                hedge_order = self.create_long_share_hedge(position, hedge_qty)

            return Decision(
                action=Action.HEDGE,
                order=hedge_order,
                reason=f"Delta hedge: {current_delta:.2f} exceeds threshold {delta_threshold}"
            )

        return Decision(action=Action.HOLD)
```

**Files to Modify:**
- `src/v6/strategy_builder/decision_engine/engine.py` - Add Priority 1.5
- `src/v6/risk_manager/trading_workflows/hedging.py` - New hedging workflow

**Risk Controls:**
- Max hedge size = 50% of position notional
- Hedge only when liquid (check volume)
- Re-evaluate hedge every 15 minutes

---

### 6. Regime-Aware Position Sizing 🟡 P1

**Description:** Integrate EnhancedMarketRegimeDetector directly into EntryWorkflow to adjust position sizes (e.g., smaller size in "High Vol" regimes).

**Benefit:** Reduces risk during volatile market conditions.

**Integration Point:** `src/v6/risk_manager/trading_workflows/entry.py`

**Implementation:**
```python
# In EntryWorkflow, add regime-aware sizing:
class RegimeAwarePositionSizer:
    """Adjust position size based on market regime."""

    SIZE_MULTIPLIERS = {
        "Low Volatility": 1.0,      # Full size
        "Normal": 1.0,               # Full size
        "High Volatility": 0.5,      # Half size
        "Crash": 0.25,               # Quarter size
        "Bullish Trend": 1.0,        # Full size
        "Bearish Trend": 0.75,       # Reduced size
    }

    def __init__(self, regime_detector: EnhancedMarketRegimeDetector):
        self.regime_detector = regime_detector

    async def adjust_position_size(
        self,
        base_quantity: int,
        symbol: str
    ) -> int:
        """Adjust base quantity based on current regime."""
        regime = await self.regime_detector.detect_regime(symbol)

        multiplier = self.SIZE_MULTIPLIERS.get(regime.label, 1.0)
        adjusted_quantity = int(base_quantity * multiplier)

        logger.info(
            f"Regime-aware sizing: {symbol} {regime.label} "
            f"base={base_quantity} adjusted={adjusted_quantity} "
            f"multiplier={multiplier}"
        )

        return adjusted_quantity
```

**Files to Modify:**
- `src/v6/risk_manager/trading_workflows/entry.py` - Add regime-aware sizer
- `src/v6/strategy_builder/decision_engine/enhanced_market_regime.py` - May need enhancements

**Configuration:**
```yaml
# config/regime_sizing.yaml
regime_size_multipliers:
  low_volatility: 1.0
  normal: 1.0
  high_volatility: 0.5
  crash: 0.25
  bullish_trend: 1.0
  bearish_trend: 0.75
  transition: 0.75
```

---

### 7. Consolidated Health Dashboard 🟢 P2

**Description:** Expand Streamlit dashboard to show "Traffic Light" system for all components (Collector, Scheduler, Sync, Execution).

**Benefit:** Single pane of glass for system health.

**Integration Point:** `src/v6/system_monitor/dashboard/app.py`

**Implementation:**
```python
# Add to dashboard home page:
def render_system_health_traffic_light():
    """Show traffic light status for all components."""

    # Component health status
    components = {
        "Collector": get_collector_health(),
        "Scheduler": get_scheduler_health(),
        "Position Sync": get_sync_health(),
        "Execution Engine": get_execution_health(),
        "IB Connection": get_ib_connection_health(),
        "Delta Lake": get_delta_lake_health(),
    }

    # Render as traffic lights
    cols = st.columns(len(components))
    for col, (name, health) in zip(cols, components.items()):
        with col:
            if health.status == "healthy":
                st.markdown("🟢")
            elif health.status == "degraded":
                st.markdown("🟡")
            else:
                st.markdown("🔴")

            st.caption(name)
            if health.last_seen:
                delta = datetime.now() - health.last_seen
                st.caption(f"{delta.seconds}s ago")

            # Show error if any
            if health.error:
                st.error(health.error)
```

**Files to Create:**
- `src/v6/system_monitor/dashboard/components/traffic_light.py` - Traffic light component

**Files to Modify:**
- `src/v6/system_monitor/dashboard/app.py` - Add health to overview

**Health Check Endpoints:**
```python
# Each component exposes health status:
async def health_check() -> dict:
    return {
        "status": "healthy",  # healthy, degraded, down
        "last_seen": datetime.now(),
        "error": None,
        "metrics": {
            "cpu_percent": psutil.cpu_percent(),
            "memory_mb": psutil.virtual_memory().used / 1024 / 1024,
        }
    }
```

---

## Phase Integration Plan

### Phase 10 Gap Closure (Immediate)
- Feature 7: Health Dashboard - Add traffic light to existing dashboard

### Phase 11: Production Readiness (Next Phase)
**Goal:** Production-ready autonomous trading with verification and safety

**Plans:**
1. **11-01: Live IBKR Strike Verification** (Feature 1)
   - Verify ATM strike and underlying price before order submission
   - Reject orders when data is stale (>0.5% difference)
   - Fallback: refresh from IBKR and retry

2. **11-02: Unified Scheduler Integration** (Feature 2)
   - Integrate execute_best_strategies.py into UnifiedScheduler
   - Delta Lake config table for job management
   - Dependency checking (strategy_analysis_complete)

3. **11-03: Dynamic Client ID Management** (Feature 3)
   - Client ID registry with allocation/release
   - Environment-based configuration
   - Conflict prevention

4. **11-04: Regime-Aware Position Sizing** (Feature 6)
   - Integrate EnhancedMarketRegimeDetector into EntryWorkflow
   - Size multipliers per regime
   - Configuration-driven multipliers

### Phase 12: Advanced Automation (Future)
**Goal:** Enhanced opportunity discovery and risk management

**Plans:**
1. **12-01: Real-Time Opportunity Scanner** (Feature 4)
   - Background scanner for Score > 80 opportunities
   - Expanded universe of liquid ETFs
   - Continuous scanning during market hours

2. **12-02: Automated Delta Hedging** (Feature 5)
   - Priority 1.5 decision rule
   - Hedge delta exposure instead of closing
   - Re-evaluate every 15 minutes

---

## Implementation Order

**Immediate (can start now):**
1. Feature 3: Dynamic Client ID Management (low risk, high value)
2. Feature 6: Regime-Aware Position Sizing (low risk, builds on existing)
3. Feature 7: Health Dashboard (low risk, high visibility)

**After Phase 10 complete:**
4. Feature 1: Live IBKR Strike Verification (critical for production)
5. Feature 2: Unified Scheduler Integration (enables autonomy)

**Future (Phase 12):**
6. Feature 4: Real-Time Opportunity Scanner (complex, requires scanning infrastructure)
7. Feature 5: Automated Delta Hedging (requires careful risk controls)

---

## Notes

- **Risk Levels:**
  - 🔴 P0: Production safety/blocker
  - 🟡 P1: Important enhancement
  - 🟢 P2: Nice to have

- **Complexity:**
  - Low: Straightforward integration
  - Medium: Requires new components
  - High: Architectural changes

- All features build on existing V6 architecture
- No new scripts that bypass existing infrastructure
- All integration goes through proper EntryWorkflow/Scheduler paths
