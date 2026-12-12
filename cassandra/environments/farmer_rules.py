"""Reference and preflight checks for The Farmer Was Replaced experiment.

Based on the game's generated builtins reference. Query the running game for
current costs, inventory, unlocks, and tile state.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass


ITEMS = {
    "Items.Bone": "Resource from the dinosaur mechanic.",
    "Items.Cactus": "Yield from harvesting cacti.",
    "Items.Carrot": "Yield from harvesting carrots.",
    "Items.Fertilizer": "Reduces a plant's remaining growth time by two seconds.",
    "Items.Gold": "Collected from maze treasure.",
    "Items.Hay": "Yield from harvesting grass.",
    "Items.Piggy": "Legacy trophy item.",
    "Items.Power": "Sunflower yield consumed automatically to speed up the drone.",
    "Items.Pumpkin": "Yield from harvesting pumpkins.",
    "Items.Water": "Use on the drone's tile to water the ground.",
    "Items.Weird_Substance": "Creates a maze on a bush or toggles infection on other plants.",
    "Items.Wood": "Yield from harvesting bushes or trees.",
}


@dataclass(frozen=True, slots=True)
class CropRule:
    grounds: tuple[str, ...]
    harvest_item: str
    mechanic: str


_SOIL = ("Grounds.Soil",)
_EITHER_GROUND = ("Grounds.Grassland", "Grounds.Soil")

CROPS = {
    "Entities.Grass": CropRule(_EITHER_GROUND, "Items.Hay", "Regrows naturally on grassland."),
    "Entities.Bush": CropRule(_EITHER_GROUND, "Items.Wood", "A basic source of wood."),
    "Entities.Tree": CropRule(
        _EITHER_GROUND, "Items.Wood", "Yields more wood than a bush and grows slower beside trees."
    ),
    "Entities.Carrot": CropRule(_SOIL, "Items.Carrot", "Requires tilled soil."),
    "Entities.Pumpkin": CropRule(
        _SOIL, "Items.Pumpkin", "Ripe pumpkins can merge. Some die on maturity and need replanting."
    ),
    "Entities.Cactus": CropRule(
        _SOIL, "Items.Cactus", "A harvest can propagate through sorted neighbors, with yield scaling quadratically."
    ),
    "Entities.Sunflower": CropRule(
        _SOIL, "Items.Power", "With at least ten sunflowers, harvesting one with maximum petals gives a power bonus."
    ),
}

RULES = {
    "movement": "move() steps one tile and ordinary farm edges wrap. Use can_move() to check a route.",
    "harvesting": "Check can_harvest() first. harvest() can destroy an unready entity.",
    "planting": "plant() requires suitable ground, space for the crop, and enough inventory to pay its current cost.",
    "costs": "Use get_cost() for the current cost and num_items() for actual inventory.",
    "ground": "till() toggles the current tile between grassland and soil.",
    "water": "get_water() reads the current tile's water level on a 0 to 1 scale.",
    "maze": "Weird Substance applied to a bush can create a maze. Harvest its treasure for gold.",
    "dinosaur": "The Dinosaur Hat creates a tail that occupies the drone's recent path.",
    "polyculture": "get_companion() reports a preferred neighbor and its target coordinates when available.",
    "measurement": "measure() reports sunflower petals, cactus size, or maze treasure coordinates in their respective contexts.",
    "progression": "Check num_unlocked() for availability and get_cost() before spending resources on upgrades.",
    "clear": "clear() removes the farm contents and resets the drone position and hat.",
}


def planting_blockers(
    entity: str,
    *,
    ground: str,
    occupant: str | None,
    cost: Mapping[str, float] | None,
    inventory: Mapping[str, float],
) -> tuple[str, ...]:
    """Check catalogued planting conditions against observed tile and inventory data."""
    crop = CROPS.get(entity)
    if crop is None:
        return (f"No planting rule for {entity}.",)

    blockers = []
    if ground not in crop.grounds:
        blockers.append(f"{entity} cannot be planted on {ground}.")
    if occupant not in (None, "Entities.Dead_Pumpkin"):
        blockers.append(f"Tile is occupied by {occupant}.")
    if cost is None:
        blockers.append("Planting cost is unknown. Query get_cost() first.")
    else:
        for item, required in cost.items():
            available = inventory.get(item)
            if required > 0 and available is None:
                blockers.append(f"Inventory count for {item} is unknown.")
            elif available is not None and available < required:
                blockers.append(f"Need {required} {item}; have {available}.")
    return tuple(blockers)


def farmer_reference() -> dict:
    """Build a fresh catalog for inspection and planning requests."""
    return {
        "items": dict(ITEMS),
        "crops": {name: asdict(rule) for name, rule in CROPS.items()},
        "rules": dict(RULES),
    }


def main() -> None:
    """Emit the catalog as JSON for inspection and planning context."""
    print(json.dumps(farmer_reference(), indent=2))


if __name__ == "__main__":
    main()
