"""Tests for persistent research trials."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import pytest

from cassandra.research.models import TrialResult, TrialStatus
from cassandra.research.store import TrialStore


@pytest.fixture
def store(tmp_path):
    return TrialStore(tmp_path / "research")


@pytest.fixture
def run_dir(store):
    return store.create_run({}, {})


def test_create_run_snapshots_inputs_in_unique_directories(store):
    config = {"model": "test", "options": {"seed": 42}}
    prompts = {"control": "Observe café.\r\nReport changes.\n"}

    first = store.create_run(config, prompts)
    second = store.create_run(config, prompts)

    assert first != second
    for run in (first, second):
        assert json.loads((run / "config.json").read_text(encoding="utf-8")) == config
        assert json.loads((run / "prompts.json").read_text(encoding="utf-8")) == prompts


@pytest.mark.parametrize("response", ['{broken café\r\n', b"\xff\r\n"])
def test_save_raw_response_before_result(store, run_dir, response):
    path = store.save_raw_response(run_dir, 1, response)

    expected = response.encode("utf-8") if isinstance(response, str) else response
    assert path.read_bytes() == expected
    assert list((run_dir / "trials").iterdir()) == [path]


@pytest.mark.parametrize("status", list(TrialStatus))
def test_save_result_immediately(store, run_dir, status):
    result = TrialResult(
        1, "control", status, 0.5,
        observation={"value": 1} if status == TrialStatus.SUCCESS else None,
        error=None if status == TrialStatus.SUCCESS else "failed",
    )
    if status != TrialStatus.TRANSPORT_ERROR:
        store.save_raw_response(run_dir, 1, "raw")

    path = store.save_trial_result(run_dir, result)

    assert json.loads(path.read_text(encoding="utf-8")) == result.to_dict()
    if status == TrialStatus.TRANSPORT_ERROR:
        assert list(path.parent.iterdir()) == [path]


def test_duplicate_saves_preserve_originals(store, run_dir):
    raw = store.save_raw_response(run_dir, 1, "original")
    result = store.save_trial_result(run_dir, TrialResult(1, "a", TrialStatus.SUCCESS, 1))
    original = result.read_bytes()

    with pytest.raises(FileExistsError):
        store.save_raw_response(run_dir, 1, "replacement")
    with pytest.raises(FileExistsError):
        store.save_trial_result(run_dir, TrialResult(1, "b", TrialStatus.SCHEMA_ERROR, 2))

    assert raw.read_bytes() == b"original"
    assert result.read_bytes() == original
    assert set(result.parent.iterdir()) == {raw, result}


def test_concurrent_result_writers_publish_only_one_result(store, run_dir):
    barrier = Barrier(2, timeout=5)
    trials = [TrialResult(1, condition, TrialStatus.SUCCESS, 1) for condition in ("a", "b")]

    def save(result):
        barrier.wait()
        try:
            return result, store.save_trial_result(run_dir, result)
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        (winner,) = [saved for saved in pool.map(save, trials) if saved is not None]

    result, path = winner
    assert json.loads(path.read_text(encoding="utf-8")) == result.to_dict()
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("failure", ["serialization", "publication"])
def test_failed_result_save_preserves_raw_and_allows_retry(store, run_dir, failure):
    raw = store.save_raw_response(run_dir, 1, b"raw")
    result = TrialResult(1, "control", TrialStatus.SUCCESS, 1)

    if failure == "serialization":
        result.observation = {"value": object()}
        with pytest.raises(TypeError):
            store.save_trial_result(run_dir, result)
        result.observation = {"value": 42}
    else:
        with patch("cassandra.research.store.os.link", side_effect=OSError("publish failed")):
            with pytest.raises(OSError, match="publish failed"):
                store.save_trial_result(run_dir, result)

    assert raw.read_bytes() == b"raw"
    assert list(raw.parent.iterdir()) == [raw]
    path = store.save_trial_result(run_dir, result)
    assert json.loads(path.read_text(encoding="utf-8")) == result.to_dict()
