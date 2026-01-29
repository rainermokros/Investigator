# Coding Conventions

**Analysis Date:** 2026-01-29

## Naming Patterns

**Files:**
- snake_case for all modules: `iron_condor_strategy.py`, `daily_rule_based_entry.py`
- Test files: `test_*.py` pattern
- Dashboard pages: `overview.py`, `planned_orders.py` (no prefix in pages/)

**Functions:**
- camelCase with underscores: `analyze`, `route_strategies`, `get_connection`
- Private methods: Leading underscore `_execute_signal`, `_validate_market_data`
- Async functions: No special prefix, use `async def` keyword

**Variables:**
- snake_case: `market_data`, `ml_probability`, `target_dte`
- Constants: UPPER_SNAKE_CASE in constants.py (`PAPER_PORT`, `CONNECT_TIMEOUT`)
- Private: Single underscore prefix `_private_var`

**Types:**
- Classes: PascalCase, no I prefix (`IBConnection`, `StrategyFactory`, `IronCondorStrategy`)
- Type aliases: PascalCase (`TradeSignal`, `MarketData`, `ExecutionResult`)
- Enums: PascalCase for enum name, UPPER_CASE for values

## Code Style

**Formatting:**
- Black configured with 100 character line length
- 4 spaces for indentation (no tabs)
- Double quotes for strings
- Semicolons not used (Python style)
- Trailing commas on multi-line structures

**Linting:**
- Black: Code formatting
- isort: Import organization (Black-compatible profile)
- mypy: Static type checking (strict mode)
- flake8: Linting (listed in dev dependencies)
- Run: `black .`, `isort .`, `mypy .`

## Import Organization

**Order:**
1. Standard library imports
2. Third-party imports
3. Local application imports (`from v4.*`)
4. Type imports (`from typing import *`)

**Grouping:**
- Blank line between each group
- Alphabetical within groups (isort handles this)
- Type imports last within each group

**Path Aliases:**
- No path aliases configured
- Use relative imports within v4/v5
- Absolute imports for cross-version imports (avoid)

## Error Handling

**Patterns:**
- Throw exceptions, catch at boundaries (script level, connection handlers)
- Custom error classes: Extend from base exceptions
- Async functions: Use try/catch, no .catch() chains
- Log error with context before re-raising

**Error Types:**
- Throw on: Invalid input, connection failures, data errors, IB errors
- Return early for: Expected failures (no data, validation fails)
- Logging: `logger.error()` with context dict before raising

**Example:**
```python
try:
    result = await ib_connection.connect()
except ConnectionError as e:
    logger.error({"error": str(e), "host": host}, "Failed to connect to IB")
    raise
```

## Logging

**Framework:**
- Custom logger from `v4/utils/logging_setup.py`
- Levels: DEBUG, INFO, WARNING, ERROR, CRITICAL

**Patterns:**
- Structured logging with dict for context: `logger.info({"symbol": symbol}, "Processing")`
- Log at service boundaries, not in utils
- Log state transitions, external calls, errors
- No console.log in committed code (use logger)

## Comments

**When to Comment:**
- Explain why, not what (code is self-documenting)
- Document business rules: "Users must verify email within 24 hours"
- Explain non-obvious algorithms or workarounds
- Avoid obvious comments: "set count to 0"

**JSDoc/TSDoc:**
- Required for public API functions and classes
- Optional for internal functions if signature is self-explanatory
- Use Google/NumPy style docstrings
- Format: Args, Returns, Raises, Examples sections

**TODO Comments:**
- Format: `# TODO: description` (no username, using git blame)
- Link to issue if exists: `# TODO: Fix race condition (issue #123)`

## Function Design

**Size:**
- Keep under 50 lines when possible
- Extract helpers for complex logic
- One level of abstraction per function

**Parameters:**
- Max 3 parameters preferred
- Use options object for 4+ parameters: `def create(options: CreateOptions)`
- Destructure in parameter list: `def process(symbol: str, price: float)`

**Return Values:**
- Explicit return statements
- Return early for guard clauses
- Use Result[T, E] type or similar for expected failures

## Module Design

**Exports:**
- Named exports preferred
- Default exports only for convenience functions
- Export public API from `__init__.py` barrel files

**Barrel Files:**
- `__init__.py` re-exports public API
- Keep internal helpers private (don't export)
- Avoid circular dependencies

## market_regime Specific Conventions

**File Organization:**
- `market_regime/src/ingestion/` - Data collection from IBKR
- `market_regime/src/features/` - Feature engineering modules
- `market_regime/src/utils/` - Shared utilities
- `market_regime/scripts/` - Operational scripts (entry points)
- `market_regime/tests/` - Unit tests (minimal, uses basic Python testing)

**Naming in market_regime:**
- Classes: PascalCase (`IBConnection`, `PacingCompliance`, `DataValidator`)
- Functions: snake_case (`compute_returns`, `normalize_features`, `get_contract`)
- Files: snake_case (`historical_fetcher.py`, `rolling_stats.py`)
- Constants: UPPER_CASE (used sparingly)

**Code Style in market_regime:**
- 4-space indentation
- Double quotes for strings
- Type hints consistently used throughout
- Google-style docstrings with Args, Returns, Raises, Examples
- No formal linting/formatting tools configured (no ruff, black, isort)

**Testing in market_regime:**
- Basic Python testing (no pytest configuration)
- Test files: `test_*.py` pattern
- Manual verification with print statements
- Real data integration tests (uses actual Parquet files)
- Limited test coverage (4 test files for entire module)

**Integration Patterns:**
- market_regime is self-contained with minimal v4/v5 dependencies
- Uses ib_async directly (not through v4/execution layer)
- File-based storage (Parquet) instead of database
- Designed for integration with v6 decision modules

---

*Convention analysis: 2026-01-19*
*Update when patterns change*
