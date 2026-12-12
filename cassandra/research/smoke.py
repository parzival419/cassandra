"""Run a small prompt experiment against an Ollama model."""

from __future__ import annotations

import argparse
import hashlib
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

_IMAGE_PROMPTS = {
    "control": "Identify the dominant color in the image. Return only JSON with one string field, color.",
    "contextual": (
        "Identify the dominant color in the image. Return only JSON with one string field, color. "
        'For example, if most pixels are green, return {"color": "green"}.'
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


def parse_color_observation(response: str | bytes) -> dict[str, Any]:
    """Parse the shared response format for color experiments."""
    observation = json.loads(response)
    if (
        not isinstance(observation, dict)
        or observation.keys() != {"color"}
        or not isinstance(observation["color"], str)
        or not observation["color"].strip()
    ):
        raise TrialSchemaError("Expected a JSON object with a non-empty color string.")
    return observation


def main(argv: list[str] | None = None) -> int:
    """Run both conditions and print their outcome counts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="exact Ollama model tag")
    parser.add_argument("--base-url", required=True, help="Ollama API base URL")
    parser.add_argument("--timeout", type=float, default=120.0, help="seconds per request")
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--root", type=Path, default=Path("artifacts/research"))
    parser.add_argument("--image", type=Path, help="image to send to a vision-capable model")
    args = parser.parse_args(argv)
    if args.repeats < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--repeats and --timeout must be positive")
    try:
        image = args.image.read_bytes() if args.image is not None else None
        if image == b"":
            parser.error("--image must contain a non-empty image file")
        infer = OllamaInference(args.base_url, args.model, args.timeout, image=image)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    config: dict[str, Any] = {
        "backend": "ollama", "base_url": infer.base_url, "model": infer.model,
        "timeout": infer.timeout,
    }
    if image is not None:
        config["image"] = {"name": args.image.name, "sha256": hashlib.sha256(image).hexdigest()}

    summary = run_experiment(
        TrialStore(args.root),
        config,
        _IMAGE_PROMPTS if image is not None else _PROMPTS,
        args.repeats,
        infer,
        parse_color_observation if image is not None else _parse_observation,
    )
    print(json.dumps({
        "run_dir": str(summary.run_dir),
        "outcome_counts": summary.outcome_counts,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
