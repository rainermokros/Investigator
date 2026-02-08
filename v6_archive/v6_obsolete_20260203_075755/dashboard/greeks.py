"""
Position Greeks Loading Functions

Loads Greeks from option_snapshots Delta Lake table.
Uses newest entry for each leg and sums up position Greeks.
"""

from datetime import datetime
from typing import Any

import polars as pl
from deltalake import DeltaTable
import streamlit as st


@st.cache_data(ttl=5)  # Cache for 5 seconds (Greeks change frequently)
def get_position_greeks(legs: list[dict], symbol: str) -> dict[str, float]:
    """
    Get total Greeks for a position by summing leg Greeks.
    
    Uses the newest entry from option_snapshots for each leg.
    Matches legs by (symbol, right, strike, expiry).
    
    Args:
        legs: List of leg dictionaries with keys:
            - right (PUT/CALL)
            - strike (float)
            - expiration (date or str)
            - quantity (int)
            - action (BUY/SELL)
        symbol: Underlying symbol (e.g., "IWM")
    
    Returns:
        Dictionary with total position Greeks:
        - delta: Net position delta
        - gamma: Net position gamma
        - theta: Net position theta (per day)
        - vega: Net position vega (per 1% vol change)
    
    Note:
        - BUY legs add to Greeks
        - SELL legs subtract from Greeks
        - Multiply by quantity and 100 for contract multiplier
        - Cached for 5 seconds for near-real-time updates
    """
    try:
        # Check if table exists
        table_path = "data/lake/option_snapshots"
        if not DeltaTable.is_deltatable(table_path):
            return {
                "delta": 0.0,
                "gamma": 0.0,
                "theta": 0.0,
                "vega": 0.0,
            }
        
        # Read option snapshots
        dt = DeltaTable(table_path)
        df = pl.from_pandas(dt.to_pandas())
        
        # Filter by symbol
        df = df.filter(pl.col("symbol") == symbol)
        
        if df.is_empty():
            return {
                "delta": 0.0,
                "gamma": 0.0,
                "theta": 0.0,
                "vega": 0.0,
            }
        
        # Get newest entry for each unique (strike, right, expiry)
        # Group by leg identifier and get latest timestamp
        leg_greeks = {}
        
        for leg in legs:
            # Match leg by (right, strike, expiry)
            right = leg.get('right', '').upper()
            strike = leg.get('strike', 0)
            expiry = leg.get('expiration')

            # Map right: "PUT" → "P", "CALL" → "C"
            right_map = {"PUT": "P", "CALL": "C", "put": "p", "call": "c"}
            right_mapped = right_map.get(right, right)

            # Format expiry for matching
            # option_snapshots has expiry as "20260320" (YYYYMMDD)
            from datetime import date
            if isinstance(expiry, date):
                expiry_str = expiry.strftime('%Y%m%d')
            elif isinstance(expiry, str) and '-' in expiry:
                # Convert "2026-03-20" to "20260320"
                expiry_str = expiry.replace('-', '')
            else:
                expiry_str = str(expiry)

            # Filter for this leg
            leg_df = df.filter(
                (pl.col("right") == right_mapped) &
                (pl.col("strike") == strike) &
                (pl.col("expiry") == expiry_str)
            )
            
            if not leg_df.is_empty():
                # Get newest entry (use named=True to get dict-like row)
                newest = leg_df.sort("timestamp", descending=True).row(0, named=True)
                
                # Get Greeks and quantity
                quantity = leg.get('quantity', 1)
                action = leg.get('action', '').upper()
                
                # Calculate Greek contribution (BUY adds, SELL subtracts)
                # Greeks are stored as per-share values in option_snapshots
                # Multiply by quantity for the contract, but keep in per-share range
                multiplier = quantity  # Just multiply by contract count

                if action == 'BUY':
                    delta_contrib = newest['delta'] * multiplier
                    gamma_contrib = newest['gamma'] * multiplier
                    theta_contrib = newest['theta'] * multiplier
                    vega_contrib = newest['vega'] * multiplier
                else:  # SELL
                    delta_contrib = -newest['delta'] * multiplier
                    gamma_contrib = -newest['gamma'] * multiplier
                    theta_contrib = -newest['theta'] * multiplier
                    vega_contrib = -newest['vega'] * multiplier
                
                leg_greeks[f"{right}_{strike}"] = {
                    'delta': delta_contrib,
                    'gamma': gamma_contrib,
                    'theta': theta_contrib,
                    'vega': vega_contrib,
                }
        
        # Sum up all leg Greeks (position-level Greeks)
        total_greeks = {
            'delta': sum(g['delta'] for g in leg_greeks.values()),
            'gamma': sum(g['gamma'] for g in leg_greeks.values()),
            'theta': sum(g['theta'] for g in leg_greeks.values()),
            'vega': sum(g['vega'] for g in leg_greeks.values()),
        }

        # Get number of Iron Condors (quantity) to normalize
        # Each Iron Condor has 4 legs with same quantity
        # We want Greeks per Iron Condor, not per contract
        if legs:
            first_leg_quantity = abs(legs[0].get('quantity', 1))
            num_iron_condors = first_leg_quantity
        else:
            num_iron_condors = 1

        # Return Greeks per Iron Condor
        if num_iron_condors > 0:
            display_greeks = {
                'delta': total_greeks['delta'] / num_iron_condors,
                'gamma': total_greeks['gamma'] / num_iron_condors,
                'theta': total_greeks['theta'] / num_iron_condors,
                'vega': total_greeks['vega'] / num_iron_condors,
            }
        else:
            display_greeks = total_greeks

        return display_greeks
        
    except Exception as e:
        # Log error for debugging
        import traceback
        print(f"❌ ERROR in get_position_greeks: {e}")
        print(f"   Symbol: {symbol}")
        print(f"   Legs: {len(legs) if legs else 0}")
        traceback.print_exc()
        # Return zeros on error
        return {
            "delta": 0.0,
            "gamma": 0.0,
            "theta": 0.0,
            "vega": 0.0,
        }
