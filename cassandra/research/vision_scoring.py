"""Score saved vision benchmark results without changing run artifacts."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from cassandra.research.inspection import inspect_run, read_run_schedule
from cassandra.research.models import TrialStatus


@dataclass(slots=True)
class VisionConditionScore:
    correct: int
    incorrect_trial_ids: tuple[int, ...]
    failure_trial_ids: dict[str, tuple[int, ...]]
    raw_only_trial_ids: tuple[int, ...]
    missing_trial_ids: tuple[int, ...]

    @property
    def accuracy(self) -> float | None:
        """Return the fraction of successful parses that exactly matched."""
        scored = self.correct + len(self.incorrect_trial_ids)
        return self.correct / scored if scored else None


@dataclass(slots=True)
class _ConditionTrials:
    correct: int = 0
    incorrect: list[int] = field(default_factory=list)
    failures: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    raw_only: list[int] = field(default_factory=list)
    missing: list[int] = field(default_factory=list)


def score_vision_run(run_dir: str | Path) -> dict[str, VisionConditionScore]:
    """Compare successful observations with the expected objects saved at run creation."""
    run_dir = Path(run_dir)
    inspection = inspect_run(run_dir)
    repeats, prompts = read_run_schedule(run_dir)
    config = json.loads((run_dir / "config.json").read_bytes())
    cases = config.get("vision_cases")
    if not isinstance(cases, dict) or cases.keys() != prompts.keys():
        raise ValueError("Run must contain vision case metadata for every scheduled case.")

    raw_only_ids = set(inspection.raw_only_trial_ids)
    missing_ids = set(inspection.missing_trial_ids)
    totals: dict[str, _ConditionTrials] = defaultdict(_ConditionTrials)
    for index, case_id in enumerate(prompts):
        case = cases[case_id]
        if (not isinstance(case, dict) or not isinstance(case.get("condition"), str)
                or not isinstance(case.get("expected"), dict)):
            raise ValueError(f"Invalid vision scoring metadata for case {case_id!r}.")
        expected = json.dumps(case["expected"], sort_keys=True, allow_nan=False)
        group = totals[case["condition"]]
        first_id = index * repeats + 1
        for trial_id in range(first_id, first_id + repeats):
            if trial_id in raw_only_ids:
                group.raw_only.append(trial_id)
                continue
            if trial_id in missing_ids:
                group.missing.append(trial_id)
                continue
            path = run_dir / "trials" / f"{trial_id}.json"
            result = json.loads(path.read_bytes())
            status = result["status"]
            if status != TrialStatus.SUCCESS:
                group.failures[status].append(trial_id)
            elif json.dumps(result.get("observation"), sort_keys=True) == expected:
                group.correct += 1
            else:
                group.incorrect.append(trial_id)

    return {
        condition: VisionConditionScore(
            group.correct, tuple(group.incorrect),
            {status: tuple(ids) for status, ids in group.failures.items()},
            tuple(group.raw_only), tuple(group.missing),
        )
        for condition, group in totals.items()
    }
