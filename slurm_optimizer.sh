#!/bin/bash
#SBATCH --job-name=pokemon-optimizer
#SBATCH --output=logs/optimizer_%j.log
#SBATCH --error=logs/optimizer_%j.err
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=16G
#SBATCH --time=02:00:00

# Juster disse etter hva superdatamaskinen din tilbyr:
# --cpus-per-task: antall kjerner (32 er et godt utgangspunkt)
# --mem: minne (16G er rikelig)
# --time: maks kjøretid (HH:MM:SS)

echo "Starter Pokémon-optimizer på $SLURM_CPUS_PER_TASK kjerner"
echo "Jobb-ID: $SLURM_JOB_ID"
date

# Aktiver Python-miljøet ditt — juster stien
source ~/.bashrc
# conda activate pokemon-env   # hvis du bruker conda
# source venv/bin/activate     # hvis du bruker venv

mkdir -p logs
mkdir -p datasets

cd $SLURM_SUBMIT_DIR

FORMAT=${FORMAT:-ou}
TOP_N=${TOP_N:-100}
META_TEAMS=${META_TEAMS:-100}
DATASET=${DATASET:-datasets/${FORMAT}_top${TOP_N}_meta${META_TEAMS}.json}
CHECKPOINT_DIR=${CHECKPOINT_DIR:-runs/job_${SLURM_JOB_ID}}
RESUME_CHECKPOINT=${RESUME_CHECKPOINT:-}

if [ ! -f "$DATASET" ]; then
    echo "Bygger frozen dataset: $DATASET"
    python src/optimizer.py \
        --format $FORMAT \
        --top-n $TOP_N \
        --meta-teams $META_TEAMS \
        --max-restricted ${MAX_RESTRICTED:-0} \
        --seed ${SLURM_ARRAY_TASK_ID:-$SLURM_JOB_ID} \
        --freeze-dataset "$DATASET" \
        --build-dataset-only \
        --no-ai
fi

RESUME_ARGS=()
if [ -n "$RESUME_CHECKPOINT" ]; then
    RESUME_ARGS=(--resume-checkpoint "$RESUME_CHECKPOINT")
fi

python src/optimizer.py \
    --format $FORMAT \
    --dataset "$DATASET" \
    --population 500 \
    --generations 200 \
    --mutation-rate 0.2 \
    --workers $SLURM_CPUS_PER_TASK \
    --max-restricted ${MAX_RESTRICTED:-0} \
    --seed ${SLURM_ARRAY_TASK_ID:-$SLURM_JOB_ID} \
    --checkpoint-dir "$CHECKPOINT_DIR" \
    --checkpoint-every 10 \
    --diversity-min-diff 2 \
    "${RESUME_ARGS[@]}" \
    --no-ai

echo "Ferdig!"
date
