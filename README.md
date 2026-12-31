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

## Roadmap

1. **Phase 1 — Compiler & Coach v0:** IR, ID allocator, `.per`/`.ai` emitter & linter, CLI, macro kernel, milestone-gated chat bus, and `coach_kids` / `coach_adult` profiles.
2. **Phase 2 — Replay Analyzer:** Ingest `.aoe2record` files and emit post-game Markdown coaching cards.
3. **Phase 3 — Historical Generals:** `duc.py` control groups and `hannibal`, `caesar`, and `agrippa` doctrines.
4. **Phase 4 — Contender Engine:** Automated AI-vs-AI benchmarking and parameter tuning.
