#!/usr/bin/env bash
set -euo pipefail
root=/home/jake/inference
models=$root/models/muse
systemd-run --user --collect --unit=bench-engine --working-directory=$root --property=MemoryMax=20G --setenv=CUDA_CACHE_PATH=$root/cache/cuda --setenv=LD_LIBRARY_PATH=/usr/local/cuda/lib64 --property=StandardOutput=append:$root/logs/bench-engine.log --property=StandardError=inherit $root/engines/muse083/build/sm86/seppia serve $models/Muse-Glimmer-1.5-30B-abliterated-INT4-Q4_K.gguf --host 127.0.0.1 --port 18013 --model-id muse-glimmer-1.5 --ctx 196608 --drafter dflash2 --drafter-path $models/dflash-Muse-Glimmer-1.5-30B-Q4_K_M.gguf --draft-tokens 15 --max-batch 3 --checkpoint-slots 8 --kv-host-budget 2gb --kv-disk off --prefill-chunk 512 --temperature 1 --top-p 0.95 --top-k 64
for i in $(seq 100); do curl -fs 127.0.0.1:18013/v1/models >/dev/null && exit 0; sleep 2; done
exit 1
