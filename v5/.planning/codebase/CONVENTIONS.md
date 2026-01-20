# Coding Conventions

**Analysis Date:** 2026-01-19

## Naming Patterns

**Files:**
- snake_case.py for all Python modules (caretaker_bot.py, decision_engine.py)
- test_*.py for test files (test_caretaker.py)
- run_*.py for executable scripts (run_caretaker.py)

**Functions:**
- snake_case for all functions (get_open_positions, log_snapshot)
- No special prefix for async functions (connect, disconnect)

**Variables:**
- snake_case for variables (net_delta, upl_percent)
- UPPER_SNAKE_CASE for constants (IB_HOST, TARGET_SYMBOLS)
- _prefix for private members (_is_connected, _heartbeat_task)

**Types:**
- PascalCase for classes, no I prefix (Decision, PositionSnapshot, CaretakerBot)
- PascalCase for type aliases (from typing imports)
- PascalCase for enum names (DecisionAction, Urgency)

## Code Style

**Formatting:**
- No explicit formatter detected (inferred from code)
- 4-space indentation (Python standard)
- Double quotes for strings (most code)
- Semicolons not used (Python standard)

**Linting:**
- No .pylintrc or .flake8 detected
- Standard PEP 8 guidelines appear followed

## Import Organization

**Order:**
1. Standard library imports (asyncio, logging, pathlib)
2. Third-party imports (ib_async, deltalake, polars)
3. Local imports (v5.caretaker, v5.utils, v5.config)

**Grouping:**
- Blank lines between import groups
- Alphabetical within groups

**Path Aliases:**
- None (absolute imports: v5.caretaker.models)

## Error Handling

**Patterns:**
- try/except/else/finally for error handling
- Custom exceptions rarely used (standard exceptions preferred)
- Async functions use try/except, not .catch() chains

**Error Types:**
- Throw on invalid input, connection failures, validation errors
- Log error with context before re-raising
- Retry logic for transient failures (IB API)

## Logging

**Framework:**
- Python logging module
- Levels: DEBUG, INFO, WARNING, ERROR, CRITICAL

**Patterns:**
- Structured logging: logger.info(message, extra=context)
- Log at component boundaries (connection, decision, execution)
- Log state transitions, external calls, errors

## Comments

**When to Comment:**
- Module-level docstrings for all files
- Class docstrings explaining purpose
- Function docstrings with Args/Returns
- Inline comments for complex business logic
- Avoid obvious comments

**JSDoc/TSDoc:**
- Google-style docstrings used
- Format: """Summary

Args:
    param: description

Returns:
    description
"""

**TODO Comments:**
- Found in several locations
- Format: # TODO: description
- Examples:
  - `v5/caretaker/caretaker_bot.py:502` - IV change tracking
  - `v5/caretaker/caretaker_bot.py:562` - VIX logging

## Function Design

**Size:**
- Large functions detected (some >100 lines)
- Consider extracting helpers

**Parameters:**
- Multiple parameters common (5+ in some cases)
- Consider using dataclasses for complex parameters

**Return Values:**
- Explicit return statements
- Return early for guard clauses
- None used for void functions

## Module Design

**Exports:**
- Named exports preferred
- __init__.py files in most directories
- Explicit imports required

**Barrel Files:**
- __init__.py files for package exports
- Avoid circular dependencies (import specific files if needed)

---

*Convention analysis: 2026-01-19*
*Update when patterns change*
