"""Persist research run snapshots and individual trial artifacts."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from cassandra.research.models import TrialResult


class TrialStore:
    """Store research artifacts on a filesystem that supports hard links."""

    def __init__(self, root: str | Path = "artifacts/research") -> None:
        self.root = Path(root)

    def create_run(self, config: dict[str, Any], prompts: dict[str, Any]) -> Path:
        """Allocate a unique run directory and save its input snapshots."""
        config_data = _encode_json(config)
        prompts_data = _encode_json(prompts)
        self.root.mkdir(parents=True, exist_ok=True)
        run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=self.root.resolve()))
        _publish_file(run_dir / "config.json", config_data)
        _publish_file(run_dir / "prompts.json", prompts_data)
        (run_dir / "trials").mkdir()
        return run_dir

    def save_raw_response(
        self, run_dir: Path, trial_id: int, response: str | bytes
    ) -> Path:
        """Save the unparsed response, preserving bytes and line endings."""
        data = response.encode("utf-8") if isinstance(response, str) else response
        path = _trial_path(run_dir, trial_id, "raw")
        _publish_file(path, data)
        return path

    def save_trial_result(self, run_dir: Path, result: TrialResult) -> Path:
        """Publish one result immediately, raising if it already exists."""
        path = _trial_path(run_dir, result.trial_id, "json")
        _publish_file(path, _encode_json(result.to_dict()))
        return path


def _encode_json(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def _trial_path(run_dir: Path, trial_id: int, extension: str) -> Path:
    if not isinstance(trial_id, int) or isinstance(trial_id, bool):
        raise TypeError("trial_id must be an integer")
    return run_dir / "trials" / f"{int(trial_id)}.{extension}"


def _publish_file(destination: Path, data: bytes) -> None:
    """Publish a complete file without replacing an existing destination."""
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=destination.parent, prefix=".pending-", delete=False
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Linking is a single create-if-absent operation, even with competing writers.
        os.link(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink()
