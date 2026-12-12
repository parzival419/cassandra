"""Run and score a manifest of color identification trials with Ollama."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict
from pathlib import Path

from cassandra.research.ollama import OllamaInference
from cassandra.research.smoke import parse_color_observation
from cassandra.research.store import TrialStore
from cassandra.research.vision_cases import load_vision_cases, run_vision_cases
from cassandra.research.vision_scoring import score_vision_run


def main(argv: list[str] | None = None) -> int:
    """Save the trials and print a per-condition score report as JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--root", type=Path, default=Path("artifacts/research"))
    args = parser.parse_args(argv)
    if args.repeats < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--repeats and --timeout must be positive")

    try:
        endpoint = OllamaInference(args.base_url, args.model, args.timeout)
        cases = load_vision_cases(args.manifest)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    def infer(image: bytes, prompt: str) -> str:
        model = OllamaInference(endpoint.base_url, endpoint.model, endpoint.timeout, image=image)
        return model(prompt)

    config = {
        "backend": "ollama",
        "base_url": endpoint.base_url,
        "model": endpoint.model,
        "timeout": endpoint.timeout,
        "benchmark": "color identification",
    }
    run_dir = run_vision_cases(
        TrialStore(args.root), config, cases, args.repeats, infer, parse_color_observation
    )
    scores = score_vision_run(run_dir)
    print(json.dumps({
        "run_dir": str(run_dir),
        "scores": {
            condition: {**asdict(score), "accuracy": score.accuracy}
            for condition, score in scores.items()
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
