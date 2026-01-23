#!/usr/bin/env python3
"""
Simple script to fix strategy status based on open legs.
Updates strategy_executions table to OPEN when legs are OPEN.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import polars as pl
import deltalake as dl
from v5.config.constants import DELTA_TABLES

# Load data
print("Loading data...")
dt_exec = dl.DeltaTable(str(DELTA_TABLES["strategy_executions"]))
executions_df = pl.from_pandas(dt_exec.to_pandas())

dt_legs = dl.DeltaTable(str(DELTA_TABLES["option_legs"]))
legs_df = pl.from_pandas(dt_legs.to_pandas())

# Find strategies with OPEN legs
strategies_with_open_legs = legs_df.filter(
    pl.col("status") == "OPEN"
)["strategy_execution_id"].unique().to_list()

print(f"Found {len(strategies_with_open_legs)} strategies with OPEN legs")

# Update executions to OPEN
updated_df = executions_df.with_columns(
    pl.when(pl.col("id").is_in(strategies_with_open_legs))
    .then(pl.lit("OPEN"))
    .otherwise(pl.col("status"))
    .alias("status")
)

# Show changes
changes = executions_df.filter(
    pl.col("id").is_in(strategies_with_open_legs) &
    (pl.col("status") == "CLOSED")
)

print(f"\nUpdating {len(changes)} strategies:")
for strat in changes.iter_rows(named=True):
    print(f"  ID {strat['id']}: {strat['symbol']} {strat['strategy_type']} CLOSED → OPEN")

# Write back to Delta Lake
print("\nWriting to Delta Lake...")
dl.write_deltalake(
    str(DELTA_TABLES["strategy_executions"]),
    updated_df.to_pandas(),
    mode="overwrite"
)

print("✅ Done!")
