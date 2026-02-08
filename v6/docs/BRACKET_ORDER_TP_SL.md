# Bracket Order TP/SL Documentation

## Overview

Bracket orders handle **entry-time** stop loss (SL) and take profit (TP) configuration for all strategies. These are set once when a position is entered and managed automatically via OCA (One-Cancels-All) linkage.

## Key Features

- **Entry-Time Configuration**: SL and TP are set once when entering a position
- **OCA Linkage**: When SL fills, TP auto-cancels. When TP fills, SL auto-cancels.
- **Max SL Enforcement**: SL cannot exceed 1.5× net premium (user requirement)
- **Total Spread Monitoring**: SL/TP trigger on total spread price, not individual legs
- **No Risk Manager Involvement**: Once set, bracket orders run autonomously

## Configuration

### Stop Loss (SL)

```yaml
stop_loss_ratio: 1.5  # 1.5× net premium (user requirement)
```

- **Trigger**: Total spread UPL ≤ -150% (loss exceeds 1.5× net premium)
- **Order Type**: STOP order
- **Time in Force**: GTC (Good Till Cancelled)
- **Priority**: 2 (Hard Stop Loss)

### Take Profit (TP)

```yaml
take_profit_ratio: 0.8  # 80% of net premium
```

- **Trigger**: Total spread UPL ≥ 80% (profit target)
- **Order Type**: LIMIT order
- **Time in Force**: GTC (Good Till Cancelled)
- **Priority**: 3 (Hard Take Profit)

### Strategy-Specific Defaults

| Strategy | SL Calculation | TP Calculation |
|----------|---------------|----------------|
| Iron Condor | wing_width | net_premium × 0.5 |
| Credit Spread | spread_width | net_premium × 0.8 |
| Debit Spread | net_premium | spread_width - net_premium |
| Wheel | roll_threshold × 100 | net_premium × 0.5 |

## OCA Group Linkage

All bracket orders use OCA (One-Cancels-All) groups:

```python
oca_group = f"BRACKET_{bracket_id}"
```

**Behavior:**
- When SL fills → TP automatically cancelled
- When TP fills → SL automatically cancelled
- When entry cancelled → Both SL and TP cancelled

## Usage

### Via BracketOrderManager

```python
from v6.system_monitor.execution_engine.bracket_order_manager import BracketOrderManager

bracket_manager = BracketOrderManager(ib_conn)

# Create bracket with SL/TP
bracket_id = await bracket_manager.create_bracket(
    entry_order=entry_order,
    stop_loss_price=net_premium * 1.5,  # Max SL
    take_profit_price=net_premium * 0.8,  # TP target
    max_sl_ratio=1.5,
)
```

### Via Strategy Entry

```python
# For Iron Condors
bracket_id = await bracket_manager.create_strategy_bracket(
    strategy=iron_condor,
    max_sl_ratio=1.5,
)
```

## Risk Manager Separation

**Managed by Bracket Orders (Entry-Time):**
- Hard Stop Loss (1.5× net premium)
- Hard Take Profit (80% net premium)

**Managed by Risk Manager (Runtime):**
- Catastrophe Exit (market crash, IV spike)
- IV Crush / Delta (IV drop >30% + profit >20%)
- Time-Based Roll (21-25 DTE)
- Final Assignment Safety (DTE ≤20)

## Important Notes

1. **No Partial Peeling**: Bracket orders close the entire position, not individual legs
2. **Atomic Execution**: SL/TP fill as complete orders, maintaining spread integrity
3. **No Trailing Stop**: Fixed TP at 80% (removed dynamic trailing stop per Spread Integrity plan)
4. **No Regime Awareness**: Same TP regardless of volatility regime (simplified from v5)
5. **Order Validation**: SL exceeding 1.5× net premium will raise `ValueError`

## Files

- Implementation: `src/v6/system_monitor/execution_engine/bracket_order_manager.py`
- Tests: `tests/execution/test_bracket_order_manager.py`
