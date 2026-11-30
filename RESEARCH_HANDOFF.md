# Cassandra research harness handoff

Cassandra now has a persistent, environment-agnostic harness for running and inspecting behavioral AI experiments. The harness uses the Python standard library and accepts injected inference and parsing callables. The production vision interpreter was untouched.

## What shipped

- **Trial models.** `TrialResult` records the trial ID, condition, inference duration, outcome, and optional observation or error. Outcomes include success, transport error, syntax error, schema error, and internal error.
- **Persistent storage.** Each run gets a unique directory with configuration and prompt snapshots. Raw responses are saved before parsing, and trial results are written immediately as individual JSON files. Atomic publication rejects duplicate writes, including when writers race.
- **Experiment execution.** The runner executes named conditions sequentially with a fixed repeat count and unique trial IDs. It continues after recorded trial failures and stops on storage errors, preserving artifacts already written.
- **Read-only inspection.** Inspection rebuilds outcome counts by condition from disk and identifies trials with only a raw response and trials with no saved artifacts.
- **Resume.** The harness preserves recorded outcomes, reparses saved raw responses, and runs inference for trials with no saved artifacts. Recovered responses reach the parser as bytes, and their inference duration is recorded as `0.0` because the original timing is unavailable.

## Inspect a saved run

```powershell
python -m cassandra.research.inspection artifacts/research/run-EXAMPLE
```

The command prints a JSON report. Replace `run-EXAMPLE` with the actual run directory.

## Verification and Git status

- **187 tests passed** before the commit, including tests for duplicate writes, concurrent publication, storage failures, and interrupted-run recovery.
- Branch `feature/behavioral-framework`, local commit `4ff70ba` (`feat(research): add persistent behavioral experiment harness`). The commit had not been pushed at handoff.
- Atomic publication requires a filesystem that supports hard links. An interruption during run setup can leave an incomplete directory.

## Next session

Run a small end-to-end experiment with a real model using two prompt conditions and two trials per condition. Verify that the model adapter and parser work together, then inspect the saved run from the terminal. The existing automated verification used injected inference callables.
