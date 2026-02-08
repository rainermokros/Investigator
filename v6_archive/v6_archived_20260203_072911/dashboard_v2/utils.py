from datetime import date
import polars as pl
from typing import Any

def sort_strategies(df: pl.DataFrame) -> pl.DataFrame:
    """Sort strategies by symbol (A-Z) and then DTE (Ascending)."""
    if df.is_empty():
        return df
        
    # We need to extract DTE from legs or expiration date
    # If expiration is in the metadata, we can use it directly
    # Otherwise we might need to pre-process the dataframe to include a dte column
    
    # Placeholder for sorting logic
    # In a real scenario, we'd ensure 'symbol' and 'expiration' exist
    # For now, let's assume we'll add a 'dte' column during data loading
    
    sort_cols = []
    if "symbol" in df.columns:
        sort_cols.append("symbol")
    if "dte" in df.columns:
        sort_cols.append("dte")
        
    if sort_cols:
        return df.sort(sort_cols)
    return df

def format_currency(value: float) -> str:
    """Format float as currency string."""
    return f"${value:,.2f}"

def format_greek(value: float, decimals: int = 2) -> str:
    """Format greek value with specified decimals and color wrapper."""
    color = "#4ade80" if value > 0 else "#f87171" if value < 0 else "#cbd5e1"
    return f"<span style='color: {color}; font-weight: bold;'>{value:.{decimals}f}</span>"

def get_dte(expiration_str: str) -> int:
    """Calculate Days to Expiration from string (YYYY-MM-DD or YYYYMMDD)."""
    try:
        if "-" in expiration_str:
            exp_date = date.fromisoformat(expiration_str)
        else:
            exp_date = date(int(expiration_str[:4]), int(expiration_str[4:6]), int(expiration_str[6:8]))
        return (exp_date - date.today()).days
    except:
        return 999
