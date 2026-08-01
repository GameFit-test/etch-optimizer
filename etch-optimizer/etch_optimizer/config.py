"""Loads configs/materials.yaml and configs/objectives.yaml."""

from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import yaml

CONFIG_DIR = Path(__file__).resolve().parent.parent / "configs"


@lru_cache(maxsize=1)
def load_materials_config(path: Path | None = None) -> dict:
    path = path or (CONFIG_DIR / "materials.yaml")
    with open(path) as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def load_objectives_config(path: Path | None = None) -> dict:
    path = path or (CONFIG_DIR / "objectives.yaml")
    with open(path) as f:
        return yaml.safe_load(f)["objectives"]


def material_names() -> list[str]:
    return list(load_materials_config()["materials"].keys())
