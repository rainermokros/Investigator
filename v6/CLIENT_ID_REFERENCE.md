# V6 Trading System - Client ID Reference

**Last Updated:** 2026-02-07
**Purpose:** Track all V6 scripts using IB client IDs to prevent conflicts

## Registry Ranges

| Category | Range | Purpose |
|----------|-------|---------|
| health_monitoring | 999 | Health check script |
| unified_monitor | 9950 | Unified monitoring |
| position_sync | 9960 | Position synchronization |
| strategy_execution | 9971-9979 | Strategy execution scripts |
| data_collection | 9980-9994 | Data collection scripts |
| misc_scripts | 9995-9999 | Miscellaneous utilities |

## Complete Client ID Reference

| clientId | Script | Purpose | Uses Registry | Status |
|----------|--------|---------|---------------|--------|
| **999** | `health_check.py` | System health monitoring | No (hardcoded) | Active |
| **9950** | `unified_monitor.py` | Combined monitoring | No (hardcoded) | Active |
| **9960** | `sync_positions.py` | Position sync | Yes | Active |
| **9971** | `execute_best_strategies.py` | Proper execution | Yes | Active |
| **9972** | `execute_bracket_orders.py` | Bracket order execution | No (hardcoded) | Active |
| **9973** | `execute_iron_condors.py` | Iron Condor execution | No (hardcoded) | Legacy |
| **9974** | `execute_iron_condors_auto.py` | Auto Iron Condor execution | No (hardcoded) | Active |
| **9975** | `auto_strategy_builder_execute.py` | Auto strategy execution | No (hardcoded) | Active |
| **9980** | `collect_option_snapshots.py` | Option data collection | Yes | Active |
| **9981** | `backfill_option_snapshots.py` | Option backfill | Yes | Active |
| **9982** | `load_historical_data.py` | Historical data loader | No (hardcoded) | Active |
| **9995** | `simple_monitor.py` | Legacy position monitor | No (hardcoded) | Deprecated |
| **9996** | `verify_positions.py` | Position reconciliation | No (hardcoded) | Active |
| **9999** | `refresh_option_data.py` | Market data refresh | No (hardcoded) | Deprecated |

## Scripts Using ClientIDRegistry (Correct)

These scripts properly use `ClientIDRegistry` for dynamic ID allocation:

| Script | Client ID | Registry Entry |
|--------|-----------|----------------|
| `execute_best_strategies.py` | 9971 | Yes |
| `sync_positions.py` | 9960 | Yes |
| `collect_option_snapshots.py` | 9980 | Yes |
| `backfill_option_snapshots.py` | 9981 | Yes |

## Scripts with Hardcoded IDs (Need Update)

These scripts have hardcoded client IDs but should use ClientIDRegistry:

| Script | Hardcoded ID | Range | In Registry |
|--------|--------------|-------|-------------|
| `execute_bracket_orders.py` | 9972 | strategy_execution | Yes |
| `execute_iron_condors.py` | 9973 | strategy_execution | Yes |
| `execute_iron_condors_auto.py` | 9974 | strategy_execution | Yes |
| `auto_strategy_builder_execute.py` | 9975 | strategy_execution | Yes |
| `health_check.py` | 999 | health_monitoring | Yes |
| `unified_monitor.py` | 9950 | unified_monitor | Yes |
| `load_historical_data.py` | 9982 | data_collection | Yes |
| `simple_monitor.py` | 9995 | misc_scripts | No |
| `refresh_option_data.py` | 9999 | misc_scripts | No |
| `verify_positions.py` | 9996 | misc_scripts | No |

## Registry Assignments (Current)

```json
{
  "health_check": 999,
  "unified_monitor": 9950,
  "sync_positions": 9960,
  "execute_best_strategies": 9971,
  "execute_bracket_orders": 9972,
  "execute_iron_condors": 9973,
  "execute_iron_condors_auto": 9974,
  "auto_strategy_builder_execute": 9975,
  "collect_option_snapshots": 9980,
  "backfill_option_snapshots": 9981,
  "load_historical_data": 9982
}
```

## Migration Path for Hardcoded Scripts

To migrate a script with hardcoded client ID:

```python
# Before (hardcoded):
client_id = 9972
await ib.connectAsync(host='127.0.0.1', port=4002, clientId=client_id, timeout=10)

# After (using registry):
from v6.config.client_id_registry import ClientIDRegistry
registry = ClientIDRegistry()
client_id = registry.get_client_id("script_name")
await ib.connectAsync(host='127.0.0.1', port=4002, clientId=client_id, timeout=10)
```

## Available Client IDs

**Available ranges** (as of 2026-02-07):
- 9976-9979 (strategy_execution)
- 9983-9994 (data_collection)
- 9995, 9996, 9997, 9999 (misc_scripts)

## Troubleshooting

### "Client ID already in use" error
**Cause:** clientId already in use by another script
**Solution:** Check this table, ensure no other running script uses the same ID

### Finding next available clientId
1. Check this table for assigned IDs
2. Pick next unused number in appropriate range
3. Update registry file: `v6/config/client_ids.json`
4. Use in script with ClientIDRegistry
