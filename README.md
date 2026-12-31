# Project Metis

Modular Age of Empires II: Definitive Edition AI transpiler and post-game coaching suite.

Write once in typed Python and YAML, then compile to linted `.per`/`.ai` scripts—without hand-editing thousands of Lisp parentheses or manually tracking integer goal and timer IDs.

## Architecture

![Project Metis architecture](docs/architecture.svg)

`metis build` compiles a profile into AI scripts. `metis analyze` turns a recorded game into a coaching card.

### Layout

```text
metis/
├── configs/
│   ├── core_macro.yaml         # Shared eco ratios, housing rules, age-up baselines
│   └── personalities/          # Coach and historical general doctrine profiles
├── src/
│   ├── compiler/               # IR, deterministic ID allocator, emitter/linter, CLI
│   ├── modules/                # Macro, scouting, military, DUC, and chat bus kernels
│   ├── analyzer/               # Offline .aoe2record parser, metrics, coaching reports
│   └── contender/              # AI-vs-AI match runner and ladder
├── tests/                      # Deterministic unit and syntax-lint tests
└── dist/                       # Compiled .per / .ai build artifacts (gitignored)
```

## Quickstart

```bash
uv sync --extra dev
uv run pytest
```

### Deployment Path

Set the `METIS_AOE2_AI_DIR` environment variable to your local AoE2: DE AI directory:

```bash
export METIS_AOE2_AI_DIR="/path/to/AoE2DE/resources/_common/ai"
metis build coach_kids --deploy
```

Or pass `--deploy-dir` explicitly per command.

## Phase 4 — Contender Engine CLI

### Benchmark Profiles

Run AI-vs-AI benchmark matches between two or more profiles:

```bash
# Benchmark two profiles with mock runner (offline simulation)
uv run metis benchmark hannibal caesar --rounds 2 --runner mock

# Benchmark with replay directory runner
uv run metis benchmark hannibal caesar agrippa --runner replay-dir --replay-dir ./replays

# Custom output directory
uv run metis benchmark coach_kids coach_adult --output-dir dist/benchmark_results
```

### Tune Profiles

Evolve hyperparameters for a base profile using the Contender Tuner:

```bash
# Tune hannibal profile with default settings
uv run metis tune hannibal --generations 5 --population 3 --runner mock

# Tune with custom tuning space and seed
uv run metis tune caesar --space configs/tuning_space.yaml --seed 123 --generations 10

# Output tuned profile to specific directory
uv run metis tune agrippa --output-dir dist/tuned_profiles
```

The `tune` command writes:
- `<profile>_tuned.yaml` — The winning tuned profile configuration
- `tuning_summary.md` — Score history and tuning metadata

## Roadmap

1. **Phase 1 — Compiler & Coach v0:** IR, ID allocator, `.per`/`.ai` emitter & linter, CLI, macro kernel, milestone-gated chat bus, and `coach_kids` / `coach_adult` profiles.
2. **Phase 2 — Replay Analyzer:** Ingest `.aoe2record` files and emit post-game Markdown coaching cards.
3. **Phase 3 — Historical Generals:** `duc.py` control groups and `hannibal`, `caesar`, and `agrippa` doctrines.
4. **Phase 4 — Contender Engine:** Automated AI-vs-AI benchmarking and parameter tuning.
