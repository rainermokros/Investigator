#!/usr/bin/env python3
"""
Simple IB Connection Test - Non-Interactive

Tests IB Gateway connection and basic functionality.
Run this to verify your IB paper trading setup is working.
"""

import sys
from datetime import datetime

try:
    from ib_async import IB, Stock
except ImportError:
    print("Installing ib_async...")
    import subprocess
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'ib_async'])
    from ib_async import IB, Stock


def test_ib_connection(port=4002):
    """Test IB Gateway connection."""
    print("="*70)
    print("IB GATEWAY CONNECTION TEST")
    print("="*70)

    ib = IB()

    try:
        print(f"\n1. Connecting to port {port}...")
        ib.connect('127.0.0.1', port, clientId=999, timeout=10)
        print(f"   ✅ Connected!")

        print(f"\n2. Checking account...")
        accounts = ib.managedAccounts()
        print(f"   ✅ Account: {list(accounts)}")

        print(f"\n3. Fetching QQQ price...")
        qqq = Stock('QQQ', 'SMART', 'USD')
        ib.qualifyContracts(qqq)

        [ticker] = ib.reqTickers(qqq)

        print(f"   ✅ QQQ Price: ${ticker.marketPrice():.2f}")
        print(f"      Bid: ${ticker.bid:.2f}")
        print(f"      Ask: ${ticker.ask:.2f}")

        print(f"\n{'='*70}")
        print("SUCCESS! All core systems working:")
        print("  ✓ IB Gateway connected")
        print("  ✓ Account accessible")
        print("  ✓ QQQ price fetching working")
        print(f"{'='*70}")

        print(f"\nCurrent QQQ Price: ${ticker.marketPrice():.2f}")
        print(f"Ready for paper trading!")

        return True

    except Exception as e:
        print(f"\n❌ Error: {e}")
        print(f"\nTroubleshooting:")
        print(f"  1. IB Gateway running? Check icon in system tray")
        print(f"  2. Port 4002 enabled? Configure in IB Gateway")
        print(f"  3. Paper trading mode? Should be 'Paper Trading'")
        print(f"  4. API enabled? Check Configure > API > Settings")
        return False

    finally:
        if ib.isConnected():
            ib.disconnect()
            print(f"\n✅ Disconnected")


if __name__ == '__main__':
    success = test_ib_connection(port=4002)
    sys.exit(0 if success else 1)
