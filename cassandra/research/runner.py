"""Run a single research trial and persist its artifacts."""

from __future__ import annotations

from collections.abc import Callable
from json import JSONDecodeError
from pathlib import Path
from time import perf_counter
from typing import Any

from cassandra.research.models import TrialResult, TrialStatus
from cassandra.research.store import TrialStore


class TrialSchemaError(ValueError):
    """Indicate that a parsed response violates the expected schema."""


def run_trial(
    store: TrialStore,
    run_dir: Path,
    trial_id: int,
    condition: str,
    prompt: str,
    infer: Callable[[str], str | bytes],
    parse: Callable[[str | bytes], dict[str, Any]],
) -> TrialResult:
    """Run one inference and save its outcome before returning.

    Inference adapters signal transport failures with OSError. Parsers signal
    invalid JSON with JSONDecodeError and invalid structure with TrialSchemaError.
    Storage exceptions propagate to the caller.
    """
    response = None
    error = None
    status = TrialStatus.SUCCESS

    started_at = perf_counter()
    try:
        response = infer(prompt)
    except OSError as exc:
        status, error = TrialStatus.TRANSPORT_ERROR, str(exc)
    except Exception as exc:
        status, error = TrialStatus.INTERNAL_ERROR, str(exc)
    inference_seconds = perf_counter() - started_at

    if response is not None:
        store.save_raw_response(run_dir, trial_id, response)
    elif status == TrialStatus.SUCCESS:
        status, error = TrialStatus.INTERNAL_ERROR, "Inference returned no response"

    result = TrialResult(
        trial_id=trial_id,
        condition=condition,
        status=status,
        inference_seconds=inference_seconds,
        error=error,
    )
    if response is not None:
        parse_trial_response(result, response, parse)
    store.save_trial_result(run_dir, result)
    return result


def parse_trial_response(
    result: TrialResult,
    response: str | bytes,
    parse: Callable[[str | bytes], dict[str, Any]],
) -> None:
    """Record the parser outcome on a fresh trial result."""
    try:
        result.observation = parse(response)
    except (JSONDecodeError, UnicodeDecodeError) as exc:
        result.status, result.error = TrialStatus.SYNTAX_ERROR, str(exc)
    except TrialSchemaError as exc:
        result.status, result.error = TrialStatus.SCHEMA_ERROR, str(exc)
    except Exception as exc:
        result.status, result.error = TrialStatus.INTERNAL_ERROR, str(exc)
