"""Run research trials sequentially across named conditions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cassandra.research.inspection import inspect_run, read_run_schedule
from cassandra.research.models import TrialResult, TrialStatus
from cassandra.research.runner import parse_trial_response, run_trial
from cassandra.research.store import TrialStore


@dataclass(slots=True)
class ExperimentSummary:
    """Identify a completed run and count recorded outcomes by condition."""

    run_dir: Path
    outcome_counts: dict[str, dict[TrialStatus, int]]


def run_experiment(
    store: TrialStore,
    config: dict[str, Any],
    prompts: dict[str, str],
    repeats: int,
    infer: Callable[[str], str | bytes],
    parse: Callable[[str | bytes], dict[str, Any]],
) -> ExperimentSummary:
    """Run conditions in prompt order and stop if any artifact cannot be saved.

    The config snapshot records the effective repeat count under `repeats`.
    """
    if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    if not prompts:
        raise ValueError("at least one condition is required")

    conditions = dict(prompts)
    run_dir = store.create_run({**config, "repeats": repeats}, conditions)
    outcome_counts: dict[str, dict[TrialStatus, int]] = {}
    trial_id = 0

    for condition, prompt in conditions.items():
        counts: dict[TrialStatus, int] = {}
        outcome_counts[condition] = counts
        for _ in range(repeats):
            trial_id += 1
            result = run_trial(store, run_dir, trial_id, condition, prompt, infer, parse)
            counts[result.status] = counts.get(result.status, 0) + 1

    return ExperimentSummary(run_dir, outcome_counts)


def resume_experiment(
    store: TrialStore,
    run_dir: str | Path,
    infer: Callable[[str], str | bytes],
    parse: Callable[[str | bytes], dict[str, Any]],
) -> ExperimentSummary:
    """Finish incomplete trials using the original run's schedule.

    Saved responses are passed to the parser as bytes. Their inference time
    is unavailable, so recovered results use 0.0 seconds.
    """
    run_dir = Path(run_dir)
    repeats, prompts = read_run_schedule(run_dir)
    inspection = inspect_run(run_dir)
    raw_only_ids = set(inspection.raw_only_trial_ids)
    incomplete_ids = sorted(raw_only_ids.union(inspection.missing_trial_ids))
    conditions = list(prompts)
    counts_by_condition = inspection.outcome_counts

    for trial_id in incomplete_ids:
        condition = conditions[(trial_id - 1) // repeats]
        if trial_id in raw_only_ids:
            response = (run_dir / "trials" / f"{trial_id}.raw").read_bytes()
            result = TrialResult(trial_id, condition, TrialStatus.SUCCESS, 0.0)
            parse_trial_response(result, response, parse)
            store.save_trial_result(run_dir, result)
        else:
            result = run_trial(store, run_dir, trial_id, condition, prompts[condition], infer, parse)

        counts = counts_by_condition[condition]
        counts[result.status] = counts.get(result.status, 0) + 1

    return ExperimentSummary(run_dir, counts_by_condition)
