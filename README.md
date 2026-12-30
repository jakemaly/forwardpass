# Jake's AI Lab
This repository documents the learning, design and evolution of an ongoing local inference machine hosted in my bedroom. It will include write-ups on my notes and processes, sample code, configurations, and benchmarks.

## Now: Muse Glimmer 1.5 30B on one RTX 3090

Muse Glimmer 1.5 30B abliterated INT4 runs on [QEngine](https://github.com/bpx03/QEngine) with an INT4 assistant. [Full report](docs/muse-glimmer.md) · [Benchmarks and raw counters](muse/qengine/)

| Measure | Result |
|---|---:|
| Single-request decode, median of 16 prompts | 286.6 tok/s, previously 189.4 on Seppia 0.8.3 |
| New source prefill at 63K | 3,198 tok/s |
| Five OpenCode 2.7.0 agents, including setup and grading | 317 tok/s combined, 32.3 min for ten tasks |
| DeepSWE v1.1, full 113-task run with OpenCode 2.7.0 | 67/113 original, 60/113 corrected grader |
| Same tasks with QEngine and OpenCode 1.19.6 | 4/10 passed, 338 tok/s in 19.5 min |
| Context and concurrency | 262,144 tokens per conversation, eight engine slots, six gateway requests |
| GPU energy per task | 14.9 Wh, about $0.0022 at $0.15/kWh |

The full-run paired comparison and two separately recorded retries are documented in the [benchmark write-up](docs/muse-glimmer.md#full-deepswe-v11-run-with-opencode-270). The paired difference is inconclusive on 113 tasks.

The sections below explain the basics. Their examples come from the earlier Qwen and Gemma setups, whose [units](systemd/) and [scripts](scripts/) are still here.

## Switchable model units (previous llama.cpp setup)

The primary llama.cpp service was **Qwen3.8 27B UD-Q4_K_XL** ([systemd/llama-server.service](systemd/llama-server.service), froggeric v22.3, medium reasoning). Alternate models run on the same port (8080) via separate units:

| Model | Unit | Start / stop |
|---|---|---|
| Qwen3.6 27B MTP | [llama-server-qwen36-mtp.service](systemd/llama-server-qwen36-mtp.service) | `scripts/cutover-mtp.sh` |
| Gemma 4 31B QAT MTP | [llama-server-gemma4-qat-mtp.service](systemd/llama-server-gemma4-qat-mtp.service) | `scripts/start-gemma4-qat.sh` / `scripts/stop-gemma4-qat.sh` |
| Qwen3.6 27B Heretic NEO-CODE Q4_K_M | [llama-server-heretic-neo-code.service](systemd/llama-server-heretic-neo-code.service) | `scripts/start-heretic-neo-code.sh` / `scripts/stop-heretic-neo-code.sh` |

**Qwen3.8-27B** (Unsloth UD-Q4_K_XL + [froggeric v22.3](https://huggingface.co/froggeric/Qwen-Fixed-Chat-Templates)):

```bash
# Download (~17.9 GB model + chat template, one-time)
bash scripts/download-qwen38.sh
# Refresh template only (e.g. froggeric bump):
bash scripts/download-qwen38.sh --template-only

# Start primary (stops alternates, serves on :8080)
bash scripts/start-qwen38.sh
```

Agentic defaults: `--jinja` + froggeric template, `--spec-type draft-mtp --spec-draft-n-max 2 -np 1`, `reasoning_effort=medium`, thinking-mode sampling (`temp 0.6 / top_p 0.95`), q4_0 KV @ 180K. See [systemd/llama-server.service](systemd/llama-server.service).

**Heretic NEO-CODE** (DavidAU uncensored finetune, NEO-CODE Di-IMatrix MAX quant):

```bash
# Download (~17 GB, one-time)
bash scripts/download-heretic-neo-code.sh

# Start (stops primary, serves on :8080)
bash scripts/start-heretic-neo-code.sh

# Stop and restore primary
bash scripts/stop-heretic-neo-code.sh
```

## Hardware

**NVIDIA RTX 3090** (upgraded from RTX 2060)

> *Why the upgrade? The 3090 has 24GB of Video RAM (VRAM), compared to the 2060's 8GB. This makes a world of difference in terms of the model size you can fit on your hardware.*

**Intel i7-9700k, 2x16GB RAM, MSI Z390-A Pro**

> *These are important to keep in the back of the mind, but we want to keep our model running on GPU, not to offload to CPU RAM. This is because the GPU is 22.5x faster than the CPU (936 GB/s vs 41.6 GB/s).*

## Bottleneck 1: Really Big Model Weights

Large language models are pretty large. Claude Fable 5 is estimated with a size of 6T. That's 6 trillion numbers, each representing one weight tuned to influence the model's behaviour. This project now uses Muse Glimmer 1.5, with about 30 billion weights.

Without quantization, typical models use 32-bit floating point (FP32) weights. FP32 demands 4 bytes of memory, which adds up quick. Let's see what happens if we use less precise numbers, aka quantization.


| Quantization | Bytes/weight | Size   | Quality       |
| ------------ | ------------ | ------ | ------------- |
| Q4 (INT4)    | 0.5          | ~16GB  | Good          |
| Q8 (INT8)    | 1            | ~29GB  | Near-lossless |
| FP32         | 4            | ~108GB | Lossless      |


By switching to Q4, we represent our weights in INT4 (16 distinct values) rather than FP32 (4 billion distinct values). At runtime, we multiply the INT4 value by the block's scale factor to reconstitute the weight. Quantization allows for faster decoding and lower VRAM requirements, but results in less precision per weight. Now, we can fit a 27B model on our RTX 3090!

## Bottleneck 2: Really Big Context Caches

Models need to remember everything that has been said in a conversation, and that memory comes with a cost.

The [attention mechanism](https://arxiv.org/pdf/1706.03762) for LLMs uses past tokens to decide what's relevant and what isn't.  When generating a new token in sequence, it queries (Q) past tokens whose meanings are stored as a key-value (KV) pair. As we build our context windows, more tokens are added to the storage (KV cache). 

Similarly to weights, KV vectors are very precise. Using a similar quantization strategy (FP32 -> INT4) as we used for the weights, we can avoid overflowing memory and actually run large context windows.

> This setup serving Qwen3.8 27B can effectively run ~180k context windows with q4_0. I experimented with TurboQuant, but Qwen + llama.cpp has great cache efficiency with simpler quantizations.

## Bottleneck 3: Kinda Slow Generation Speeds

Language models generate tokens sequentially, known as autoregression.
 - The quick brown *[fox]* ...
 - The quick brown **fox** *[jumps]* ...
 - The quick brown **fox jumps** *[over]*  ...


This is a tad slow, so what can we do?

Imagine you wanted to write an essay, and you recruit your younger, faster brother to put the words to paper.

 Your brother is pretty capable, and he can draft the words you'd *probably* want to write much faster than you could.

 If he writes something you wouldn't at word 4, you just accept what he wrote from words 1-3, and write **>> word4** yourself. 
 
 - The quick brown *[fox jumps over ~~its~~]* ...
 - The quick brown **fox jumps over** ~~its~~  ***>> the***  *[lazy dog]* ...
 - The quick brown **fox jumps over the lazy dog** ✅ 

This is the essence of speculative decoding. Using your base model + a  draft model (smaller, faster model) allows for much faster inference since models can process multiple tokens in parallel, but only generate one at a time.

Multi-token prediction (MTP) bakes the draft model into the base model, sharing the "training knowledge". This is like instead of having your brother write your essay, you have yourself (but younger and faster) write the essay. This makes MTP a great, accurate option for local inference setups.

## Implementation
Replaced RTX 2060 with RTX 3090, installed new PSU (500W -> 1000W)

Experimented with WSL2, decided to dual-boot Linux instead

Installed inference engine ([llama.cpp](https://github.com/ggml-org/llama.cpp) for CUDA) and [downloaded model weights](https://huggingface.co), and wrote config script

Served via Tailscale for SSH from anywhere

Harnessed through [custom Pi setup](https://github.com/jakemaly/pi) for coding

## Experiments and benchmarks

A complete evaluation sweep of Qwen3.6 27B MTP and Gemma 4 31B QAT MTP. Native performance is benched using `llama-bench` (from native llama.cpp build). Agentic capability is evaluated via a 5-instance batch from the **SWE-bench Verified** suite using the `pi` coding harness (with local llama.cpp endpoints).

### 1. Native Llama-bench Performance (tokens/sec)

| Model | Size | pp512 | tg128 | pp512 @ d2000 | tg128 @ d2000 | pp512 @ d4000 | tg128 @ d4000 | pp512 @ d8000 | tg128 @ d8000 |
|---|---|---|---|---|---|---|---|---|---|
| **Qwen3.6 27B MTP** <br>`Qwen3.6-27B-Q4_K_M.gguf` | 15.92 GiB | 1453.93 ± 28.32 | 42.20 ± 0.04 | 1410.03 ± 32.21 | 41.61 ± 0.04 | 1370.06 ± 25.18 | 40.76 ± 0.06 | 1320.93 ± 25.97 | 40.08 ± 0.04 |
| **Gemma 4 31B QAT MTP** <br>`gemma-4-31B-it-qat-UD-Q4_K_XL.gguf` | 16.09 GiB | 1449.61 ± 17.87 | 40.20 ± 0.03 | 1315.79 ± 10.75 | 38.57 ± 0.06 | 1246.64 ± 13.34 | 37.63 ± 0.11 | 1082.30 ± 27.62 | 36.26 ± 0.08 |

*Benchmarked with: `-ngl 99 -fa on -ctk q4_0 -ctv q4_0`*

### 2. SWE-bench Verified Batch Evaluation (5 Instances)

To obtain a more statistically significant capability measurement and avoid single-test bias, we evaluated both models on a batch of 5 instances from the `SWE-bench Verified` suite:
1. `sympy__sympy-20590` (slots regression)
2. `sympy__sympy-24443` (permutation group homomorphism check)
3. `sympy__sympy-13974` (tensor product power evaluation)
4. `sympy__sympy-14248` (matrix symbols difference printer)
5. `sympy__sympy-13877` (matrix determinant NaN comparison Bareiss algorithm)

| Model | Total | Resolved (PASS) | Unresolved (FAIL) | Empty Patch (OOM/Timeout) | Docker Build Error |
|---|---|---|---|---|---|
| **Qwen3.6 27B MTP** | 5 | **1** (`sympy__sympy-24443`) | **1** (`sympy__sympy-13974`) | **2** (`sympy__sympy-13877`, `sympy__sympy-14248`) | **1** (`sympy__sympy-20590`) |
| **Gemma 4 31B QAT MTP** | 5 | **1** (`sympy__sympy-20590`) | **2** (`sympy__sympy-13877`, `sympy__sympy-14248`) | **0** | **2** (`sympy__sympy-13974`, `sympy__sympy-24443`) |

**Key Observations:**
* **Gemma 4 31B QAT MTP** successfully generated patches for all 5 instances without any server-side OOMs or timeouts, showing superior context management stability on the RTX 3090.
* **Qwen3.6 27B MTP** resolved `sympy__sympy-24443` correctly but hit model loading / VRAM context limits resulting in empty predictions (503 timeouts) on two instances.
* Both models struggled to completely resolve complex mathematical logic bugs where multiple files or tests are affected.
* Docker build errors were caused by intermittent IPv6 connection timeouts to Docker Hub during evaluation container image pulls on the host machine.




