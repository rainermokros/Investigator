"""
Centralized Client ID Registry

Manages IB client ID assignments across all scripts to prevent conflicts.
All client IDs are stored in config/client_ids.json for easy reference.

Usage:
    from v6.config.client_id_registry import ClientIDRegistry

    registry = ClientIDRegistry()
    client_id = registry.get_client_id('execute_best_strategies')

    # Or register a new script
    client_id = registry.register_script('my_new_script', 'data_collection')
"""

import json
from pathlib import Path
from typing import Optional

from loguru import logger


logger = logger.bind(component="ClientIDRegistry")


class ClientIDRegistry:
    """
    Centralized registry for IB client ID assignments.

    Prevents client ID conflicts by tracking all assignments in one place.
    IDs are organized by functional category (health monitoring, execution,
    data collection, etc.) to make assignment easier.
    """

    REGISTRY_FILE = Path(__file__).parent.parent.parent.parent / "config" / "client_ids.json"

    # Default ranges if config file missing
    DEFAULT_RANGES = {
        "health_monitoring": (999, 999),
        "unified_monitor": (9950, 9950),
        "position_sync": (9960, 9960),
        "strategy_execution": (9971, 9979),
        "data_collection": (9980, 9994),
        "misc_scripts": (9995, 9999),
    }

    # Fallback IDs for well-known scripts if config missing
    FALLBACK_IDS = {
        "health_check": 999,
        "unified_monitor": 9950,
        "sync_positions": 9960,
        "execute_best_strategies": 9971,
        "execute_bracket_orders": 9972,
        "execute_iron_condors": 9973,
        "execute_iron_condors_auto": 9974,
        "auto_strategy_builder_execute": 9975,
        "collect_option_snapshots": 9980,
        "backfill_option_snapshots": 9981,
        "load_historical_data": 9982,
    }

    def __init__(self, registry_file: Optional[Path] = None):
        """
        Initialize registry.

        Args:
            registry_file: Path to registry JSON file (default: config/client_ids.json)
        """
        self.registry_file = registry_file or self.REGISTRY_FILE
        self._assignments: dict[str, int] = {}
        self._ranges: dict[str, tuple[int, int]] = {}
        self._load_registry()

    def _load_registry(self) -> None:
        """Load registry from JSON file."""
        if not self.registry_file.exists():
            logger.warning(
                f"Registry file not found: {self.registry_file}. Using fallback IDs."
            )
            self._assignments = self.FALLBACK_IDS.copy()
            self._ranges = self.DEFAULT_RANGES.copy()
            return

        try:
            with open(self.registry_file) as f:
                data = json.load(f)

            self._assignments = data.get("assignments", {})
            self._ranges = {}

            # Parse ranges
            for category, range_data in data.get("_ranges", {}).items():
                if isinstance(range_data, list) and len(range_data) == 2:
                    self._ranges[category] = (range_data[0], range_data[1])

            logger.debug(
                f"Loaded registry with {len(self._assignments)} assignments"
            )

        except Exception as e:
            logger.error(f"Failed to load registry: {e}. Using fallback IDs.")
            self._assignments = self.FALLBACK_IDS.copy()
            self._ranges = self.DEFAULT_RANGES.copy()

    def get_client_id(self, script_name: str) -> int:
        """
        Get client ID for a script.

        Args:
            script_name: Name of the script (e.g., 'execute_best_strategies')

        Returns:
            Client ID

        Raises:
            KeyError: If script not found in registry
        """
        if script_name not in self._assignments:
            logger.warning(f"Script not in registry: {script_name}")
            logger.info(f"Available scripts: {list(self._assignments.keys())}")
            raise KeyError(
                f"Script '{script_name}' not found in registry. "
                f"Register it first with register_script()."
            )

        client_id = self._assignments[script_name]
        logger.debug(f"{script_name} -> client_id={client_id}")
        return client_id

    def register_script(
        self,
        script_name: str,
        category: str = "misc_scripts"
    ) -> int:
        """
        Register a new script and assign a client ID.

        Args:
            script_name: Name of the script
            category: Category for ID range (strategy_execution, data_collection, etc.)

        Returns:
            Assigned client ID

        Raises:
            ValueError: If category invalid or no available IDs
        """
        if script_name in self._assignments:
            logger.info(f"Script already registered: {script_name}")
            return self._assignments[script_name]

        # Get category range
        if category not in self._ranges:
            available = list(self._ranges.keys())
            raise ValueError(
                f"Invalid category '{category}'. Available: {available}"
            )

        start, end = self._ranges[category]

        # Find next available ID
        existing_ids = set(self._assignments.values())
        for client_id in range(start, end + 1):
            if client_id not in existing_ids:
                self._assignments[script_name] = client_id
                self._save_registry()
                logger.info(
                    f"Registered '{script_name}' with client_id={client_id} "
                    f"(category={category})"
                )
                return client_id

        raise ValueError(
            f"No available client IDs in category '{category}' "
            f"(range {start}-{end})"
        )

    def check_conflicts(self) -> dict[str, list[str]]:
        """
        Check for duplicate client IDs.

        Returns:
            Dict mapping client_id to list of scripts using it (only includes conflicts)
        """
        id_to_scripts: dict[int, list[str]] = {}

        for script, client_id in self._assignments.items():
            if client_id not in id_to_scripts:
                id_to_scripts[client_id] = []
            id_to_scripts[client_id].append(script)

        # Return only conflicts
        conflicts = {
            str(cid): scripts
            for cid, scripts in id_to_scripts.items()
            if len(scripts) > 1
        }

        if conflicts:
            logger.warning(f"Found {len(conflicts)} client ID conflicts")
            for cid, scripts in conflicts.items():
                logger.warning(f"  ID {cid}: {scripts}")
        else:
            logger.info("No client ID conflicts found")

        return conflicts

    def list_assignments(self, category: Optional[str] = None) -> dict[str, int]:
        """
        List all assignments, optionally filtered by category.

        Args:
            category: Filter by category (if None, return all)

        Returns:
            Dict of script_name -> client_id
        """
        if category is None:
            return self._assignments.copy()

        # Filter by category range
        if category not in self._ranges:
            raise ValueError(f"Unknown category: {category}")

        start, end = self._ranges[category]
        return {
            script: cid
            for script, cid in self._assignments.items()
            if start <= cid <= end
        }

    def auto_register_if_missing(self, script_name: str, category: str = "misc_scripts") -> int:
        """
        Auto-register a script if not already in registry.

        Convenience method for scripts that want to ensure they have an ID
        without explicitly calling register_script().

        Args:
            script_name: Name of the script
            category: Category for ID range

        Returns:
            Client ID
        """
        if script_name in self._assignments:
            return self._assignments[script_name]

        return self.register_script(script_name, category)

    def _save_registry(self) -> None:
        """Save registry to JSON file."""
        try:
            self.registry_file.parent.mkdir(parents=True, exist_ok=True)

            # Convert ranges to list format
            ranges_data = {
                cat: list(rng)
                for cat, rng in self._ranges.items()
            }

            data = {
                "_comment": "Centralized client ID registry. Auto-generated.",
                "_ranges": ranges_data,
                "assignments": self._assignments,
            }

            with open(self.registry_file, 'w') as f:
                json.dump(data, f, indent=2, sort_keys=True)

        except Exception as e:
            logger.error(f"Failed to save registry: {e}")

    def reload(self) -> None:
        """Reload registry from file."""
        self._load_registry()
