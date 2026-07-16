#!/usr/bin/env bash
# Download DavidAU Qwen3.6-27B Heretic NEO-CODE Di-IMatrix MAX Q4_K_M GGUF.
#
# Usage:
#   bash /home/hermes/llama/scripts/download-heretic-neo-code.sh

set -euo pipefail

MODEL_DIR="/home/hermes/llama/models/heretic-neo-code-q4km"
REPO="DavidAU/Qwen3.6-27B-Heretic-Uncensored-FINETUNE-NEO-CODE-Di-IMatrix-MAX-GGUF"
MODEL_FILE="Qwen3.6-27B-NEO-CODE-HERE-2T-OT-Q4_K_M.gguf"

echo "=== 1. Ensuring environment is ready ==="
if command -v hf >/dev/null 2>&1; then
  HF_CMD="hf"
  echo "✓ Found 'hf' CLI. Using it for download."
else
  HF_CMD="huggingface-cli"
  if ! command -v huggingface-cli >/dev/null 2>&1; then
    echo "huggingface-cli not found. Installing huggingface_hub[cli] via pip3..."
    python3 -m pip install --user "huggingface_hub[cli]" --break-system-packages
    export PATH="${HOME}/.local/bin:${PATH}"
    if ! command -v huggingface-cli >/dev/null 2>&1; then
      echo "Error: huggingface-cli still not found in PATH after installation." >&2
      exit 1
    fi
  fi
  echo "✓ huggingface-cli is available: $(which huggingface-cli)"
fi

echo "=== 2. Creating Heretic NEO-CODE models directory ==="
mkdir -p "${MODEL_DIR}"

echo "=== 3. Downloading Heretic NEO-CODE Q4_K_M model (~17 GB) ==="
"${HF_CMD}" download "${REPO}" "${MODEL_FILE}" \
  --local-dir "${MODEL_DIR}"

echo "=== 4. Verification ==="
echo "Checking model file in ${MODEL_DIR}:"
ls -lh "${MODEL_DIR}"

if [[ -f "${MODEL_DIR}/${MODEL_FILE}" ]]; then
  echo "✓ Heretic NEO-CODE model successfully downloaded to ${MODEL_DIR}/${MODEL_FILE}."
else
  echo "✗ Error: Model file missing at ${MODEL_DIR}/${MODEL_FILE}" >&2
  exit 1
fi
