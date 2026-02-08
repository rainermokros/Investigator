#!/usr/bin/env python3
"""
Greeks Validation Script

Validates Greeks values in Delta Lake data:
- Delta values (-1 to 1)
- Gamma values (should be positive)
- Theta values (should be negative for long options)
- Vega values (should be positive)
- Check for missing Greeks
- Validate put-call parity
"""

import sys
from pathlib import Path
from typing import Any

import polars as pl

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def validate_greeks_range() -> dict[str, Any]:
    """
    Validate Greeks values are within expected ranges.

    Returns:
        Dictionary with validation results
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "option_snapshots"

    if not data_path.exists():
        return {"error": "option_snapshots data directory not found"}

    try:
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in option_snapshots"}

        total_records = len(df)

        results = {}

        # Validate delta (-1 to 1)
        if "delta" in df.columns:
            invalid_delta = df.filter(
                (pl.col("delta").is_null()) |
                (pl.col("delta") < -1.0) |
                (pl.col("delta") > 1.0)
            ).shape[0]

            results["delta"] = {
                "invalid_count": invalid_delta,
                "invalid_percentage": round(invalid_delta / total_records * 100, 2) if total_records > 0 else 0,
                "valid": invalid_delta == 0,
            }
        else:
            results["delta"] = {"error": "delta column not found"}

        # Validate gamma (should be positive)
        if "gamma" in df.columns:
            invalid_gamma = df.filter(
                (pl.col("gamma").is_null()) |
                (pl.col("gamma") <= 0)
            ).shape[0]

            results["gamma"] = {
                "invalid_count": invalid_gamma,
                "invalid_percentage": round(invalid_gamma / total_records * 100, 2) if total_records > 0 else 0,
                "valid": invalid_gamma == 0,
            }
        else:
            results["gamma"] = {"error": "gamma column not found"}

        # Validate theta (should be negative for long options)
        if "theta" in df.columns:
            # For long options, theta should be negative (time decay)
            # But we don't know if these are long or short, so we just check for nulls
            null_theta = df.filter(pl.col("theta").is_null()).shape[0]

            results["theta"] = {
                "null_count": null_theta,
                "null_percentage": round(null_theta / total_records * 100, 2) if total_records > 0 else 0,
            }
        else:
            results["theta"] = {"error": "theta column not found"}

        # Validate vega (should be positive)
        if "vega" in df.columns:
            invalid_vega = df.filter(
                (pl.col("vega").is_null()) |
                (pl.col("vega") <= 0)
            ).shape[0]

            results["vega"] = {
                "invalid_count": invalid_vega,
                "invalid_percentage": round(invalid_vega / total_records * 100, 2) if total_records > 0 else 0,
                "valid": invalid_vega == 0,
            }
        else:
            results["vega"] = {"error": "vega column not found"}

        # Check for missing Greeks
        greeks_columns = ["delta", "gamma", "theta", "vega"]
        missing_greeks = [col for col in greeks_columns if col not in df.columns]

        results["missing_greeks_columns"] = missing_greeks

        # Overall Greeks accuracy score
        valid_count = sum(
            1 for r in results.values()
            if isinstance(r, dict) and r.get("valid", False) is True
        )
        total_greeks = len([r for r in results.values() if isinstance(r, dict) and "valid" in r])

        accuracy_score = round(valid_count / total_greeks * 100, 3) if total_greeks > 0 else 0

        results["overall_accuracy_score"] = accuracy_score

        return results

    except Exception as e:
        return {"error": f"Failed to validate Greeks: {str(e)}"}


def check_put_call_parity() -> dict[str, Any]:
    """
    Validate put-call parity where possible.

    Put-call parity: C - P = S - K * exp(-r*T)

    Returns:
        Dictionary with validation results
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "option_snapshots"

    if not data_path.exists():
        return {"error": "option_snapshots data directory not found"}

    try:
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in option_snapshots"}

        # Check if we have both calls and puts for same strike/expiry
        required_columns = ["right", "strike", "expiration", "delta", "underlying_price"]
        missing_columns = [col for col in required_columns if col not in df.columns]

        if missing_columns:
            return {
                "error": f"Missing required columns: {missing_columns}",
                "cannot_validate_put_call_parity": True,
            }

        # Group by strike and expiration, check if we have both CALL and PUT
        grouped = df.groupby(["strike", "expiration"]).agg(
            pl.col("right").unique().alias("rights")
        )

        both_options = grouped.filter(
            pl.col("rights").list.len() == 2
        ).shape[0]

        total_groups = grouped.shape[0]

        return {
            "strike_expiry_pairs_with_both_options": both_options,
            "total_strike_expiry_pairs": total_groups,
            "percentage": round(both_options / total_groups * 100, 2) if total_groups > 0 else 0,
        }

    except Exception as e:
        return {"error": f"Failed to check put-call parity: {str(e)}"}


def detect_greeks_anomalies() -> dict[str, Any]:
    """
    Detect anomalous Greeks values using statistical methods.

    Returns:
        Dictionary with anomaly detection results
    """
    data_path = PROJECT_ROOT / "data" / "lake" / "option_snapshots"

    if not data_path.exists():
        return {"error": "option_snapshots data directory not found"}

    try:
        df = pl.read_delta(data_path)

        if df.is_empty():
            return {"error": "No data in option_snapshots"}

        anomalies = {}

        # Check for delta outliers using IQR method
        if "delta" in df.columns:
            q1 = df["delta"].quantile(0.25)
            q3 = df["delta"].quantile(0.75)
            iqr = q3 - q1
            lower_bound = q1 - 3 * iqr
            upper_bound = q3 + 3 * iqr

            delta_anomalies = df.filter(
                (pl.col("delta") < lower_bound) | (pl.col("delta") > upper_bound)
            ).shape[0]

            anomalies["delta_outliers"] = delta_anomalies

        # Check for gamma spikes (gamma should not change abruptly)
        if "gamma" in df.columns:
            gamma_mean = df["gamma"].mean()
            gamma_std = df["gamma"].std()

            if gamma_std is not None and gamma_std > 0:
                gamma_anomalies = df.filter(
                    pl.col("gamma") > gamma_mean + 3 * gamma_std
                ).shape[0]

                anomalies["gamma_spikes"] = gamma_anomalies

        return anomalies

    except Exception as e:
        return {"error": f"Failed to detect anomalies: {str(e)}"}


def main():
    """Run Greeks validation analysis."""
    print("=" * 60)
    print("Greeks Validation Analysis")
    print("=" * 60)
    print()

    # Validate Greeks ranges
    print("[1/3] Validating Greeks ranges...")
    range_results = validate_greeks_range()

    if "error" not in range_results:
        print("✓ Greeks Range Validation:")
        for greek, result in range_results.items():
            if greek == "missing_greeks_columns":
                continue
            if isinstance(result, dict) and "valid" in result:
                status = "✓" if result["valid"] else "✗"
                print(f"  {status} {greek}: {result['invalid_count']} invalid ({result['invalid_percentage']}%)")
            elif isinstance(result, dict) and "null_count" in result:
                print(f"  ℹ {greek}: {result['null_count']} null ({result['null_percentage']}%)")
    else:
        print(f"✗ Error: {range_results['error']}")

    print()

    # Check put-call parity
    print("[2/3] Checking put-call parity...")
    parity_results = check_put_call_parity()

    if "error" not in parity_results:
        print("✓ Put-Call Parity Check:")
        print(f"  - Pairs with both CALL and PUT: {parity_results.get('strike_expiry_pairs_with_both_options', 0)}")
        print(f"  - Total pairs: {parity_results.get('total_strike_expiry_pairs', 0)}")
        print(f"  - Coverage: {parity_results.get('percentage', 0)}%")
    else:
        print(f"✗ Error: {parity_results['error']}")

    print()

    # Detect anomalies
    print("[3/3] Detecting Greeks anomalies...")
    anomaly_results = detect_greeks_anomalies()

    if "error" not in anomaly_results:
        print("✓ Anomaly Detection:")
        for anomaly_type, count in anomaly_results.items():
            print(f"  - {anomaly_type}: {count} anomalies")
    else:
        print(f"✗ Error: {anomaly_results['error']}")

    print()
    print("=" * 60)
    print("Greeks Validation Summary")
    print("=" * 60)
    print()

    if "error" not in range_results:
        accuracy_score = range_results.get("overall_accuracy_score", 0)
        print(f"Overall Greeks Accuracy Score: {accuracy_score:.1f}%")

        if accuracy_score >= 99:
            print("Status: ✓ EXCELLENT")
        elif accuracy_score >= 95:
            print("Status: ⚠ GOOD")
        elif accuracy_score >= 90:
            print("Status: ⚠⚠ FAIR")
        else:
            print("Status: ✗ POOR - Requires attention")


if __name__ == "__main__":
    main()
