"""Verify that a tagged game log cannot reuse a different run's evidence."""

import pytest

from cassandra.environments.farmer_probe import (
    carrot_trial_source,
    parse_planting_probe,
    planting_probe_source,
    verify_carrot_trial,
)


def test_tagged_probe_selects_only_its_run():
    entity = "Entities.Carrot"
    output = (
        "CASSANDRA_PLANT:target|Entities.Carrot|Grounds.Soil|None|known|Items.Hay:512:600\n"
        "CASSANDRA_PLANT:other|Entities.Carrot|Grounds.Grassland|Grass|known\n"
    )
    assert 'CASSANDRA_PLANT:target|' in planting_probe_source(entity, run_id="target")
    state = parse_planting_probe(output, entity, run_id="target")
    assert state.ground == "Grounds.Soil"
    assert state.inventory == {"Items.Hay": 600}
    with pytest.raises(ValueError, match="No matching"):
        parse_planting_probe(output, entity, run_id="missing")


def test_carrot_trial_requires_the_requested_run_and_confirmation():
    output = (
        "CASSANDRA_PLANT_RESULT:old|Entities.Carrot|planted|Entities.Carrot\n"
        "CASSANDRA_PLANT_RESULT:new|Entities.Carrot|blocked|Entities.Carrot\n"
    )
    assert 'CASSANDRA_PLANT_RESULT:new|' in carrot_trial_source(run_id="new")
    verify_carrot_trial(output, run_id="old")
    with pytest.raises(ValueError, match="blocked"):
        verify_carrot_trial(output, run_id="new")


def test_partial_latest_tagged_record_cannot_reuse_earlier_record():
    output = (
        "CASSANDRA_PLANT_RESULT:run-1|Entities.Carrot|planted|Entities.Carrot\n"
        "CASSANDRA_PLANT_RESULT:run-1|Entities.Carrot|blo"
    )
    with pytest.raises(ValueError, match="No matching"):
        verify_carrot_trial(output, run_id="run-1")


def test_legacy_record_can_be_pasted_without_trailing_newline():
    verify_carrot_trial("CASSANDRA_PLANT_RESULT|Entities.Carrot|planted|Entities.Carrot")


def test_unsafe_run_id_is_rejected():
    with pytest.raises(ValueError, match="Run ID"):
        carrot_trial_source(run_id='bad"id')
