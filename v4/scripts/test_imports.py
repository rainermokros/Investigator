#!/usr/bin/env python3
"""Test imports to find where it hangs."""

print("1. Starting...")

import sys
sys.path.insert(0, '.')

print("2. Path inserted...")

try:
    print("3. Loading config...")
    from v4.config import Config
    print("4. Config loaded")
    config = Config()
    print(f"5. Config created: port={config.ib.port}")
except Exception as e:
    print(f"ERROR loading config: {e}")
    import traceback
    traceback.print_exc()

print("6. Done!")
