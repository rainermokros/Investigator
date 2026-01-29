# Testing Patterns

**Analysis Date:** 2026-01-29

## Test Framework

**Runner:**
- pytest - Primary testing framework
- Config: `v4/pyproject.toml` (pytest section)

**Assertion Library:**
- pytest built-in `assert` statement
- Matchters: Standard assert with ==, !=, in, is_none, etc.

**Run Commands:**
```bash
pytest                          # Run all tests
pytest -v                       # Verbose output
pytest -v v4/tests/             # Test v4 only
pytest --markers               # Show available markers
pytest -m integration          # Run integration tests only
pytest -m "not slow"            # Exclude slow tests
```

## Test File Organization

**Location:**
- `v4/tests/` - Main test suite (co-located with source, not subdirs)
- `v4/dashboard/tests/` - Dashboard-specific tests
- No separate tests/ tree at project root

**Naming:**
- Unit tests: `test_*.py` (e.g., `test_iron_condor_strategy.py`)
- Integration: Same pattern, marked with `@pytest.mark.integration`
- No E2E tests detected

**Structure:**
```
v4/tests/
├── test_iron_condor_strategy.py
├── test_strategy_router.py
├── test_execute_ml_strategies.py
├── [more test files]

v4/dashboard/tests/
├── test_data_loader.py
├── test_pages.py
└── test_overview.py
```

## Test Structure

**Suite Organization:**
```python
import pytest
from v4.strategies.iron_condor import IronCondorStrategy

@pytest.fixture
def config():
    """Create test configuration."""
    return Config()

class TestIronCondorStrategy:
    def test_build_strategy(self, config):
        """Test strategy building."""
        # arrange
        # act
        # assert
```

**Patterns:**
- `@pytest.fixture` for shared setup
- `setup_method()` and `teardown_method()` for per-test setup
- Explicit arrange/act/assert comments in complex tests
- One assertion focus per test (but multiple asserts OK if related)

## Mocking

**Framework:**
- unittest.mock from standard library
- `@patch` decorator for mocking

**Patterns:**
```python
from unittest.mock import Mock, patch

@patch('v4.execution.ib_connection.IBConnection')
def test_with_mock_ib(mock_ib_conn):
    mock_ib_conn.return_value.connect.return_value = True
    # test code
```

**What to Mock:**
- IB API calls (`ib_async` connections)
- Database operations (SQLite)
- External services (Yahoo Finance API)
- Time/dates (use `freeze_time` or similar)

**What NOT to Mock:**
- Pure functions (calculations, validators)
- Internal business logic
- Utility functions

## Fixtures and Factories

**Test Data:**
```python
@pytest.fixture
def market_data():
    """Create mock market data."""
    return {
        'price': 450.0,
        'option_chain': {},
        'greeks': {}
    }
```

**Location:**
- Fixtures: Define in test files or `conftest.py` for sharing
- Factory functions: Create test data helpers in test files
- No separate fixtures/ directory detected

## Coverage

**Requirements:**
- pytest-cov configured in pyproject.toml
- Coverage tracked for awareness (no enforced minimum)
- Focus on critical paths (parsers, service logic, execution)

**Configuration:**
- Tool: pytest-cov (built-in coverage module)
- Exclusions: Standard exclusions for test files, cache
- Branch coverage: Not explicitly configured

**View Coverage:**
```bash
pytest --cov=v4 --cov-report=html
open htmlcov/index.html
```

## Test Types

**Unit Tests:**
- Test single function/class in isolation
- Mock all external dependencies
- Fast: each test <100ms
- Examples: `v4/tests/test_strategy_router.py`

**Integration Tests:**
- Test multiple modules together
- Mock only external services (IB, Yahoo Finance)
- May use test database
- Marked with: `@pytest.mark.integration`

**E2E Tests:**
- Not currently used
- Trading system tested manually via paper trading

## Common Patterns

**Async Testing:**
```python
import pytest

@pytest.mark.asyncio
async def test_async_operation():
    result = await async_function()
    assert result is not None
```

**Error Testing:**
```python
def test_raises_error():
    with pytest.raises(ValueError, match="Invalid input"):
        function_that_raises()
```

**Database Testing:**
- Tests clean up after themselves in teardown
- Use in-memory SQLite or separate test database
- Each test is isolated

**Parameterized Testing:**
```python
@pytest.mark.parametrize("probability,expected_zone", [
    (0.25, "BEARISH"),
    (0.50, "NEUTRAL"),
    (0.75, "BULLISH"),
])
def test_strategy_routing(probability, expected_zone):
    assert route(probability) == expected_zone
```

## market_regime Testing

**Test Framework:**
- Basic Python testing (no pytest configuration in market_regime/)
- Test files: `test_*.py` pattern (e.g., `test_normalization.py`)
- Manual execution: `python market_regime/test_file.py`
- No test runners or coverage tools configured

**Test Organization:**
- Location: `market_regime/tests/` (minimal - only 4 test files)
- Structure: Co-located test files alongside source
- Integration tests: Standalone scripts in `market_regime/` root (e.g., `test_connection.py`)

**Test Patterns in market_regime:**
```python
def test_compute_normalization_params_structure():
    """Test that compute_normalization_params returns correct dict structure."""
    # Create test data
    df = create_test_data()

    # Call function
    result = compute_normalization_params(df, windows=[5, 20, 60])

    # Assert structure
    assert isinstance(result, dict)
    assert 'SPY' in result
    print("✓ compute_normalization_params returns correct structure")
```

**Coverage in market_regime:**
- No coverage tracking tools (pytest-cov not configured)
- Limited test coverage:
  - `tests/test_normalization.py` - Comprehensive feature normalization tests
  - `test_connection.py` - IBKR connection validation
  - `test_historical_fetcher.py` - Data fetching tests
  - Missing tests for: `contract_resolver.py`, `data_validator.py`, `exogenous.py`

**Key Differences from v4/v5:**
- No pytest framework (uses basic Python assert)
- Manual verification (print statements instead of test runners)
- Real data integration (uses actual Parquet files vs mocks)
- Less structured (no fixtures, no test classes)
- Focuses on data validation rather than unit testing

---

*Testing analysis: 2026-01-19*
*Update when test patterns change*
