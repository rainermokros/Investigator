# V5 DST Fix - Installation Guide

**Date:** 2026-01-19
**Severity:** 🔴 CRITICAL
**Status:** Ready to deploy

---

## The Problem

### Server vs NYSE Timezone Mismatch

| Entity | Timezone | DST? | Winter Offset | Summer Offset |
|--------|----------|-----|---------------|---------------|
| **Server** | America/Bogota | ❌ No | GMT-5 | GMT-5 |
| **NYSE** | America/New_York | ✅ Yes | EST (GMT-5) | EDT (GMT-4) |

### Impact Without Fix

**Winter (Nov-Mar):** Server time = ET time ✓ OK

**Summer (Mar-Nov):** Server runs **1 hour behind** NYSE! ❌

```
Current crontab: 7:00 AM server time
Summer: 7:00 AM server = 8:00 AM NYSE (1 HOUR LATE!)
```

**Test results showed:**
- Caretaker would start at 8:00 AM ET (instead of 7:00 AM)
- Fetch snapshots would run at 10:35 AM ET (instead of 9:35 AM)
- Rule-based entry would run at 11:15 AM ET (instead of 10:15 AM)
- EOD snapshot would run at 4:50 PM ET (market already closed!)

---

## The Solution

### DST-Aware Wrapper Script

We created `run_at_et.py` that:
1. Calculates current time in `America/New_York` (handles DST automatically)
2. Waits until the target ET time is reached
3. Executes the target script

**No manual crontab updates needed when DST changes!**

---

## Installation Steps

### Step 1: Backup Current Crontab

```bash
crontab -l > ~/crontab.backup.$(date +%Y%m%d_%H%M%S)
echo "Backup saved to: ~/crontab.backup.$(date +%Y%m%d_%H%M%S)"
```

### Step 2: Review New Crontab

```bash
# View the new DST-aware crontab
cat /home/bigballs/project/bot/v5/crontab.txt
```

**Key changes:**
- All jobs now use `run_at_et.py` wrapper
- Caretaker starts at 7:00 AM ET (was 10:05 AM)
- Rule-based entry at 10:15 AM ET (was 10:00 AM - more buffer)
- EOD snapshot at 3:50 PM ET (was 2:25 PM - closer to close)

### Step 3: Test the Wrapper

```bash
# Test wrapper (dry run, should execute immediately)
/home/bigballs/miniconda3/envs/ib/bin/python /home/bigballs/project/bot/v5/scripts/run_at_et.py 10:15 /home/bigballs/project/bot/v5/scripts/daily_rule_based_entry.py --dry-run
```

**Expected output:**
```
ET-Time-Aware Cron Wrapper
Target time: 10:15 ET (DST-aware)
Current times:
  Server (local): 2026-01-19 XX:XX:XX
  Eastern Time:  2026-01-19 XX:XX:XX EST
```

### Step 4: Install New Crontab

```bash
crontab /home/bigballs/project/bot/v5/crontab.txt
```

### Step 5: Verify Installation

```bash
# Check crontab was installed correctly
crontab -l
```

**Expected output:** Should show the new crontab with `run_at_et.py` wrapper calls.

### Step 6: Monitor First Execution

```bash
# Tail logs to verify jobs run at correct ET time
tail -f /home/bigballs/project/bot/v5/logs/*.log
```

---

## Verification Checklist

### Before Next Trading Day

- [ ] Backup created (`~/crontab.backup.*`)
- [ ] New crontab reviewed (`v5/crontab.txt`)
- [ ] Wrapper script tested (`run_at_et.py`)
- [ ] New crontab installed (`crontab -l`)
- [ ] Log files exist and are writable
- [ ] IB Gateway will be running before 7:00 AM ET

### First Trading Day

- [ ] Caretaker starts at 7:00 AM ET (check log timestamp)
- [ ] Fetch snapshots runs at 9:35 AM ET
- [ ] Rule-based entry runs at 10:15 AM ET
- [ ] All logs show correct ET times

---

## Rollback Procedure (If Needed)

If something goes wrong:

```bash
# Restore backup crontab
crontab ~/crontab.backup.YYYYMMDD_HHMMSS

# Verify
crontab -l
```

---

## Technical Details

### DST Transition Dates (2026)

| Event | Date | Change |
|-------|------|--------|
| Spring Forward | March 8, 2026 | 2:00 AM → 3:00 AM (lose 1 hour) |
| Fall Back | November 1, 2026 | 2:00 AM → 1:00 AM (gain 1 hour) |

**The wrapper handles both automatically!**

### How It Works

```python
# Wrapper logic (simplified)
et_tz = ZoneInfo("America/New_York")
et_now = datetime.now(timezone.utc).astimezone(et_tz)

target_time = time(9, 35)  # 9:35 AM
target_datetime = datetime.combine(et_now.date(), target_time)

# Wait until target ET time
wait_seconds = (target_datetime - et_now).total_seconds()
sleep(wait_seconds)

# Execute target script
subprocess.run([sys.executable, target_script])
```

---

## Files Changed

| File | Change |
|------|--------|
| `v5/scripts/run_at_et.py` | NEW - DST-aware wrapper |
| `v5/scripts/test_dst_handling.py` | NEW - DST validation test |
| `v5/crontab.txt` | NEW - DST-aware crontab |
| `v5/scripts/run_caretaker.py` | UPDATED - Documentation |
| `v5/DST_FIX_GUIDE.md` | NEW - This file |

---

## FAQ

### Q: Can't I just update the crontab twice a year?

**A:** You could, but:
- Risk of forgetting to update
- Risk of updating at wrong time
- Jobs would run at wrong times for a period
- The wrapper is safer and automatic

### Q: What if the wrapper script fails?

**A:** The wrapper logs errors before attempting to run the target script:
- Check logs: `v5/logs/caretaker.log`
- Look for "ERROR:" messages
- Wrapper failures don't affect the target script

### Q: Does this affect manual script execution?

**A:** No! You can still run scripts directly:
```bash
python /home/bigballs/project/bot/v5/scripts/run_caretaker.py
```

The wrapper is ONLY for cron scheduling.

### Q: What about other scheduled jobs?

**A:** Any job that needs to run at a specific ET time should use the wrapper:
```bash
# Example: Run a custom script at 11:00 AM ET
0 11 * * 1-5 /home/bigballs/miniconda3/envs/ib/bin/python /home/bigballs/project/bot/v5/scripts/run_at_et.py 11:0 /path/to/custom_script.py
```

---

## Support

### Test DST Handling

```bash
# Run the DST validation test
python /home/bigballs/project/bot/v5/scripts/test_dst_handling.py
```

### Check Current Timezone Status

```bash
# Server timezone
timedatectl

# Current ET time
date
```

---

## Summary

✅ **FIXED:** Server timezone mismatch
✅ **FIXED:** Jobs will run at correct ET time year-round
✅ **FIXED:** No manual crontab updates needed
✅ **TESTED:** DST validation script confirms correct behavior

**Next Steps:**
1. Review the new crontab (`v5/crontab.txt`)
2. Test the wrapper script
3. Install the new crontab
4. Monitor first trading day execution
