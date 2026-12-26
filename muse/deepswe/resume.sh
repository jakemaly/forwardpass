#!/usr/bin/env bash
set -euo pipefail
cd /home/jake/inference/bench/deepswe
muse start
systemctl --user is-active --quiet muse-relay || systemd-run --user --collect --unit=muse-relay --working-directory="$PWD" -p StandardError=append:"$PWD/relay.log" -E COOL=90 /usr/bin/python3 relay.py
systemctl --user is-active --quiet muse-thermal || systemd-run --user --collect --unit=muse-thermal --working-directory="$PWD" -p StandardOutput=append:"$PWD/power.csv" -p StandardError=append:"$PWD/thermal.log" /usr/bin/python3 thermal.py
sleep 2
systemd-run --user --collect --unit=muse-drive --working-directory="$PWD" -p StandardOutput=append:"$PWD/results.jsonl" -p StandardError=append:"$PWD/drive.log" /usr/bin/python3 drive.py main all
