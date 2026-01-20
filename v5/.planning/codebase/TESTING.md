# Testing Patterns

**Analysis Date:** 2026-01-19

## Test Framework

**Runner:**
- pytest (implied from test file structure)
- Custom test runner in `v5/scripts/test_caretaker.py`

**Assertion Library:**
- Built-in assert statements
- No external assertion library detected

**Run Commands:**
```bash
# Run custom test suite
python v5/scripts/test_caretaker.py

# Run specific test
python v5/scripts/test_caretaker.py test_decision_engine

# Run pytest (if available)
pytest v5/tests/
```

## Test File Organization

**Location:**
- Mixed: `v5/scripts/test_caretaker.py` and `v5/tests/test_*.py`
- No strict colocation convention

**Naming:**
- test_*.py for test files
- test_*() for test functions

**Structure:**
```
v5/
├── scripts/
│   └── test_caretaker.py      # Main unit tests (418 lines)
└── tests/                     # Additional tests (if present)
    ├── test_caretaker.py
    ├── test_ib_connection.py
    ├── test_integration.py
    └── __init__.py
```

## Test Structure

**Suite Organization:**
```python
def test_function_name():
    """Test description."""
    # Arrange
    setup_data = create_test_data()

    # Act
    result = function_to_test(setup_data)

    # Assert
    assert result == expected_value
```

**Patterns:**
- No setUp/tearDown detected (inline setup)
- Manual test creation and execution
- One assertion focus per test

## Mocking

**Framework:**
- No mocking framework detected (unittest.mock not used)
- Tests avoid external dependencies (IB connection)

**Patterns:**
- Tests designed to run without IB connection
- Direct instantiation of test data
- No external service mocking

**What to Mock:**
- IB connection (avoided by test design)
- File system (not mocked)
- Database operations (not mocked)

**What NOT to Mock:**
- Internal business logic
- Data models
- Decision rules

## Fixtures and Factories

**Test Data:**
```python
# Factory functions inline in test file
def create_test_decision():
    return Decision(
        action=DecisionAction.CLOSE,
        reason="Test reason",
        rule="test_rule",
        urgency=Urgency.NORMAL,
    )

# Manual data creation in tests
snapshot = PositionSnapshot(
    strategy_execution_id=123,
    symbol="SPY",
    # ... other fields
)
```

**Location:**
- Inline in test files
- No shared fixtures directory

## Coverage

**Requirements:**
- No enforced coverage target
- Test coverage appears low (~13%: 4 test files for 31 Python files)

**Configuration:**
- No coverage tool configured

**View Coverage:**
- Not available (no coverage tool detected)

## Test Types

**Unit Tests:**
- Test single function in isolation
- Mock external dependencies (IB connection avoided)
- Examples: test_models(), test_decision_engine()

**Integration Tests:**
- Limited integration testing
- Example: test_integration.py (if present)

**E2E Tests:**
- Not detected
- Manual testing required for full trading flows

## Common Patterns

**Async Testing:**
```python
# Not extensively used in tests
# Tests mostly synchronous (avoid async for simplicity)
```

**Error Testing:**
```python
# Not extensively tested
# Consider adding error case tests
```

**Model Testing:**
```python
def test_models():
    # Test data model instantiation
    decision = Decision(...)
    assert decision.action == DecisionAction.CLOSE
    assert decision.is_immediate() == False
```

---

*Testing analysis: 2026-01-19*
*Update when test patterns change*
