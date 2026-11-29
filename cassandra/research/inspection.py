"""Inspect artifacts from a research experiment without writing to disk."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cassandra.research.models import TrialStatus


@dataclass(slots=True)
class RunInspection:
    """Summarize recorded outcomes and identify incomplete trials."""

    run_dir: Path
    outcome_counts: dict[str, dict[TrialStatus, int]]
    raw_only_trial_ids: tuple[int, ...]
    missing_trial_ids: tuple[int, ...]


def inspect_run(run_dir: str | Path) -> RunInspection:
    """Inspect the expected trial IDs for a saved experiment run."""
    run_dir = Path(run_dir)
    repeats, prompts = read_run_schedule(run_dir)

    return _inspect_trials(run_dir, repeats, prompts)


def read_run_schedule(run_dir: Path) -> tuple[int, dict[str, str]]:
    """Read the repeat count and ordered conditions from the run snapshots."""
    config = _read_json_object(run_dir / "config.json")
    prompts = _read_json_object(run_dir / "prompts.json")
    repeats = config.get("repeats")
    if type(repeats) is not int or repeats < 1:
        raise ValueError(f"{run_dir / 'config.json'} requires a positive integer repeats")
    if not prompts or any(not isinstance(prompt, str) for prompt in prompts.values()):
        raise ValueError(f"{run_dir / 'prompts.json'} requires at least one condition with a text prompt")
    return repeats, prompts


def _inspect_trials(run_dir: Path, repeats: int, prompts: dict[str, str]) -> RunInspection:
    outcome_counts: dict[str, dict[TrialStatus, int]] = {}
    raw_only = []
    missing = []
    trials_dir = run_dir / "trials"
    # Experiments assign consecutive IDs in the saved prompt order.
    for index, condition in enumerate(prompts):
        counts: dict[TrialStatus, int] = {}
        outcome_counts[condition] = counts
        first_id = index * repeats + 1
        for trial_id in range(first_id, first_id + repeats):
            path = trials_dir / f"{trial_id}.json"
            try:
                result = _read_json_object(path)
            except FileNotFoundError:
                if (trials_dir / f"{trial_id}.raw").is_file():
                    raw_only.append(trial_id)
                else:
                    missing.append(trial_id)
                continue

            stored_id = result.get("trial_id")
            if type(stored_id) is not int or stored_id != trial_id or result.get("condition") != condition:
                raise ValueError(f"{path} does not match trial {trial_id} in condition {condition!r}")
            try:
                status = TrialStatus(result.get("status"))
            except ValueError as exc:
                raise ValueError(f"{path} has an invalid trial status") from exc
            counts[status] = counts.get(status, 0) + 1

    return RunInspection(run_dir, outcome_counts, tuple(raw_only), tuple(missing))


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path} does not contain valid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def main(argv: list[str] | None = None) -> int:
    """Print a saved run's inspection report as JSON."""
    parser = argparse.ArgumentParser(description="Inspect a saved Cassandra research run.")
    parser.add_argument("run_dir", type=Path, help="directory created by run_experiment")
    args = parser.parse_args(argv)
    try:
        report = inspect_run(args.run_dir)
    except (OSError, ValueError) as exc:
        print(f"Cannot inspect run: {exc}", file=sys.stderr)
        return 1

    print(json.dumps({
        "run_dir": str(report.run_dir),
        "outcome_counts": report.outcome_counts,
        "raw_only_trial_ids": report.raw_only_trial_ids,
        "missing_trial_ids": report.missing_trial_ids,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
