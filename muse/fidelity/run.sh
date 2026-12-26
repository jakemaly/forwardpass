name=$1; shift
root=$HOME/inference
systemd-run --user --collect --unit=fid-seppia --working-directory=$root --property=MemoryMax=20G --setenv=CUDA_CACHE_PATH=$root/cache/cuda --setenv=LD_LIBRARY_PATH=/usr/local/cuda/lib64 --property=StandardOutput=append:$PWD/$name.log --property=StandardError=inherit $root/engines/muse083/build/sm86/seppia serve $root/models/muse/Muse-Glimmer-1.5-30B-abliterated-INT4-Q4_K.gguf --host 127.0.0.1 --port 18013 --model-id muse-glimmer-1.5 --ctx 131072 --prefill-chunk 512 --kv-disk off "$@"
for i in $(seq 100); do curl -fs 127.0.0.1:18013/v1/models >/dev/null && break; systemctl --user is-active -q fid-seppia || { tail -20 $name.log; exit 1; }; sleep 2; done
nvidia-smi --query-gpu=memory.used --format=csv,noheader
timeout 450 /usr/bin/python3 seppia.py $name.json
systemctl --user stop fid-seppia
