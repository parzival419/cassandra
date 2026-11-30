"""Run a small prompt experiment against an Ollama model."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from cassandra.research.experiment import run_experiment
from cassandra.research.ollama import OllamaInference
from cassandra.research.runner import TrialSchemaError
from cassandra.research.store import TrialStore

_PROMPTS = {
    "control": "Return only a JSON object with a single integer field named value, set to 42.",
    "contextual": (
        'Return only a JSON object with a single integer field named value, set to 42. '
        'For example, if asked for 7, return {"value": 7}.'
    ),
}


def _parse_observation(response: str | bytes) -> dict[str, Any]:
    observation = json.loads(response)
    if (
        not isinstance(observation, dict)
        or observation.keys() != {"value"}
        or type(observation["value"]) is not int
    ):
        raise TrialSchemaError("Expected a JSON object with a single integer field named value.")
    return observation


def main(argv: list[str] | None = None) -> int:
    """Run both conditions and print their outcome counts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="exact Ollama model tag")
    parser.add_argument("--base-url", required=True, help="Ollama API base URL")
    parser.add_argument("--timeout", type=float, default=120.0, help="seconds per request")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--root", type=Path, default=Path("artifacts/research"))
    args = parser.parse_args(argv)
    if args.repeats < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--repeats and --timeout must be positive")
    try:
        infer = OllamaInference(args.base_url, args.model, args.timeout)
    except ValueError as exc:
        parser.error(str(exc))

    summary = run_experiment(
        TrialStore(args.root),
        {"backend": "ollama", "base_url": infer.base_url, "model": infer.model,
         "timeout": infer.timeout},
        _PROMPTS,
        args.repeats,
        infer,
        _parse_observation,
    )
    print(json.dumps({
        "run_dir": str(summary.run_dir),
        "outcome_counts": summary.outcome_counts,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
