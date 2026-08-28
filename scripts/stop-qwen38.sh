#!/usr/bin/env bash
# Stop alternate llama-server units and restore the primary Qwen3.8 service.
set -euo pipefail

ROOT="/home/hermes/llama"

echo "Stopping alternate llama-server units..."
sudo systemctl stop llama-server-gemma4-qat-mtp.service 2>/dev/null || true
sudo systemctl stop llama-server-heretic-neo-code.service 2>/dev/null || true
sudo systemctl stop llama-server-qwen36-mtp.service 2>/dev/null || true
sudo systemctl stop llama-server-qwen38.service 2>/dev/null || true

echo "Restarting primary llama-server (Qwen3.8)..."
sudo cp "${ROOT}/systemd/llama-server.service" /etc/systemd/system/llama-server.service
sudo systemctl daemon-reload
sudo systemctl restart llama-server.service

LLAMA_URL="http://127.0.0.1:8080"
WAIT_SECS=180
echo "⏳ Waiting for primary server at ${LLAMA_URL} (up to ${WAIT_SECS}s) ..."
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
