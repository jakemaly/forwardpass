#!/usr/bin/env bash
# Download Unsloth Qwen3.8-27B UD-Q4_K_XL GGUF and froggeric fixed chat template.
# Template pin: froggeric/Qwen-Fixed-Chat-Templates root chat_template.jinja (v22.3+).
#
# Usage:
#   bash /home/hermes/llama/scripts/download-qwen38.sh
#   bash /home/hermes/llama/scripts/download-qwen38.sh --template-only

set -euo pipefail

ROOT="/home/hermes/llama"
MODEL_DIR="${ROOT}/models/qwen38-27b-ud-q4kxl"
TEMPLATE_DIR="${ROOT}/templates"
MODEL_REPO="unsloth/Qwen3.8-27B-GGUF"
MODEL_FILE="Qwen3.8-27B-UD-Q4_K_XL.gguf"
TEMPLATE_REPO="froggeric/Qwen-Fixed-Chat-Templates"
TEMPLATE_FILE="chat_template.jinja"
TEMPLATE_DST="${TEMPLATE_DIR}/qwen-fixed-chat-template.jinja"

TEMPLATE_ONLY=0
if [[ "${1:-}" == "--template-only" ]]; then
  TEMPLATE_ONLY=1
fi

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

echo "=== 2. Creating directories ==="
mkdir -p "${MODEL_DIR}"
mkdir -p "${TEMPLATE_DIR}"

if [[ "${TEMPLATE_ONLY}" -eq 0 ]]; then
  echo "=== 3. Downloading Qwen3.8-27B UD-Q4_K_XL model (~17.9 GB) ==="
  "${HF_CMD}" download "${MODEL_REPO}" "${MODEL_FILE}" \
    --local-dir "${MODEL_DIR}"
else
  echo "=== 3. Skipping model download (--template-only) ==="
fi

echo "=== 4. Downloading froggeric fixed chat template (latest) ==="
# Force refresh so we do not keep a stale v22.1 copy from an earlier download.
rm -f "${TEMPLATE_DIR}/${TEMPLATE_FILE}" "${TEMPLATE_DST}"
"${HF_CMD}" download "${TEMPLATE_REPO}" "${TEMPLATE_FILE}" \
  --local-dir "${TEMPLATE_DIR}"
cp -f "${TEMPLATE_DIR}/${TEMPLATE_FILE}" "${TEMPLATE_DST}"
if ! grep -q 'qwen3.8-froggeric-v22' "${TEMPLATE_DST}"; then
  echo "⚠ Template downloaded but version string unexpected:" >&2
  head -1 "${TEMPLATE_DST}" >&2
fi

echo "=== 5. Verification ==="
if [[ "${TEMPLATE_ONLY}" -eq 0 ]]; then
  echo "Checking model file in ${MODEL_DIR}:"
  ls -lh "${MODEL_DIR}/${MODEL_FILE}"
fi
echo "Checking template file:"
ls -lh "${TEMPLATE_DST}"
head -1 "${TEMPLATE_DST}"

if [[ -f "${TEMPLATE_DST}" ]] && { [[ "${TEMPLATE_ONLY}" -eq 1 ]] || [[ -f "${MODEL_DIR}/${MODEL_FILE}" ]]; }; then
  echo "✓ Qwen3.8 assets ready."
else
  echo "✗ Error: missing model or template file." >&2
  exit 1
fi
