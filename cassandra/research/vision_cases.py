"""Load and run image cases from an ordered JSON manifest."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cassandra.research.runner import run_trial
from cassandra.research.store import TrialStore


@dataclass(frozen=True, slots=True)
class VisionCase:
    case_id: str
    condition: str
    prompt: str
    image_name: str
    image: bytes
    expected: dict[str, Any]


def load_vision_cases(manifest: str | Path) -> tuple[VisionCase, ...]:
    """Load cases and read image paths relative to the manifest."""
    manifest = Path(manifest)
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("Vision manifest must contain a non-empty list of cases.")

    cases = []
    seen = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"Vision case {index} must be a JSON object.")
        case_id = entry.get("id")
        condition = entry.get("condition", case_id)
        prompt = entry.get("prompt")
        image_name = entry.get("image")
        expected = entry.get("expected")
        if any(not isinstance(value, str) or not value.strip()
               for value in (case_id, condition, prompt, image_name)):
            raise ValueError(f"Vision case {index} requires non-empty text fields.")
        if case_id in seen:
            raise ValueError(f"Duplicate vision case ID: {case_id!r}")
        if not isinstance(expected, dict):
            raise ValueError(f"Vision case {case_id!r} requires an expected JSON object.")
        json.dumps(expected, allow_nan=False)
        try:
            image = (manifest.parent / image_name).read_bytes()
        except OSError as exc:
            raise ValueError(f"Cannot read image for vision case {case_id!r}: {image_name}") from exc
        if not image:
            raise ValueError(f"Image for vision case {case_id!r} is empty.")
        cases.append(VisionCase(case_id, condition, prompt, image_name, image, expected))
        seen.add(case_id)
    return tuple(cases)


def run_vision_cases(
    store: TrialStore,
    config: dict[str, Any],
    cases: tuple[VisionCase, ...],
    repeats: int,
    infer: Callable[[bytes, str], str | bytes],
    parse: Callable[[str | bytes], dict[str, Any]],
) -> Path:
    """Run each case using its loaded image and snapshot its scoring target."""
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    prompts = {case.case_id: case.prompt for case in cases}
    if not cases or len(prompts) != len(cases):
        raise ValueError("Vision cases must be non-empty and have unique IDs.")
    metadata = {
        case.case_id: {
            "condition": case.condition,
            "image": case.image_name,
            "sha256": hashlib.sha256(case.image).hexdigest(),
            "expected": case.expected,
        }
        for case in cases
    }
    run_dir = store.create_run({**config, "repeats": repeats, "vision_cases": metadata}, prompts)

    for index, case in enumerate(cases):
        for repeat in range(repeats):
            run_trial(
                store, run_dir, index * repeats + repeat + 1, case.case_id, case.prompt,
                lambda prompt: infer(case.image, prompt), parse,
            )
    return run_dir
