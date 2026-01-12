#!/usr/bin/env python3
"""
V4 Import Validation Test

Verifies that all V4 modules can be imported without errors.
This test validates the project structure is valid.

Usage:
    python3 v4/tests/test_imports.py
"""

import sys
from pathlib import Path


def test_module_imports():
    """Test that all V4 modules can be imported."""
    print("\n" + "="*70)
    print("V4 Import Validation Test")
    print("="*70 + "\n")

    # Add parent of v4 to path (so we can import v4.*)
    v4_root = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(v4_root))

    results = []
    errors = []

    # Test each module
    modules = [
        # Config
        ("v4.config", "Configuration module"),
        ("v4.config.loader", "Config loader"),
        ("v4.config.constants", "Constants"),

        # Utils
        ("v4.utils", "Utilities module"),
        ("v4.utils.errors", "Custom exceptions"),
        ("v4.utils.logging_setup", "Logging configuration"),
        ("v4.utils.validators", "Input validators"),
        ("v4.utils.calculations", "Mathematical calculations"),
        ("v4.utils.formatters", "Data formatters"),

        # Data
        ("v4.data", "Data module"),
        ("v4.data.market_data", "Market data handler"),
        ("v4.data.option_chain", "Option chain manager"),
        ("v4.data.portfolio", "Position tracker"),
        ("v4.data.storage", "Database storage"),

        # Models
        ("v4.models", "Models module"),
        ("v4.models.model_manager", "Model manager"),
        ("v4.models.feature_manager", "Feature manager"),
        ("v4.models.model_health_monitor", "Model health monitor"),

        # Risk
        ("v4.risk", "Risk module"),
        ("v4.risk.correlation_manager", "Correlation manager"),
        ("v4.risk.greeks_monitor", "Greeks monitor"),
        ("v4.risk.assignment_risk", "Assignment risk"),
        ("v4.risk.position_sizing", "Position sizing"),
        ("v4.risk.trailing_stop", "Trailing stop"),

        # Strategies
        ("v4.strategies", "Strategies module"),
        ("v4.strategies.base_strategy", "Base strategy"),
        ("v4.strategies.wheel_strategy", "Wheel strategy"),
        ("v4.strategies.binary_prediction_strategy", "Binary prediction strategy"),
        ("v4.strategies.cluster_strategy", "Cluster strategy"),
        ("v4.strategies.strategy_factory", "Strategy factory"),

        # Execution
        ("v4.execution", "Execution module"),
        ("v4.execution.ib_connection", "IB connection manager"),
        ("v4.execution.order_manager", "Order manager"),
        ("v4.execution.risk_manager", "Risk manager"),
        ("v4.execution.executor", "Trade executor"),

        # Validation
        ("v4.validation", "Validation module"),
        ("v4.validation.backtester", "Backtester"),
        ("v4.validation.walk_forward", "Walk-forward validator"),
        ("v4.validation.threshold_optimizer", "Threshold optimizer"),
        ("v4.validation.paper_validator", "Paper validator"),

        # Dashboard
        ("v4.dashboard", "Dashboard module"),
        ("v4.dashboard.dashboard", "Dashboard"),
    ]

    # Test imports
    total = len(modules)
    passed = 0
    failed = 0

    for module_name, description in modules:
        try:
            __import__(module_name)
            print(f"✓ {module_name:<50} {description}")
            passed += 1
            results.append((module_name, True, None))
        except ImportError as e:
            error_msg = f"ImportError: {str(e)[:60]}"
            print(f"✗ {module_name:<50} {error_msg}")
            failed += 1
            results.append((module_name, False, str(e)))
            errors.append((module_name, str(e)))
        except Exception as e:
            error_msg = f"Error: {str(e)[:60]}"
            print(f"✗ {module_name:<50} {error_msg}")
            failed += 1
            results.append((module_name, False, str(e)))
            errors.append((module_name, str(e)))

    # Summary
    print("\n" + "="*70)
    print("Import Test Summary")
    print("="*70)
    print(f"\nTotal modules: {total}")
    print(f"Passed: {passed} ✓")
    print(f"Failed: {failed} ✗")
    print(f"Success rate: {(passed/total*100):.1f}%")

    # Detailed errors
    if errors:
        print("\n" + "="*70)
        print("Failed Imports (Details)")
        print("="*70 + "\n")

        for module_name, error in errors:
            print(f"{module_name}:")
            print(f"  {error}\n")

    # Overall result
    if failed == 0:
        print("\n" + "="*70)
        print("✓ All imports successful!")
        print("="*70)
        print("\nV4 directory structure is valid.")
        print("Ready for implementation.")
        print("\n" + "="*70 + "\n")
        return True
    else:
        print("\n" + "="*70)
        print("✗ Some imports failed")
        print("="*70)
        print("\nThis is expected during initial structure setup.")
        print("The modules will be implemented in phases.")
        print("\nSee REFACTOR_PLAN.md for implementation order.")
        print("\n" + "="*70 + "\n")
        return False


def test_directory_structure():
    """Test that V4 directory structure exists."""
    print("\n" + "="*70)
    print("Directory Structure Validation")
    print("="*70 + "\n")

    v4_root = Path(__file__).parent.parent

    required_dirs = [
        "strategies",
        "execution",
        "data",
        "models",
        "risk",
        "validation",
        "config",
        "utils",
        "dashboard",
        "tests",
        "scripts",
    ]

    all_exist = True

    for dir_name in required_dirs:
        dir_path = v4_root / dir_name
        init_file = dir_path / "__init__.py"

        if dir_path.exists():
            if init_file.exists():
                print(f"✓ {dir_name}/__init__.py exists")
            else:
                print(f"✗ {dir_name}/ exists but missing __init__.py")
                all_exist = False
        else:
            print(f"✗ {dir_name}/ directory missing")
            all_exist = False

    print("\n" + "="*70)
    if all_exist:
        print("✓ Directory structure valid")
    else:
        print("✗ Some directories missing")
    print("="*70 + "\n")

    return all_exist


def main():
    """Run all validation tests."""
    # Test directory structure first
    structure_valid = test_directory_structure()

    # Test imports
    imports_valid = test_module_imports()

    # Overall result
    if structure_valid:
        if imports_valid:
            print("✓ V4 structure is ready for implementation!")
            return 0
        else:
            print("ℹ️  V4 structure created, modules not yet implemented")
            print("   This is expected - see REFACTOR_PLAN.md")
            return 0
    else:
        print("✗ V4 directory structure incomplete")
        print("   Please create required directories")
        return 1


if __name__ == '__main__':
    sys.exit(main())
