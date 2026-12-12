"""Connect Farmer rules and tile evidence to the execution cycle."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from cassandra.environments.farmer_rules import farmer_reference, planting_blockers
from cassandra.execution.builder import ActionRequestBuilder
from cassandra.execution.cycle import ExecutionCycle
from cassandra.execution.executor import Executor
from cassandra.execution.request import ActionRequest
from cassandra.planner import Action, ActionSelector, CurrentObjective


@dataclass(frozen=True, slots=True)
class PlantingObservation:
    """Observed state for the target tile and the requested crop."""

    ground: str
    occupant: str | None
    cost: Mapping[str, float] | None
    inventory: Mapping[str, float]


class FarmerActionRequestBuilder(ActionRequestBuilder):
    """Attach Farmer mechanics and identify structured planting requests."""

    def build(
        self,
        action: Action,
        objective: CurrentObjective,
        experiment_instructions: str,
        observation: str,
    ) -> ActionRequest:
        request = super().build(action, objective, experiment_instructions, observation)
        request.context["farmer_reference"] = farmer_reference()
        request.metadata["action_type"] = action.action_type
        if action.action_type == "plant":
            request.context["plant_entity"] = action.metadata.get("entity")
        return request


def build_farmer_execution_cycle(
    executor: Executor,
    observe_planting: Callable[[ActionRequest], PlantingObservation | None],
) -> ExecutionCycle:
    """Build a Farmer cycle with a current-state check for each planting action."""

    def preflight(request: ActionRequest) -> tuple[str, ...]:
        if request.metadata["action_type"] != "plant":
            return ()
        entity = request.context["plant_entity"]
        if not isinstance(entity, str) or not entity.strip():
            return ("Planting requires a canonical entity name.",)
        observed = observe_planting(request)
        if observed is None:
            return ("Planting requires an observation of the target tile and inventory.",)
        return planting_blockers(
            entity,
            ground=observed.ground,
            occupant=observed.occupant,
            cost=observed.cost,
            inventory=observed.inventory,
        )

    return ExecutionCycle(
        ActionSelector(), FarmerActionRequestBuilder(), executor, preflight=preflight
    )
