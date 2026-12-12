"""Execution cycle coordination for Cassandra."""

from __future__ import annotations

from collections.abc import Callable

from cassandra.execution.builder import ActionRequestBuilder
from cassandra.execution.executor import Executor
from cassandra.execution.request import ActionRequest
from cassandra.execution.result import ActionResult
from cassandra.planner import (
    ActionSelector,
    CurrentObjective,
    Plan,
)


class ExecutionCycle:
    """Coordinate execution of one pending plan action."""

    def __init__(
        self,
        action_selector: ActionSelector,
        request_builder: ActionRequestBuilder,
        executor: Executor,
        *,
        preflight: Callable[[ActionRequest], tuple[str, ...]] | None = None,
    ) -> None:
        self.action_selector = action_selector
        self.request_builder = request_builder
        self.executor = executor
        self.preflight = preflight

    def execute(
        self,
        plan: Plan,
        objective: CurrentObjective,
        experiment_instructions: str,
        observation: str,
    ) -> ActionResult | None:
        """Execute the next pending action in a plan."""

        action = self.action_selector.select(plan)

        if action is None:
            return None

        request = self.request_builder.build(
            action=action,
            objective=objective,
            experiment_instructions=experiment_instructions,
            observation=observation,
        )

        blockers = self.preflight(request) if self.preflight is not None else ()
        action.activate()
        if blockers:
            action.fail()
            return ActionResult(
                request_id=request.request_id,
                success=False,
                error=" ".join(blockers),
                metadata={"preflight_blockers": list(blockers)},
            )

        return self.executor.execute(request)
