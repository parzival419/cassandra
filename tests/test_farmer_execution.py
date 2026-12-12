"""Exercise the Farmer rules through the normal execution cycle."""

from unittest.mock import Mock

from cassandra.environments.farmer_execution import (
    PlantingObservation,
    build_farmer_execution_cycle,
)
from cassandra.execution.executor import DeterministicExecutor
from cassandra.planner import Action, CurrentObjective, Plan


def run_plant(ground, inventory, *, entity="Entities.Pumpkin"):
    objective = CurrentObjective(description="Plant a pumpkin.", source_objective_id="pumpkins")
    plan = Plan(description="Plant on the observed tile.", objective_run_id=objective.objective_run_id)
    action = Action(description="Plant a pumpkin.", action_type="plant", metadata={"entity": entity})
    plan.add_action(action)
    executor = Mock(wraps=DeterministicExecutor())
    observe = Mock(return_value=PlantingObservation(
        ground=ground, occupant=None, cost={"Items.Carrot": 2}, inventory=inventory,
    ))
    result = build_farmer_execution_cycle(executor, observe).execute(
        plan, objective, "Observe outcomes.", "Current farm state."
    )
    return action, executor, observe, result


def test_valid_planting_reaches_executor_with_reference():
    action, executor, observe, result = run_plant("Grounds.Soil", {"Items.Carrot": 2})
    executor.execute.assert_called_once()
    observe.assert_called_once_with(executor.execute.call_args.args[0])
    assert result.success
    assert action.status == "active"
    assert "Entities.Pumpkin" in result.output["context"]["farmer_reference"]["crops"]


def test_ineligible_planting_fails_before_executor():
    action, executor, observe, result = run_plant("Grounds.Grassland", {"Items.Carrot": 1})
    observe.assert_called_once()
    executor.execute.assert_not_called()
    assert not result.success
    assert action.status == "failed"
    assert len(result.metadata["preflight_blockers"]) == 2


def test_planting_without_structured_entity_is_blocked():
    action, executor, observe, result = run_plant("Grounds.Soil", {}, entity=None)
    observe.assert_not_called()
    executor.execute.assert_not_called()
    assert not result.success
    assert action.status == "failed"
