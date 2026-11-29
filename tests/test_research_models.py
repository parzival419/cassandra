
from cassandra.research.models import (
    TrialResult,
    TrialStatus,
)


def test_successful_trial():
    result = TrialResult(
        trial_id=1,
        condition="control",
        status=TrialStatus.SUCCESS,
        inference_seconds=4.08,
        observation={"counters": []},
    )

    assert result.status == TrialStatus.SUCCESS
    assert result.is_successful is True
    assert result.error is None


def test_failed_trial():
    result = TrialResult(
        trial_id=2,
        condition="contextual",
        status=TrialStatus.SCHEMA_ERROR,
        inference_seconds=3.75,
        error="Missing required field: value",
    )

    assert result.is_successful is False
    assert result.observation is None
    assert result.error == "Missing required field: value"


def test_trial_serialization():
    result = TrialResult(
        trial_id=3,
        condition="control",
        status=TrialStatus.SYNTAX_ERROR,
        inference_seconds=4.12,
        error="Invalid JSON",
    )

    assert result.to_dict() == {
        "trial_id": 3,
        "condition": "control",
        "status": "syntax_error",
        "inference_seconds": 4.12,
        "observation": None,
        "error": "Invalid JSON",
    }


def test_supported_trial_statuses():
    assert {status.value for status in TrialStatus} == {
        "success",
        "transport_error",
        "syntax_error",
        "schema_error",
        "internal_error",
    }
