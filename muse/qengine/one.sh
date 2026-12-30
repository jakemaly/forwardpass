#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
task=$1 label=$2; shift 2
run=$label.$task
mounts=$(printf '[{"type":"bind","source":"%s/tools","target":"/opt/muse","read_only":true},{"type":"bind","source":"%s/sock","target":"/opt/muse-sock","read_only":true}]' "$PWD" "$PWD")
PYTHONPATH=$PWD venv/bin/pier run -p "tasks-repo/tasks/$task" --agent-import-path muse_agent:MuseOpenCode -m "local/$MODEL" --mounts-json "$mounts" --ak "run_id=$run" "$@" --agent-setup-timeout-multiplier 60 -o jobs --job-name "$run" -q -y >"logs/$run.log" 2>&1
