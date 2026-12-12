"""Generate a read-only game probe and decode its planting observation."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from cassandra.environments.farmer_execution import PlantingObservation
from cassandra.environments.farmer_log import game_output_marker, latest_game_record
from cassandra.environments.farmer_rules import CROPS, ITEMS, planting_blockers


_PREFIX = "CASSANDRA_PLANT"
_RESULT_PREFIX = "CASSANDRA_PLANT_RESULT"
_CARROT = "Entities.Carrot"
_GROUNDS = {"Grounds.Grassland", "Grounds.Soil"}
_ENTITY_NAMES = set(CROPS) | {
    "Entities.Apple", "Entities.Dead_Pumpkin", "Entities.Dinosaur",
    "Entities.Hedge", "Entities.Treasure",
}


def planting_probe_source(entity: str, *, run_id: str | None = None) -> str:
    """Generate game code that reads the current tile and the crop's costs."""
    if entity not in CROPS:
        raise ValueError(f"No planting rule for {entity}.")
    marker = game_output_marker(_PREFIX, run_id)
    return f'''cost = get_cost({entity})
line = "{marker}|{entity}|" + str(get_ground_type()) + "|" + str(get_entity_type())
if cost == None:
    line = line + "|unknown"
else:
    line = line + "|known"
    for item in cost:
        line = line + "|" + str(item) + ":" + str(cost[item]) + ":" + str(num_items(item))
quick_print(line)
'''


def parse_planting_probe(
    output: str, entity: str, *, run_id: str | None = None
) -> PlantingObservation:
    """Read the latest probe line and require it to match the requested crop."""
    line = latest_game_record(output, _PREFIX, run_id)
    fields = line.split("|")
    if len(fields) < 5 or fields[1] != entity or entity not in CROPS:
        raise ValueError(f"No matching latest planting probe for {entity}.")
    _, _, ground, occupant, cost_state, *resources = fields
    if "." not in ground:
        ground = "Grounds." + ground
    if occupant != "None" and "." not in occupant:
        occupant = "Entities." + occupant
    if ground not in _GROUNDS or (occupant != "None" and occupant not in _ENTITY_NAMES):
        raise ValueError("Planting probe reported an unrecognized tile state.")
    if cost_state not in {"unknown", "known"} or (cost_state == "unknown" and resources):
        raise ValueError("Planting probe reported an invalid cost state.")

    cost: dict[str, float] = {}
    inventory: dict[str, float] = {}
    for resource in resources:
        item, required, available = resource.split(":")
        if "." not in item:
            item = "Items." + item
        if item not in ITEMS or item in cost:
            raise ValueError(f"Invalid planting resource: {item!r}.")
        amounts = float(required), float(available)
        if any(not math.isfinite(amount) or amount < 0 for amount in amounts):
            raise ValueError(f"Invalid planting amounts for {item}.")
        cost[item], inventory[item] = amounts
    return PlantingObservation(
        ground, None if occupant == "None" else occupant,
        cost if cost_state == "known" else None, inventory,
    )


def carrot_trial_source(*, run_id: str | None = None) -> str:
    """Generate a guarded, single carrot planting on the drone's current tile."""
    marker = game_output_marker(_RESULT_PREFIX, run_id)
    return f'''cost = get_cost({_CARROT})
ready = cost != None and get_ground_type() == Grounds.Soil and get_entity_type() == None
if ready:
    for item in cost:
        if num_items(item) < cost[item]:
            ready = False

outcome = "blocked"
if ready:
    if plant({_CARROT}):
        outcome = "planted"
    else:
        outcome = "rejected"

quick_print("{marker}|{_CARROT}|" + outcome + "|" + str(get_entity_type()))
'''


def verify_carrot_trial(output: str, *, run_id: str | None = None) -> None:
    """Require a successful plant call and a carrot observed on the tile."""
    line = latest_game_record(output, _RESULT_PREFIX, run_id)
    fields = line.split("|")
    if len(fields) != 4 or fields[1] != _CARROT:
        raise ValueError("No matching carrot trial result found.")
    _, _, outcome, occupant = fields
    if outcome != "planted" or occupant not in {_CARROT, "Carrot"}:
        raise ValueError(f"Carrot planting was not confirmed: {outcome}, tile is {occupant}.")


def main() -> None:
    """Print a read-only probe or evaluate captured game output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entity", choices=sorted(CROPS))
    parser.add_argument("--output", type=Path, help="captured game output to check")
    parser.add_argument("--plant-once", action="store_true", help="generate or verify one carrot trial")
    parser.add_argument("--run-id", help="unique label used when generating and checking the same run")
    args = parser.parse_args()
    if args.plant_once and args.entity != _CARROT:
        parser.error("--plant-once supports Entities.Carrot")
    try:
        if args.output is None:
            source = carrot_trial_source(run_id=args.run_id) if args.plant_once else (
                planting_probe_source(args.entity, run_id=args.run_id)
            )
            print(source, end="")
            return
        output = args.output.read_text(encoding="utf-8-sig")
        if args.plant_once:
            verify_carrot_trial(output, run_id=args.run_id)
            print("Carrot planting confirmed.")
            return
        observed = parse_planting_probe(output, args.entity, run_id=args.run_id)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    blockers = planting_blockers(
        args.entity, ground=observed.ground, occupant=observed.occupant,
        cost=observed.cost, inventory=observed.inventory,
    )
    if blockers:
        parser.exit(1, "\n".join(blockers) + "\n")
    print("Planting preflight passed.")


if __name__ == "__main__":
    main()
