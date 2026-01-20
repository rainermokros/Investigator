# V5 Project Rules → Skills Mapping

**Purpose:** Zero guesswork - know exactly which skill to use for each V5 rule

---

## Complete Mapping

| V5 Rule | Expertise Skill | Command | What It Does |
|---------|----------------|---------|--------------|
| **1. Python 3.11** | *(Language Requirement)* | - | All code uses Python 3.11 features |
| **2. Interactive Brokers** | `ib-data` | `/ib-data` | Fetch market data, option chains, historical bars |
| **3. ib_async** | `ib-async-api` | `/ib-async-api` | Connect to IB, manage connections, handle errors |
| **4. Delta Lake** | `delta-lake-lakehouse` | `/delta-lake-lakehouse` | Design storage, optimize queries, ACID transactions |
| **5. Fault Tolerance** | *Combo* | See below | Multiple skills working together |
| **6. Custom Collectors** | `ib-data` + `delta-lake-lakehouse` | Both | Define what data to collect and how to store it |

---

## Rule 5: Fault Tolerance (Combo)

Fault tolerance is achieved by **combining 3 skills**:

### 5a. Connection Reliability
**Skill:** `ib-async-api`
**Provides:**
- Auto-reconnection on disconnect
- Connection health monitoring
- Heartbeat management
- Error recovery

### 5b. Data Collection Reliability
**Skill:** `ib-data`
**Provides:**
- Retry logic with exponential backoff
- Rate limit handling (error 321, 162)
- Request queuing and throttling
- Data validation

### 5c. Storage Reliability
**Skill:** `delta-lake-lakehouse`
**Provides:**
- ACID transactions (atomic writes)
- Time travel (point-in-time recovery)
- Schema enforcement (data integrity)
- Idempotent writes (safe retries)

---

## How Skills Work Together

### Example 1: Collect Options Data

```
Step 1: /ib-async-api
→ Connect to IB Gateway
→ Handle connection errors
→ Monitor connection health

Step 2: /ib-data
→ Fetch option chains
→ Handle rate limits
→ Validate data quality

Step 3: /delta-lake-lakehouse
→ Design options table schema
→ Write data with ACID guarantees
→ Optimize for fast queries
```

### Example 2: Execute Orders

```
Step 1: /ib-async-api
→ Ensure connection is active
→ Handle disconnects during order

Step 2: /ib-order-manager
→ Place order transactionally
→ Monitor fill status
→ Handle order errors

Step 3: /delta-lake-lakehouse
→ Log order to Delta Lake
→ Time travel for audit trail
→ Recover from failures
```

---

## Quick Reference: When to Use Which Skill

### You Need to Connect to IB
```
/ib-async-api
```

### You Need to Fetch Market Data
```
/ib-data
```

### You Need to Store Data
```
/delta-lake-lakehouse
```

### You Need to Execute Orders
```
/ib-order-manager
```

### You Need to Calculate Greeks
```
/quant-options
```

### You Need Fault Tolerance
```
Use combination of:
- /ib-async-api (connection reliability)
- /ib-data (retry logic)
- /delta-lake-lakehouse (ACID, time travel)
```

---

## V5 Architecture with Skills

```
┌─────────────────────────────────────────────┐
│           V5 Trading Bot                    │
│         Python 3.11 (Rule 1)                │
└─────────────────────────────────────────────┘
                     │
        ┌────────────┼────────────┐
        │            │            │
┌───────▼──────┐ ┌──▼───────┐ ┌──▼────────────┐
│ ib-async-api │ │  ib-data │ │ delta-lake-   │
│  (Rule 3)    │ │ (Rule 2) │ │   lakehouse   │
│              │ │          │ │   (Rule 4)    │
│ Connection   │ │ Market   │ │ Storage       │
│ Management   │ │ Data     │ │ ACID/Time     │
│              │ │          │ │ Travel        │
└──────┬───────┘ └──┬───────┘ └──┬────────────┘
       │            │             │
       └────────────┼─────────────┘
                    │
         ┌──────────▼──────────┐
         │  Fault Tolerance    │
         │     (Rule 5)        │
         │  (All 3 skills)     │
         └─────────────────────┘
```

---

## Rule 6: Custom Collectors

**Definition:** Functions that define what to collect from IB

**Pattern:**
```python
# Custom collector function
async def collect_option_symbols(ib: IB, symbols: List[str]):
    """
    Custom collector for option chains.
    Uses: ib-data + delta-lake-lakehouse
    """
    # 1. Fetch data (ib-data skill)
    chains = await fetch_option_chains(ib, symbols)

    # 2. Store to Delta Lake (delta-lake skill)
    write_to_delta_lake(chains, table='option_chains')

    return chains
```

**Skills Involved:**
- **ib-data** - How to fetch
- **delta-lake-lakehouse** - How to store
- **ib-async-api** - Connection management

---

## Summary

✅ **All 6 V5 rules mapped to expertise skills**
✅ **Zero guesswork - know exactly which skill to use**
✅ **Skills work together for fault tolerance**
✅ **Custom collectors combine multiple skills**

**Next Step:** Start using these skills to build V5!

Ready to try using these skills?
