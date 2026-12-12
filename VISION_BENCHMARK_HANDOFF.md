# Cassandra vision benchmark handoff

Branch `feature/behavioral-framework` is at local commit `f3e249d` (`feat(research): add vision benchmark and scoring`). The research path runs independently of Cassandra's production vision interpreter.

## What shipped

- `cassandra.research.smoke --image` runs a two-condition image smoke test against an explicitly configured Ollama endpoint and model. The run records the image filename and SHA-256.
- `load_vision_cases()` validates an ordered JSON manifest and reads the image bytes. `run_vision_cases()` saves each case's prompt, expected observation, condition, and image hash, then records raw responses and individual trial results through the existing harness.
- `score_vision_run()` reads saved artifacts and reports exact-match accuracy per condition. It separates incorrect predictions, failures by status, trials with only a raw response, and trials with no artifacts. Its accuracy denominator includes successful parses with correct or incorrect observations. If there are none, accuracy is `None`.

## Manifest format

```json
[
  {
    "id": "red-control",
    "condition": "control",
    "image": "red.png",
    "prompt": "Identify the dominant color. Return only JSON with one string field named color.",
    "expected": {"color": "red"}
  }
]
```

Place `red.png` alongside the manifest. IDs must be unique. Multiple cases can share a condition to aggregate their scores. When `condition` is omitted, the case ID serves as the condition. Trial files use case IDs in the schedule so individual inputs can be traced. Keep the original images available for reruns because the run stores fingerprints of the images.

## Run and score

Call `run_vision_cases(store, config, cases, repeats, infer, parse)` with cases from `load_vision_cases()`. Supply an inference callable that takes image bytes and a prompt, and a parser that returns an observation object. For Ollama, the inference callable can create an `OllamaInference(base_url, model, timeout, image=image)` and call it with the prompt. Pass the endpoint, model, and inference settings in `config` so the run records them.

Pass the returned run directory to `score_vision_run(run_dir)`. Scoring requires only the saved run directory. It makes no model requests and writes no files.

## Verification and next step

- **197 tests passed.** Benchmark tests verified incorrect-answer scoring, differentiation of failure and incomplete states, and read-only scoring.
- A live run on Mercury with `qwen3-vl:8b-instruct` correctly identified a synthetic red image in both prompt conditions. The image smoke run is `artifacts/research/run-_7be70kl`.
- The first manifest-driven baseline ran on Mercury with `qwen3-vl:8b-instruct` on December 11, 2026. It scored 8/8 in control and 8/8 in contextual, with no failed or incomplete trials. The local report is `artifacts/color-baseline-dec11.json` and the saved run is `artifacts/research-dec11/run-v4opa9vi`.

## Run the color baseline

The bundled manifest pairs each of four solid colors with the same control prompt
and a contextual prompt that adds a green example. With two repeats, the run
schedules eight trials per condition.

```powershell
python -m cassandra.research.color_benchmark experiments/vision-colors/manifest.json --base-url $env:CASSANDRA_OLLAMA_URL --model qwen3-vl:8b-instruct --repeats 2 | Tee-Object -FilePath artifacts/color-baseline.json
```

Set `CASSANDRA_OLLAMA_URL` to the reachable Ollama base URL before running.
The report includes the run directory and accuracy for each condition. Check the
failure counts alongside accuracy, which uses only successfully parsed trials.
