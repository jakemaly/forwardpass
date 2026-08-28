#!/usr/bin/env bash
# Stop the Heretic NEO-CODE llama-server service and restore primary MTP.
set -euo pipefail

ROOT="/home/hermes/llama"
UNIT_NAME="llama-server-heretic-neo-code"

echo "Stopping ${UNIT_NAME}..."
sudo systemctl stop "${UNIT_NAME}.service" 2>/dev/null || true
echo "✓ ${UNIT_NAME} stopped."

echo "Restarting primary llama-server (Qwen3.8)..."
sudo systemctl start llama-server.service

LLAMA_URL="http://127.0.0.1:8080"
WAIT_SECS=180
echo "⏳ Waiting for MTP server at ${LLAMA_URL} (up to ${WAIT_SECS}s) ..."
i=0
ready=0
while (( i < WAIT_SECS )); do
  if curl -sf -m 3 "${LLAMA_URL}/v1/models" >/dev/null 2>&1; then
    echo "✓ Primary Qwen3.8 server restored! (${i}s)"
    ready=1
    break
  fi
  sleep 2
  i=$((i + 2))
done

if [[ "$ready" -ne 1 ]]; then
  echo "⚠️ Primary server did not become ready within ${WAIT_SECS}s. Check: journalctl -u llama-server -n 50" >&2
  exit 1
fi
