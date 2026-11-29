"""Tests for running a complete research experiment."""

import json
from unittest.mock import Mock, patch

import pytest

from cassandra.research.experiment import resume_experiment, run_experiment
from cassandra.research.models import TrialResult, TrialStatus
from cassandra.research.store import TrialStore


def test_experiment_continues_after_timeout_and_summarizes_saved_results(tmp_path):
    store = TrialStore(tmp_path)
    config = {"model": "test"}
    prompts = {"control": "Observe.", "contextual": "Observe with context."}
    infer = Mock(side_effect=['{"value": 1}', TimeoutError("Timed out"),
                             '{"value": 3}', '{"value": 4}'])

    summary = run_experiment(store, config, prompts, 2, infer, json.loads)

    assert [call.args[0] for call in infer.call_args_list] == [
        "Observe.", "Observe.", "Observe with context.", "Observe with context."
    ]
    run = summary.run_dir
    assert json.loads((run / "config.json").read_text(encoding="utf-8")) == {
        "model": "test", "repeats": 2,
    }
    assert json.loads((run / "prompts.json").read_text(encoding="utf-8")) == prompts
    outcomes = []
    for trial_id in range(1, 5):
        path = run / "trials" / f"{trial_id}.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        assert result["trial_id"] == trial_id
        outcomes.append((result["condition"], result["status"]))
    assert outcomes == [
        ("control", "success"), ("control", "transport_error"),
        ("contextual", "success"), ("contextual", "success"),
    ]
    assert summary.outcome_counts == {
        "control": {TrialStatus.SUCCESS: 1, TrialStatus.TRANSPORT_ERROR: 1},
        "contextual": {TrialStatus.SUCCESS: 2},
    }
    assert {path.name for path in (run / "trials").glob("*.raw")} == {
        "1.raw", "3.raw", "4.raw",
    }


def test_experiment_stops_on_storage_failure_and_preserves_prior_artifacts(tmp_path):
    store = TrialStore(tmp_path)
    infer = Mock(return_value="{}")
    save_result = store.save_trial_result

    def fail_second_save(run_dir, result):
        if result.trial_id == 2:
            raise OSError("Disk unavailable")
        return save_result(run_dir, result)

    with patch.object(store, "save_trial_result", side_effect=fail_second_save):
        with pytest.raises(OSError, match="Disk unavailable"):
            run_experiment(store, {}, {"control": "Observe."}, 3, infer, json.loads)

    assert infer.call_count == 2
    (run,) = tmp_path.iterdir()
    assert {path.name for path in (run / "trials").iterdir()} == {
        "1.json", "1.raw", "2.raw",
    }


@pytest.mark.parametrize(
    ("prompts", "repeats"), [({}, 1), ({"control": "Observe."}, 0)]
)
def test_invalid_experiment_does_not_create_a_run(tmp_path, prompts, repeats):
    infer = Mock()

    with pytest.raises(ValueError):
        run_experiment(TrialStore(tmp_path), {}, prompts, repeats, infer, json.loads)

    infer.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_resume_reparses_raw_runs_missing_and_preserves_recorded_results(tmp_path):
    store = TrialStore(tmp_path)
    run = store.create_run({"repeats": 3}, {"control": "Observe."})
    recorded = store.save_trial_result(
        run, TrialResult(1, "control", TrialStatus.TRANSPORT_ERROR, 1, error="offline"),
    )
    raw = store.save_raw_response(run, 2, '{"value": 2}')
    original_result, original_raw = recorded.read_bytes(), raw.read_bytes()
    infer = Mock(return_value='{"value": 3}')
    parse = Mock(side_effect=json.loads)

    summary = resume_experiment(store, run, infer, parse)

    infer.assert_called_once_with("Observe.")
    assert [call.args[0] for call in parse.call_args_list] == [
        b'{"value": 2}', '{"value": 3}',
    ]
    assert summary.run_dir == run
    assert summary.outcome_counts == {
        "control": {TrialStatus.TRANSPORT_ERROR: 1, TrialStatus.SUCCESS: 2},
    }
    assert recorded.read_bytes() == original_result
    assert raw.read_bytes() == original_raw
    recovered = json.loads((run / "trials" / "2.json").read_bytes())
    assert recovered["observation"] == {"value": 2}
    assert recovered["inference_seconds"] == 0.0

    infer.reset_mock()
    parse.reset_mock()
    assert resume_experiment(store, run, infer, parse) == summary
    infer.assert_not_called()
    parse.assert_not_called()


def test_resume_stops_on_failed_recovery_write(tmp_path):
    store = TrialStore(tmp_path)
    run = store.create_run({"repeats": 2}, {"control": "Observe."})
    raw = store.save_raw_response(run, 1, "{invalid")
    infer = Mock()

    with patch.object(store, "save_trial_result", side_effect=OSError("Disk unavailable")):
        with pytest.raises(OSError, match="Disk unavailable"):
            resume_experiment(store, run, infer, json.loads)

    infer.assert_not_called()
    assert raw.read_bytes() == b"{invalid"
    summary = resume_experiment(store, run, lambda _: "{}", json.loads)
    assert summary.outcome_counts == {
        "control": {TrialStatus.SYNTAX_ERROR: 1, TrialStatus.SUCCESS: 1},
    }
