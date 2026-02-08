#!/usr/bin/env python3
"""
Launch V3 Real-Time Dashboard

Compact, graphic dashboard with true real-time Delta Lake data.
No caching - direct reads on every refresh.

Usage:
    python scripts/run_dashboard_v3.py
    python scripts/run_dashboard_v3.py --port 8502
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Launch V6 Real-Time Trading Dashboard"
    )

    parser.add_argument(
        "--port",
        type=int,
        default=8502,
        help="Port for Streamlit server (default: 8502 - different from old dashboard)"
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode"
    )

    return parser.parse_args()


def main():
    """Launch the V3 dashboard."""
    args = parse_args()

    # Get project root
    project_root = Path(__file__).parent.parent
    app_path = project_root / "src" / "v6" / "dashboard" / "app_v3.py"

    if not app_path.exists():
        print(f"Error: Dashboard not found at {app_path}")
        sys.exit(1)

    # Build command
    cmd = [
        "streamlit",
        "run",
        str(app_path),
        "--server.port", str(args.port),
        "--server.headless", "true",
    ]

    # Set environment
    env = os.environ.copy()
    env["PYTHONPATH"] = str(project_root) + ":" + env.get("PYTHONPATH", "")

    print("=" * 70)
    print("⚡ V6 REAL-TIME TRADING DASHBOARD V3")
    print("=" * 70)
    print(f"Port: {args.port}")
    print(f"URL: http://localhost:{args.port}")
    print(f"Auto-refresh: 5 seconds")
    print(f"Data: REAL-TIME from Delta Lake (No Cache)")
    print("=" * 70)
    print("Press Ctrl+C to stop")
    print()

    try:
        subprocess.run(" ".join(cmd), shell=True, env=env)
    except KeyboardInterrupt:
        print("\nDashboard stopped")


if __name__ == "__main__":
    main()
