"""Tests for running and recording a single research trial."""

import json
from unittest.mock import Mock, patch

import pytest

from cassandra.research.models import TrialStatus
from cassandra.research.runner import TrialSchemaError, run_trial
from cassandra.research.store import TrialStore


@pytest.fixture
def trial(tmp_path):
    store = TrialStore(tmp_path)
    return store, store.create_run({}, {"control": "Observe."})


def read_result(run_dir):
    return json.loads((run_dir / "trials" / "1.json").read_text(encoding="utf-8"))


def test_success_saves_raw_response_before_parsing(trial):
    store, run_dir = trial
    response = b'{"value": 42}\r\n'
    infer = Mock(return_value=response)

    def parse(raw):
        assert raw == response
        assert (run_dir / "trials" / "1.raw").read_bytes() == response
        assert not (run_dir / "trials" / "1.json").exists()
        return json.loads(raw)

    with patch("cassandra.research.runner.perf_counter", side_effect=[10.0, 10.5]):
        result = run_trial(store, run_dir, 1, "control", "Observe.", infer, parse)

    infer.assert_called_once_with("Observe.")
    assert result.status == TrialStatus.SUCCESS
    assert result.inference_seconds == 0.5
    assert result.observation == {"value": 42}
    assert read_result(run_dir) == result.to_dict()


@pytest.mark.parametrize(
    ("response", "parser", "status"),
    [
        ("{broken", Mock(side_effect=json.JSONDecodeError("Invalid JSON", "{broken", 1)),
         TrialStatus.SYNTAX_ERROR),
        ("{}", Mock(side_effect=TrialSchemaError("Missing value")), TrialStatus.SCHEMA_ERROR),
        ("{}", Mock(side_effect=RuntimeError("Parser bug")), TrialStatus.INTERNAL_ERROR),
    ],
)
def test_parser_failure_preserves_raw_response(trial, response, parser, status):
    store, run_dir = trial

    result = run_trial(store, run_dir, 1, "control", "Observe.", lambda _: response, parser)

    assert result.status == status
    assert result.error
    assert result.observation is None
    assert (run_dir / "trials" / "1.raw").read_bytes() == response.encode()
    assert read_result(run_dir) == result.to_dict()


@pytest.mark.parametrize(
    ("error", "status"),
    [(TimeoutError("Timed out"), TrialStatus.TRANSPORT_ERROR),
     (RuntimeError("Client bug"), TrialStatus.INTERNAL_ERROR)],
)
def test_inference_failure_saves_result_without_raw_response(trial, error, status):
    store, run_dir = trial
    parser = Mock()
    infer = Mock(side_effect=error)

    result = run_trial(store, run_dir, 1, "control", "Observe.", infer, parser)

    parser.assert_not_called()
    assert result.status == status
    assert result.error == str(error)
    assert not (run_dir / "trials" / "1.raw").exists()
    assert read_result(run_dir) == result.to_dict()


def test_raw_response_write_failure_stops_before_parsing(trial):
    store, run_dir = trial
    parser = Mock()

    with patch.object(store, "save_raw_response", side_effect=OSError("Disk unavailable")):
        with pytest.raises(OSError, match="Disk unavailable"):
            run_trial(store, run_dir, 1, "control", "Observe.", lambda _: "{}", parser)

    parser.assert_not_called()
    assert not (run_dir / "trials" / "1.json").exists()


def test_result_write_failure_propagates_and_preserves_raw_response(trial):
    store, run_dir = trial

    with patch.object(store, "save_trial_result", side_effect=OSError("Disk unavailable")):
        with pytest.raises(OSError, match="Disk unavailable"):
            run_trial(store, run_dir, 1, "control", "Observe.", lambda _: "{}", json.loads)

    assert (run_dir / "trials" / "1.raw").read_bytes() == b"{}"
    assert not (run_dir / "trials" / "1.json").exists()
