
"""Data models for Cassandra's experimental research harness."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class TrialStatus(str, Enum):
    """Supported outcomes of an experimental trial."""

    SUCCESS = "success"
    TRANSPORT_ERROR = "transport_error"
    SYNTAX_ERROR = "syntax_error"
    SCHEMA_ERROR = "schema_error"
    INTERNAL_ERROR = "internal_error"


@dataclass(slots=True)
class TrialResult:
    """Represent the outcome of an individual research trial."""

    trial_id: int
    condition: str
    status: TrialStatus
    inference_seconds: float
    observation: dict[str, Any] | None = None
    error: str | None = None

    @property
    def is_successful(self) -> bool:
        """Determine whether the trial completed successfully."""
        return self.status == TrialStatus.SUCCESS

    def to_dict(self) -> dict[str, Any]:
        """Serialize the trial for persistent storage."""
        return {
            "trial_id": self.trial_id,
            "condition": self.condition,
            "status": self.status.value,
            "inference_seconds": self.inference_seconds,
            "observation": self.observation,
            "error": self.error,
        }
