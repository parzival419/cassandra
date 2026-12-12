## Inspect a complete saved script

The game writes its scripts as Python files under
`%USERPROFILE%\AppData\LocalLow\TheFarmerWasReplaced\TheFarmerWasReplaced\Saves`.
From the repository root, select the save folder and create a local snapshot:

```powershell
$save = "$env:USERPROFILE\AppData\LocalLow\TheFarmerWasReplaced\TheFarmerWasReplaced\Saves\Save0"
python -m cassandra.environments.farmer_source $save artifacts/farmer/source/main-snapshot.py
```

The command copies the on-disk version of `main.py` and reports its line count
and SHA-256. Use `--script other.py` for another script and a fresh destination
for each snapshot. Open the snapshot in any text editor.

## Read the game rules

```powershell
python -m cassandra.environments.farmer_rules
```

This command emits the item catalog, crop requirements, and core mechanics as
JSON. The entries summarize the installed game's generated `__builtins__.py`.
Use `planting_blockers()` from the same module to check a proposed planting
action against observed ground, occupancy, cost, and inventory. A clear
preflight still requires checking the actual return from `plant()`.

`build_farmer_execution_cycle(executor, observe_planting)` in
`cassandra.environments.farmer_execution` adds the catalog to action requests.
For an action with type `plant`, set `metadata["entity"]` to the canonical game
name, such as `Entities.Pumpkin`. The observation callback supplies the target
tile state, current cost, and inventory. A blocked action records its reasons and
stops before the executor is called. The live game adapter must supply this
structured evidence before a planting action can reach an executor.
