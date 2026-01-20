# 🔒 CRITICAL: BAG Orders & Safe Rolling Defense

**Purpose:** Prevent **naked positions** when rolling Iron Condors or spreads.

**Risk:** Without BAG orders, rolling can leave you with **unlimited risk** naked calls or puts.

---

## ⚠️ The Danger of Improper Rolling

### Scenario: Rolling Iron Condor Call Side

**Current Position:**
```
Iron Condor on IWM @ $265
- PUT Spread: $240/$235 (far OTM, profitable)
- CALL Spread: $275/$280 (threatened)
```

**❌ DANGEROUS: Sequential Orders**

```
Step 1: Close CALL Spread (SELL to CLOSE)
├─ Order 1: BUY to CLOSE $275 CALL  ✓ Filled
├─ Order 2: SELL to CLOSE $280 CALL  ✗ FILLING...
└─ GAP: You now OWN the $275 CALL (naked!)
    → Unlimited risk if market spikes

Step 2: Open new CALL Spread
├─ Order 3: SELL $285 CALL
├─ Order 4: BUY $290 CALL
└─ But you were naked during the gap!
```

**During the gap between Step 1 and Step 2:**
- You own a naked $275 CALL
- If market explodes to $300, you lose **unlimited** amount
- Your $500 max risk becomes $5,000+ loss

---

## ✅ SAFE: BAG (Basket/Combo) Orders

### What is a BAG Order?

A **BAG order** (Basket/Combo) executes **multiple legs simultaneously**:
- **All legs fill together** OR
- **No legs fill at all**

**No gap = No naked position**

### BAG Order for Rolling

From IB API documentation, use **Combo Limit** or **Combo Market** orders:

```python
# IB API Combo Order Structure
order = Order()
order.Action = "BUY"  # NET action (can be BUY or SELL)
order.OrderType = "LMT"  # or "MKT"
order.TotalQuantity = 1

# Define combo legs
order.OrderComboLegs = [
    # Leg 1: Close old short call
    OrderComboLeg(
        Price = current_ask_price,
        ConId = old_short_call_conid,
        Ratio = 1,
        Side = "BUY"  # BUY to CLOSE
    ),
    # Leg 2: Close old long call
    OrderComboLeg(
        Price = current_bid_price,
        ConId = old_long_call_conid,
        Ratio = 1,
        Side = "SELL"  # SELL to CLOSE
    ),
    # Leg 3: Open new short call
    OrderComboLeg(
        Price = new_limit_price,
        ConId = new_short_call_conid,
        Ratio = 1,
        Side = "SELL"  # SELL to OPEN
    ),
    # Leg 4: Open new long call
    OrderComboLeg(
        Price = new_limit_price,
        ConId = new_long_call_conid,
        Ratio = 1,
        Side = "BUY"  # BUY to OPEN
    ),
]

# Smart combo routing
order.SmartComboRoutingParams = [
    TagValue("NonGuaranteed", "1")
]
```

**Key Point:** All 4 legs submit as ONE order. They either all fill or none fill.

---

## 📋 BAG Order Types

From IB API documentation:

### 1. **Combo Limit** (`LMT`)
```python
order.OrderType = "LMT"
order.LmtPrice = net_credit  # NET limit price for the combo
```
- Executes at net limit price or better
- Use when you want price control

### 2. **Combo Market** (`MKT`)
```python
order.OrderType = "MKT"
```
- Executes at current market
- Faster execution, less price control

### 3. **Combo Limit with Price per Leg**
```python
order.OrderType = "LMT"
order.OrderComboLegs = [
    OrderComboLeg(Price = 2.50, ConId = ..., Side = "BUY"),
    OrderComboLeg(Price = 3.00, ConId = ..., Side = "SELL"),
    OrderComboLeg(Price = 1.75, ConId = ..., Side = "SELL"),
    OrderComboLeg(Price = 2.25, ConId = ..., Side = "BUY"),
]
```
- Set limit price for EACH leg
- More control, more complex

### 4. **Relative Limit Combo** (`REL + LMT`)
```python
order.OrderType = "REL + LMT"
order.LmtPrice = max_loss
```
- Relative to NBBO (National Best Bid/Offer)
- Pegs to market prices

---

## 🛡️ Safe Rolling Implementation

### Approach 1: Close Entire Position, Rebuild (Safest)

```python
async def safe_roll_v1_close_and_rebuild(
    position: dict,
    new_strikes: dict,
    ib_conn
) -> dict:
    """
    Safest rolling approach:
    1. Close ENTIRE old position as BAG
    2. Open ENTIRE new position as BAG
    3. Never hold partial position

    Pros:
    - Never naked
    - Clean break between old/new
    - Easier to reason about

    Cons:
    - More commissions
    - Two round trips
    """
    from ib_async import Order, OrderComboLeg, TagValue

    # Step 1: Close entire old Iron Condor
    close_order = Order()
    close_order.Action = "BUY"  # NET: BUY to close credit spread
    close_order.OrderType = "MKT"
    close_order.TotalQuantity = 1

    close_order.OrderComboLegs = [
        OrderComboLeg(
            ConId = leg['conid'],
            Ratio = 1,
            Side = "BUY" if leg['action'] == "SELL" else "SELL"
        )
        for leg in position['legs']
    ]

    close_order.SmartComboRoutingParams = [
        TagValue("NonGuaranteed", "1")
    ]

    # Submit close order
    trade = await ib_conn.ib.placeOrder(
        position['legs'][0]['contract'],
        close_order
    )

    # Wait for fill
    await ib_conn.ib.waitOnUpdate()

    # Step 2: Open entire new Iron Condor
    new_order = Order()
    new_order.Action = "SELL"  # NET: SELL for credit
    new_order.OrderType = "LMT"
    new_order.LmtPrice = min_credit  # Minimum acceptable credit
    new_order.TotalQuantity = 1

    new_order.OrderComboLegs = [
        OrderComboLeg(
            ConId = new_leg['conid'],
            Ratio = 1,
            Side = new_leg['action']
        )
        for new_leg in new_legs
    ]

    new_order.SmartComboRoutingParams = [
        TagValue("NonGuaranteed", "1")
    ]

    # Submit new order
    trade = await ib_conn.ib.placeOrder(
        new_legs[0]['contract'],
        new_order
    )
```

### Approach 2: Roll One Side as 4-Leg BAG (Advanced)

```python
async def safe_roll_v2_one_side_bag(
    position: dict,
    roll_side: str,  # 'PUT' or 'CALL'
    new_strikes: dict,
    ib_conn
) -> dict:
    """
    Advanced rolling:
    Roll one side using 4-leg BAG order:
    - Close old short (side being rolled)
    - Close old long (side being rolled)
    - Open new short (side being rolled)
    - Open new long (side being rolled)

    Other side stays untouched.

    Pros:
    - Single transaction
    - Lower commissions
    - Maintains other side

    Cons:
    - More complex
    - Need to calculate correct net prices
    """
    from ib_async import Order, OrderComboLeg, TagValue

    if roll_side == 'CALL':
        # Identify CALL legs to roll
        old_short_call = next(l for l in position['legs']
                             if l['right'] == 'CALL' and l['action'] == 'SELL')
        old_long_call = next(l for l in position['legs']
                            if l['right'] == 'CALL' and l['action'] == 'BUY')

        # New CALL legs
        new_short_call = new_strikes['call_spread']['short']
        new_long_call = new_strikes['call_spread']['long']

        # Calculate NET credit/debit for roll
        # Close old spread: receive bid (credit if short ITM, debit if OTM)
        # Open new spread: pay ask (debit)
        close_credit = (old_short_call['bid'] - old_long_call['ask'])
        open_debit = (new_long_call['ask'] - new_short_call['bid'])
        net_debit = open_debit - close_credit

        roll_order = Order()
        roll_order.Action = "BUY" if net_debit > 0 else "SELL"
        roll_order.OrderType = "LMT"
        roll_order.LmtPrice = abs(net_debit) * 1.02  # 2% slippage buffer
        roll_order.TotalQuantity = 1

        roll_order.OrderComboLegs = [
            # Close old short CALL
            OrderComboLeg(
                ConId = old_short_call['conid'],
                Ratio = 1,
                Side = "BUY"  # BUY to CLOSE
            ),
            # Close old long CALL
            OrderComboLeg(
                ConId = old_long_call['conid'],
                Ratio = 1,
                Side = "SELL"  # SELL to CLOSE
            ),
            # Open new short CALL
            OrderComboLeg(
                ConId = new_short_call['conid'],
                Ratio = 1,
                Side = "SELL"
            ),
            # Open new long CALL
            OrderComboLeg(
                ConId = new_long_call['conid'],
                Ratio = 1,
                Side = "BUY"
            ),
        ]

    elif roll_side == 'PUT':
        # Similar for PUT side
        pass

    roll_order.SmartComboRoutingParams = [
        TagValue("NonGuaranteed", "1")
    ]

    # Submit roll order
    contract = old_short_call['contract']
    trade = await ib_conn.ib.placeOrder(contract, roll_order)

    return {
        'action': 'ROLL_BAG',
        'side': roll_side,
        'order_id': trade.orderId,
        'net_debit': net_debit,
        'legs': roll_order.OrderComboLegs
    }
```

---

## 🔍 Critical Validation

### Pre-Roll Checklist

Before ANY roll operation:

```python
def validate_roll_safety(
    position: dict,
    roll_plan: dict
) -> tuple[bool, str]:
    """
    Validate that roll won't create naked position.
    """
    legs_to_close = roll_plan['close_legs']
    legs_to_open = roll_plan['open_legs']

    # Check 1: Are we using BAG order?
    if not roll_plan.get('use_bag_order'):
        return False, "❌ CRITICAL: Must use BAG order to prevent naked position"

    # Check 2: Are all legs in single transaction?
    total_legs = len(legs_to_close) + len(legs_to_open)
    if roll_plan['num_transactions'] > 1:
        return False, f"❌ CRITICAL: {total_legs} legs in {roll_plan['num_transactions']} transactions = naked risk"

    # Check 3: Is net position defined?
    close_calls = sum(1 for l in legs_to_close if l['right'] == 'CALL' and l['action'] == 'SELL')
    open_calls = sum(1 for l in legs_to_open if l['right'] == 'CALL' and l['action'] == 'SELL')

    net_short_calls = close_calls - open_calls

    if net_short_calls < 0:
        return False, f"❌ CRITICAL: Net short calls = {net_short_calls} (will be naked!)"

    # Check 4: Same for puts
    close_puts = sum(1 for l in legs_to_close if l['right'] == 'PUT' and l['action'] == 'SELL')
    open_puts = sum(1 for l in legs_to_open if l['right'] == 'PUT' and l['action'] == 'SELL')

    net_short_puts = close_puts - open_puts

    if net_short_puts < 0:
        return False, f"❌ CRITICAL: Net short puts = {net_short_puts} (will be naked!)"

    return True, "✅ Roll is safe (uses BAG order, no naked exposure)"
```

---

## 🚫 NEVER DO THIS

### ❌ Dangerous Pattern: Separate Close/Open

```python
# DANGEROUS! Creates naked position
async def dangerous_roll(position, new_strikes):
    # Step 1: Close old spread
    for leg in old_spread:
        await close_leg(leg)

    # ⚠️ GAP: You're now naked if only some legs filled!

    # Step 2: Open new spread
    for leg in new_spread:
        await open_leg(leg)
```

**Why This Fails:**
1. Market moves between close and open
2. Partial fills on close orders
3. System latency
4. IB rejections
5. **Result:** Naked position = Unlimited risk

---

## ✅ ALWAYS DO THIS

### Safe Pattern: BAG Orders Only

```python
# SAFE: All legs in single transaction
async def safe_roll(position, new_strikes):
    from ib_async import Order, OrderComboLeg, TagValue

    roll_order = Order()
    roll_order.OrderType = "LMT"
    roll_order.TotalQuantity = 1

    # ALL legs in ONE order
    roll_order.OrderComboLegs = [
        # Legs to close
        *[OrderComboLeg(...) for leg in close_legs],
        # Legs to open
        *[OrderComboLeg(...) for leg in open_legs],
    ]

    roll_order.SmartComboRoutingParams = [
        TagValue("NonGuaranteed", "1")
    ]

    # Single transaction = No gap = No naked position
    trade = await ib.placeOrder(contract, roll_order)
```

---

## 📚 IB API Reference

From the IB API documentation retrieved:

### Combo Orders (BAG)

**Supported Products:** OPT, STK, FUT

**Key Attributes:**
- `order.OrderComboLegs` - List of combo legs
- `order.SmartComboRoutingParams` - Smart routing parameters
- Each leg has: `ConId`, `Ratio`, `Side`, `Price` (optional)

**Example:**
```python
order.OrderType = "LMT"
order.TotalQuantity = 1
order.LmtPrice = net_limit_price

order.OrderComboLegs = [
    OrderComboLeg(
        ConId = 12345678,
        Ratio = 1,
        Side = "BUY",
        Price = 2.50  # Optional: price per leg
    ),
    # ... more legs
]

order.SmartComboRoutingParams = [
    TagValue("NonGuaranteed", "1")
]
```

**Important:**
- All legs execute together or none execute
- No partial fills (all or nothing)
- No naked position risk

---

## ⚙️ Implementation for V4

### File: `v4/execution/safe_roller.py` (NEW)

```python
"""
Safe rolling using BAG orders to prevent naked positions.
"""

from typing import Dict, List, Any
from ib_async import Order, OrderComboLeg, TagValue


class SafeRoller:
    """
    Execute rolling defense using BAG orders only.

    CRITICAL: Never use sequential orders for rolling.
    Always use BAG (combo) orders to execute all legs simultaneously.
    """

    def __init__(self, config, logger):
        self.config = config
        self.logger = logger

    def validate_roll(self, position: Dict, roll_plan: Dict) -> tuple[bool, str]:
        """
        Validate roll won't create naked position.

        Returns:
            (is_safe, message)
        """
        # Must use BAG order
        if not roll_plan.get('use_bag_order'):
            return False, "CRITICAL: Must use BAG order"

        # All legs in single transaction
        if roll_plan['num_transactions'] > 1:
            return False, "CRITICAL: Multiple transactions = naked risk"

        # Validate net position
        legs = roll_plan['legs']

        net_calls = sum(
            (1 if l['action'] == 'SELL' else -1)
            for l in legs if l['right'] == 'CALL'
        )

        net_puts = sum(
            (1 if l['action'] == 'SELL' else -1)
            for l in legs if l['right'] == 'PUT'
        )

        # After roll, we must still have defined risk
        if net_calls < 0 or net_calls > 4:
            return False, f"CRITICAL: Net calls {net_calls} (invalid)"

        if net_puts < 0 or net_puts > 4:
            return False, f"CRITICAL: Net puts {net_puts} (invalid)"

        return True, "Roll is safe"

    async def roll_entire_position(
        self,
        position: Dict,
        new_strikes: Dict,
        ib_conn
    ) -> Dict:
        """
        Safest approach: Close entire old position, open entire new position.

        Uses two BAG orders, but never holds partial position.
        """
        # Step 1: Close old position as BAG
        close_order = Order()
        close_order.Action = "BUY"  # Net action
        close_order.OrderType = "MKT"
        close_order.TotalQuantity = 1

        close_order.OrderComboLegs = [
            OrderComboLeg(
                ConId = self._get_conid(leg),
                Ratio = 1,
                Side = "BUY" if leg['action'] == "SELL" else "SELL"
            )
            for leg in position['legs']
        ]

        close_order.SmartComboRoutingParams = [
            TagValue("NonGuaranteed", "1")
        ]

        # Submit close
        self.logger.info(f"Closing old position as BAG ({len(position['legs'])} legs)")
        close_trade = await ib_conn.ib.placeOrder(
            position['legs'][0]['contract'],
            close_order
        )

        # Wait for fill
        await ib_conn.ib.waitOnUpdate()

        # Step 2: Open new position as BAG
        new_order = Order()
        new_order.Action = "SELL"
        new_order.OrderType = "LMT"
        new_order.LmtPrice = new_strikes['min_credit']
        new_order.TotalQuantity = 1

        new_order.OrderComboLegs = [
            OrderComboLeg(
                ConId = self._get_conid(leg),
                Ratio = 1,
                Side = leg['action']
            )
            for leg in new_strikes['legs']
        ]

        new_order.SmartComboRoutingParams = [
            TagValue("NonGuaranteed", "1")
        ]

        # Submit new
        self.logger.info(f"Opening new position as BAG ({len(new_strikes['legs'])} legs)")
        new_trade = await ib_conn.ib.placeOrder(
            new_strikes['legs'][0]['contract'],
            new_order
        )

        return {
            'action': 'ROLL_POSITION',
            'close_order_id': close_trade.orderId,
            'new_order_id': new_trade.orderId,
            'safe': True  # Used BAG orders
        }
```

---

## 📌 Summary Rules

### Rolling Rules

1. ✅ **ALWAYS use BAG orders** for rolling (Combo/Market or Combo/Limit)
2. ✅ **ALL legs must be in ONE transaction**
3. ✅ **Validate net position** before roll (no naked shorts)
4. ✅ **Wait for complete fill** before next trade

### Never Do

1. ❌ Close old spread with separate orders
2. ❌ Open new spread with separate orders
3. ❌ Assume partial fills are acceptable
4. ❌ Roll during fast markets (higher fill risk)

### Phase 1 Recommendation

**For initial Phase 1 implementation:**

- **Skip rolling defense entirely**
- Focus on: Delta strikes + IV filter + 21 DTE exit
- Add rolling in Phase 2 (when you're comfortable with IB API)
- Use simple TP/SL exits for now

**Rolling is complex and dangerous.** Get Phase 1 working first, then add advanced features.

---

**Document Status:** Critical Safety Reference
**Version:** 1.0
**Last Updated:** 2026-01-15
