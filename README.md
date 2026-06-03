# Pokemon Team Optimizer

A project that uses large-scale battle simulations to identify optimal Pokémon team compositions.

## Motivation

As a fan of strategy games, I wanted to explore whether simulation and AI could be used to discover strong Pokémon teams and generate battle tactics against different opponents.

## Features

- Team evaluation through battle simulations
- Team ranking and optimization
- Strategy generation using AI
- Scalable design for HPC execution

## Future Work

- Run simulations on NTNU HPC cluster
- Increase search space
- Improve strategy generation

## Setup

Install Python 3.11+ and then install dependencies:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run

Build a team without AI analysis:

```powershell
python src/main.py --format ou --top-n 60 --no-ai
```

Start the local web UI:

```powershell
python src/ui.py
```

Run the genetic optimizer:

```powershell
python src/optimizer.py --format vgc --generations 20 --population 20 --no-ai
```

Build a frozen optimizer dataset once, then reuse it for reproducible HPC runs:

```powershell
python src/optimizer.py --format vgc --top-n 100 --meta-teams 100 --seed 7 --freeze-dataset datasets/vgc_regma.json --build-dataset-only --no-ai
python src/optimizer.py --format vgc --dataset datasets/vgc_regma.json --population 500 --generations 200 --checkpoint-dir runs/job_1 --checkpoint-every 10 --no-ai
```

Resume from a saved checkpoint:

```powershell
python src/optimizer.py --format vgc --dataset datasets/vgc_regma.json --resume-checkpoint runs/job_1/checkpoint_gen_0100.json --generations 200 --checkpoint-dir runs/job_1 --no-ai
```

Ollama analysis is enabled by default in `src/main.py`. Use `--no-ai` if Ollama is not installed or running.

## Project Layout

- `src/main.py` - simple team builder CLI
- `src/ui.py` - local web UI
- `src/optimizer.py` - genetic optimizer for teams
- `src/legality.py` - format legality checks
- `src/fetcher.py` - Smogon and PokeAPI data fetching with local cache
- `src/analyzer.py` - team analysis and reporting
- `src/builder.py` - greedy team builder
- `src/bring_selector.py` - VGC bring-4 selection
- `data/cache/` - generated/cache data, ignored by git
