#!/usr/bin/env python3
"""Quick view of entry data database."""
import sqlite3
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from v4.config.loader import load_config

config = load_config()
db_path = Path(config.database.sentiment_db)
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("\n" + "="*100)
print("RECENT ENTRY DATA SNAPSHOTS")
print("="*100 + "\n")

cursor.execute('''
    SELECT timestamp, symbol, strategy_type, underlying_price, vix, hour, day_of_week
    FROM entry_snapshots
    ORDER BY timestamp DESC
    LIMIT 10
''')

print(f"{'Timestamp':<25} {'Symbol':<6} {'Strategy':<20} {'Price':>8} {'VIX':>8} {'Hour':>4} {'DOW':>4}")
print("-"*100)

for row in cursor.fetchall():
    timestamp, symbol, strategy, price, vix, hour, dow = row
    vix_str = f"{vix:.2f}" if vix else "N/A"
    print(f"{timestamp:<25} {symbol:<6} {strategy:<20} ${price:>7.2f} {vix_str:>8} {hour:>4d} {dow:>4d}")

conn.close()
print("\n" + "="*100 + "\n")
