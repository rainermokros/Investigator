#!/usr/bin/env python3
"""Diagnose IB connection issues."""
import sys
sys.path.insert(0, '.')

def check_config():
    """Check configuration."""
    from v4.config import Config
    config = Config()

    print("="*60)
    print("IB CONNECTION CONFIGURATION")
    print("="*60)
    print(f"IP: {config.IB_IP}")
    print(f"Port: {config.IB_PORT}")
    print(f"Client ID: {config.IB_CLIENT_ID}")
    print("="*60)
    print()

def test_import():
    """Test ib_async import."""
    try:
        import ib_async
        print("✓ ib_async imported successfully")
        print(f"  Version: {ib_async.__version__ if hasattr(ib_async, '__version__') else 'unknown'}")
        return True
    except ImportError as e:
        print(f"❌ Failed to import ib_async: {e}")
        return False

def test_sync_connection():
    """Test synchronous connection."""
    from ib_async import IB
    from v4.config import Config

    config = Config()
    ib = IB()

    print("Attempting to connect to TWS Gateway...")
    print(f"  {config.IB_IP}:{config.IB_PORT}")
    print()

    try:
        # Use connect with timeout
        import signal

        def timeout_handler(signum, frame):
            raise TimeoutError("Connection timed out after 10 seconds")

        signal.signal(signal.SIGALRM, timeout_handler)
        signal.alarm(10)  # 10 second timeout

        try:
            ib.connect(config.IB_IP, config.IB_PORT, clientId=config.IB_CLIENT_ID)
            signal.alarm(0)  # Cancel alarm

            print("✓ Connected to TWS Gateway!")
            print(f"  Connected: {ib.isConnected()}")
            print()

            # Disconnect
            ib.disconnect()
            print("✓ Disconnected")

            return True
        except TimeoutError as e:
            print(f"❌ {e}")
            print()
            print("This usually means:")
            print("  1. TWS Gateway is NOT running")
            print("  2. Port is wrong (should be 7497 for TWS, 4001 for Gateway)")
            print("  3. Firewall is blocking the connection")
            return False

    except Exception as e:
        signal.alarm(0)  # Cancel alarm
        print(f"❌ Connection failed: {e}")
        print()
        return False

def main():
    print("\nIB CONNECTION DIAGNOSTIC")
    print("="*60)
    print()

    # Check config
    check_config()

    # Test import
    print("Testing ib_async import...")
    if not test_import():
        return
    print()

    # Test connection
    print("Testing TWS Gateway connection...")
    print()
    print("IMPORTANT: Make sure TWS Gateway is running and API is enabled!")
    print()
    test_sync_connection()

    print()
    print("="*60)
    print("DIAGNOSTIC COMPLETE")
    print("="*60)

if __name__ == '__main__':
    main()
