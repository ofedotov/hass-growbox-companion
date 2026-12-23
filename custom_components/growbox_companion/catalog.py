"""Pure-Python plant profile catalog with layered merge & overrides."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .models import PlantProfile

_LOGGER = logging.getLogger(__name__)

BUILTIN_PLANTS_PATH = Path(__file__).parent / "data" / "plants.json"


def _load_plants_from_json_data(raw: Any, source: str) -> list[PlantProfile]:
    if isinstance(raw, dict) and "plants" in raw:
        items = raw["plants"]
    elif isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        items = [raw]
    else:
        raise ValueError(f"Unsupported JSON catalog format in {source}")

    if not isinstance(items, list):
        raise ValueError(f"Expected list of plants in {source}")

    result: list[PlantProfile] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError(f"Each plant entry in {source} must be an object")
        result.append(PlantProfile.from_dict(item))
    return result


class PlantCatalog:
    """Merges built-in JSON catalog, optional custom JSON directory, and user store."""

    def __init__(
        self,
        builtin_path: Path | None = None,
        custom_dir: str | Path | None = None,
        user_plants: list[dict[str, Any]] | dict[str, dict[str, Any]] | None = None,
        autoload: bool = True,
    ) -> None:
        self._builtin_path = builtin_path or BUILTIN_PLANTS_PATH
        self._custom_dir = Path(custom_dir) if custom_dir else None
        self._builtin: dict[str, PlantProfile] = {}
        self._dir_plants: dict[str, PlantProfile] = {}
        self._user_plants: dict[str, PlantProfile] = {}
        self._merged: dict[str, PlantProfile] = {}

        if user_plants is not None:
            self.load_user_plants(user_plants)
        if autoload:
            self.reload()

    def load_user_plants(self, raw: list[dict[str, Any]] | dict[str, dict[str, Any]]) -> None:
        parsed: dict[str, PlantProfile] = {}
        if isinstance(raw, dict):
            items = raw.values()
        else:
            items = raw
        for item in items:
            try:
                plant = PlantProfile.from_dict(item)
                parsed[plant.id] = plant
            except (KeyError, ValueError, TypeError) as err:
                _LOGGER.warning("Skipping invalid user plant entry: %s", err)
        self._user_plants = parsed
        self._rebuild()

    def set_custom_dir(self, custom_dir: str | Path | None) -> None:
        self._custom_dir = Path(custom_dir) if custom_dir else None
        self.reload()

    def reload(self) -> None:
        # 1. Built-in JSON catalog
        builtin: dict[str, PlantProfile] = {}
        if self._builtin_path.exists():
            data = json.loads(self._builtin_path.read_text(encoding="utf-8"))
            for plant in _load_plants_from_json_data(data, str(self._builtin_path)):
                builtin[plant.id] = plant
        self._builtin = builtin

        # 2. Optional custom JSON directory
        dir_plants: dict[str, PlantProfile] = {}
        if self._custom_dir and self._custom_dir.is_dir():
            for fp in sorted(self._custom_dir.glob("*.json")):
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    for plant in _load_plants_from_json_data(data, str(fp)):
                        dir_plants[plant.id] = plant
                except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError) as err:
                    _LOGGER.warning("Failed to load custom plant file %s: %s", fp, err)
        self._dir_plants = dir_plants

        self._rebuild()

    def _rebuild(self) -> None:
        merged: dict[str, PlantProfile] = {}
        merged.update(self._builtin)
        merged.update(self._dir_plants)
        merged.update(self._user_plants)
        self._merged = merged

    def list_plants(self) -> list[PlantProfile]:
        return list(self._merged.values())

    def get_plant(self, plant_id: str) -> PlantProfile | None:
        return self._merged.get(plant_id)

    def get_plant_by_name(self, name: str) -> PlantProfile | None:
        for plant in self._merged.values():
            if plant.name == name:
                return plant
        return None

    def resolve_plant(self, id_or_name: str) -> PlantProfile | None:
        return self.get_plant(id_or_name) or self.get_plant_by_name(id_or_name)

    def is_builtin(self, plant_id: str) -> bool:
        return plant_id in self._builtin

    def is_user_override(self, plant_id: str) -> bool:
        return plant_id in self._user_plants

    def upsert_user_plant(self, plant: PlantProfile) -> None:
        plant.validate()
        self._user_plants[plant.id] = plant
        self._rebuild()

    def delete_user_plant(self, plant_id: str) -> str:
        """Delete user plant or revert built-in/dir override.

        Returns one of: "reverted", "deleted", "not_found".
        """
        if plant_id not in self._user_plants:
            return "not_found"
        del self._user_plants[plant_id]
        self._rebuild()
        if plant_id in self._builtin or plant_id in self._dir_plants:
            return "reverted"
        return "deleted"

    def export_user_plants(self) -> list[dict[str, Any]]:
        return [plant.to_dict() for plant in self._user_plants.values()]
