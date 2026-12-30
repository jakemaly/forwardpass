#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export MODEL=${MODEL:-muse-glimmer-1.5}
export LITELLM_LOCAL_MODEL_COST_MAP=True
mkdir -p logs
flock -n run.lock venv/bin/python drive.py | tee -a "$([ "${DRY_RUN:-0}" = 1 ] && echo dry || echo results).jsonl"
