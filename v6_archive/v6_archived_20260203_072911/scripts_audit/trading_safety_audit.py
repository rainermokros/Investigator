#!/usr/bin/env python3
"""
Trading Safety Audit Script

Reviews trading safety mechanisms:
- Order validation
- Position limits
- Dry run mode enforcement
- Risk management
"""

import ast
import re
import sys
from pathlib import Path
from typing import Any

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def analyze_file_for_safety(file_path: Path) -> dict[str, Any]:
    """
    Analyze a Python file for trading safety patterns.

    Args:
        file_path: Path to Python file

    Returns:
        Dictionary with safety analysis results
    """
    if not file_path.exists():
        return {"error": f"File not found: {file_path}"}

    try:
        with open(file_path, "r") as f:
            source = f.read()

        tree = ast.parse(source)

        results = {
            "has_order_validation": False,
            "has_position_limit_checks": False,
            "has_dry_run_checks": False,
            "has_symbol_whitelist": False,
            "has_dte_validation": False,
            "safety_patterns_found": [],
            "concerns_found": [],
        }

        # Check for safety patterns
        safety_patterns = [
            ("order_validation", r"validate.*order|order.*validation|check.*order"),
            ("position_limits", r"max.*position|position.*limit|check.*position"),
            ("dry_run", r"dry[_-]?run|is_paper|paper.*trading"),
            ("symbol_whitelist", r"allowed.*symbol|symbol.*whitelist|whitelist.*symbol"),
            ("dte_validation", r"dte.*validation|validate.*dte|check.*dte"),
        ]

        for pattern_name, pattern in safety_patterns:
            if re.search(pattern, source, re.IGNORECASE):
                results["safety_patterns_found"].append(pattern_name)

                if pattern_name == "order_validation":
                    results["has_order_validation"] = True
                elif pattern_name == "position_limits":
                    results["has_position_limit_checks"] = True
                elif pattern_name == "dry_run":
                    results["has_dry_run_checks"] = True
                elif pattern_name == "symbol_whitelist":
                    results["has_symbol_whitelist"] = True
                elif pattern_name == "dte_validation":
                    results["has_dte_validation"] = True

        # Check for concerning patterns
        concern_patterns = [
            ("force_live", r"force.*live|live.*force|dry_run.*=.*False"),
            ("bypass_validation", r"bypass.*validation|skip.*check"),
            ("unvalidated_order", r"place.*order(?!.*validate)"),
        ]

        for concern_name, pattern in concern_patterns:
            if re.search(pattern, source, re.IGNORECASE):
                results["concerns_found"].append(concern_name)

        return results

    except Exception as e:
        return {"error": f"Failed to analyze file: {str(e)}"}


def audit_execution_engine() -> dict[str, Any]:
    """Audit execution engine for safety."""
    engine_path = PROJECT_ROOT / "src" / "v6" / "execution" / "engine.py"
    return analyze_file_for_safety(engine_path)


def audit_strategy_builders() -> dict[str, Any]:
    """Audit strategy builders for safety."""
    builders_path = PROJECT_ROOT / "src" / "v6" / "strategies" / "builders.py"
    return analyze_file_for_safety(builders_path)


def audit_entry_workflow() -> dict[str, Any]:
    """Audit entry workflow for safety."""
    entry_path = PROJECT_ROOT / "src" / "v6" / "workflows" / "entry.py"
    return analyze_file_for_safety(entry_path)


def audit_portfolio_limits() -> dict[str, Any]:
    """Audit portfolio limits configuration."""
    limits_path = PROJECT_ROOT / "src" / "v6" / "risk" / "portfolio_limits.py"
    return analyze_file_for_safety(limits_path)


def check_config_safety() -> dict[str, Any]:
    """Check configuration files for safety settings."""
    results = {
        "production_config": {},
        "paper_config": {},
    }

    # Check production config
    prod_config_path = PROJECT_ROOT / "src" / "v6" / "config" / "production_config.py"
    if prod_config_path.exists():
        try:
            with open(prod_config_path, "r") as f:
                source = f.read()

            # Check dry_run default
            dry_run_match = re.search(r"dry_run\s*[:=]\s*(True|False)", source)
            if dry_run_match:
                results["production_config"]["dry_run_default"] = dry_run_match.group(1)
                results["production_config"]["safe_default"] = dry_run_match.group(1) == "True"

            # Check for IB credentials hardcoded
            if re.search(r"(ib_)?password\s*[:=]\s*['\"][^'\"]+['\"]", source):
                results["production_config"]["has_hardcoded_password"] = True

        except Exception as e:
            results["production_config"]["error"] = str(e)

    # Check paper config
    paper_config_path = PROJECT_ROOT / "src" / "v6" / "config" / "paper_config.py"
    if paper_config_path.exists():
        try:
            with open(paper_config_path, "r") as f:
                source = f.read()

            # Check dry_run is enforced
            dry_run_match = re.search(r"dry_run\s*[:=]\s*True", source)
            results["paper_config"]["dry_run_enforced"] = dry_run_match is not None

            # Check for position limits
            max_positions_match = re.search(r"max_positions\s*[:=]\s*(\d+)", source)
            if max_positions_match:
                results["paper_config"]["max_positions"] = int(max_positions_match.group(1))

            # Check for symbol whitelist
            if re.search(r"allowed.*symbol|symbol.*whitelist", source, re.IGNORECASE):
                results["paper_config"]["has_symbol_whitelist"] = True

        except Exception as e:
            results["paper_config"]["error"] = str(e)

    return results


def calculate_safety_score() -> dict[str, Any]:
    """Calculate overall trading safety score."""
    scores = {
        "execution_engine": audit_execution_engine(),
        "strategy_builders": audit_strategy_builders(),
        "entry_workflow": audit_entry_workflow(),
        "portfolio_limits": audit_portfolio_limits(),
        "config_safety": check_config_safety(),
    }

    # Calculate score based on safety checks found
    total_checks = 0
    passed_checks = 0

    for component, result in scores.items():
        if isinstance(result, dict) and "error" not in result:
            if component == "config_safety":
                # Different scoring for config
                if result.get("production_config", {}).get("safe_default"):
                    passed_checks += 1
                if result.get("paper_config", {}).get("dry_run_enforced"):
                    passed_checks += 1
                if result.get("paper_config", {}).get("has_symbol_whitelist"):
                    passed_checks += 1
                total_checks += 3
            else:
                # Check for safety patterns
                safety_patterns = result.get("safety_patterns_found", [])
                concerns = result.get("concerns_found", [])

                passed_checks += len(safety_patterns)
                total_checks += len(safety_patterns) + len(concerns)

    safety_score = round(passed_checks / total_checks * 100, 2) if total_checks > 0 else 0

    return {
        "safety_score": safety_score,
        "total_checks": total_checks,
        "passed_checks": passed_checks,
        "component_scores": scores,
    }


def main():
    """Run trading safety audit."""
    print("=" * 60)
    print("Trading Safety Audit")
    print("=" * 60)
    print()

    # Audit components
    print("[1/5] Auditing execution engine...")
    engine_results = audit_execution_engine()
    print(f"✓ Complete: {engine_results.get('safety_patterns_found', [])}")
    print()

    print("[2/5] Auditing strategy builders...")
    builders_results = audit_strategy_builders()
    print(f"✓ Complete: {builders_results.get('safety_patterns_found', [])}")
    print()

    print("[3/5] Auditing entry workflow...")
    entry_results = audit_entry_workflow()
    print(f"✓ Complete: {entry_results.get('safety_patterns_found', [])}")
    print()

    print("[4/5] Auditing portfolio limits...")
    limits_results = audit_portfolio_limits()
    print(f"✓ Complete: {limits_results.get('safety_patterns_found', [])}")
    print()

    print("[5/5] Checking config safety...")
    config_results = check_config_safety()
    print(f"✓ Complete: Production safe default={config_results.get('production_config', {}).get('safe_default')}")
    print()

    # Calculate overall score
    print("=" * 60)
    print("Trading Safety Summary")
    print("=" * 60)
    print()

    score_results = calculate_safety_score()
    safety_score = score_results["safety_score"]

    print(f"Overall Trading Safety Score: {safety_score:.1f}%")
    print(f"Passed Checks: {score_results['passed_checks']}/{score_results['total_checks']}")
    print()

    if safety_score >= 90:
        print("Status: ✓ EXCELLENT - Strong safety mechanisms in place")
    elif safety_score >= 75:
        print("Status: ⚠ GOOD - Most safety checks present")
    elif safety_score >= 60:
        print("Status: ⚠⚠ FAIR - Some safety gaps identified")
    else:
        print("Status: ✗ POOR - Significant safety concerns")


if __name__ == "__main__":
    main()
