#!/usr/bin/env python3
"""
Launch V5 Hybrid Dashboard

Combines:
- IB Gateway: Live positions, unrealized P&L
- Delta Lake: Greeks, historical P&L, strategy analytics

This is what IBKR is missing!
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Launch V5 Hybrid Dashboard")
    parser.add_argument("--port", type=int, default=8503, help="Port (default: 8503)")
    args = parser.parse_args()

    project_root = Path(__file__).parent.parent
    app_path = project_root / "src" / "v6" / "dashboard" / "app_v5_hybrid.py"

    cmd = [
        "streamlit", "run", str(app_path),
        "--server.port", str(args.port),
        "--server.headless", "true",
    ]

    env = os.environ.copy()
    env["PYTHONPATH"] = str(project_root) + ":" + env.get("PYTHONPATH", "")

    print("=" * 70)
    print("📐 V5 HYBRID DASHBOARD - Greeks & P&L")
    print("=" * 70)
    print(f"Port: {args.port}")
    print(f"URL: http://localhost:{args.port}")
    print()
    print("📊 DATA SOURCES:")
    print("  ✅ IB Gateway - Live positions, unrealized P&L")
    print("  ✅ Delta Lake - Greeks, historical P&L, strategy history")
    print()
    print("This is what IBKR is missing!")
    print("=" * 70)

    try:
        subprocess.run(" ".join(cmd), shell=True, env=env)
    except KeyboardInterrupt:
        print("\nDashboard stopped")


if __name__ == "__main__":
    main()
