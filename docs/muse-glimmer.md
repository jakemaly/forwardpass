# Muse Glimmer 1.5 on one RTX 3090

Measurements from December 2026. Raw files are in [`muse/`](../muse/). Numbers come from different suites, so compare within a table, not across tables.

## Setup

| Part | Value |
|---|---|
| GPU | EVGA RTX 3090 FTW3 Ultra, 24 GB. The middle fan is dead |
| Host | i7-9700K, MSI Z390-A Pro, 2x16 GB DDR4 at 2133 MT/s, 1000 W PSU |
| Software | Ubuntu 26.04, kernel 7.0.0-48, NVIDIA 595.58.03, CUDA 13.2 |
| Kernel module | [Zagitta/gpu-unlock](https://github.com/Zagitta/gpu-unlock) 2.0.0 (third party, modifies GPU behaviour; use at your own risk) |
| Model | [mrfakename abliterated Meta-QAT INT4 Q4_K](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated-GGUF), 15.7 GB |
| Drafter, vision | [Unsloth](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF) DFlash2 Q4_K_M (1.9 GB) and mmproj (1.7 GB) |
| Engine | Seppia 0.8.3 at `580619d` plus [this patch](../muse/engine/seppia-0.8.3-rtx3090.patch) ([license](../muse/engine/SEPPIA-LICENSE)) |

Serving flags ([launcher](../muse/serve/muse-vision), [gateway](../muse/serve/demand.py)): 131,072 context, INT8 KV, 15 draft tokens, 3 batch slots, 8 checkpoint slots, 2 GB host KV parking, 512-token prefill chunks, temperature 1.0, top-p 0.95, top-k 64. The gateway unloads the model after 30 idle minutes and reloads it on the next request. The `qwen4-*` unit names are left over from the previous model.

## What the engine patch does

- Dense kernels for SM86: row-tiled INT8 tensor-core path and fused projections.
- Faster global attention and speculative verification, GPU top-k for sampled drafts.
- Restores drafter context on prompt-cache hits. Upstream zeroed it, which halved speed on nearly fully cached prompts.
- Tool-call grammar enforcement.
- Returns the model's `commentary` channel as visible content. It was returned as private reasoning. Existing parser tests pass; no dedicated test covers this change, and the patch is uncommitted in the engine worktree.

## Speed

### GPU unlock, 300 W

| Matrix multiply, FP32 accumulate | Before | After |
|---|---:|---:|
| FP16 | 71.98 TFLOP/s | 127.99 TFLOP/s |
| BF16 | 71.35 TFLOP/s | 127.55 TFLOP/s |

This is a synthetic kernel, not model speed.

### Seppia 0.8.0 vs patched 0.8.3, decode tok/s, single request

| Task | 0.8.0 | 0.8.3 |
|---|---:|---:|
| math | 181 | 201 |
| sql | 225 | 332 |
| debug | 82 | 148 |
| extract | 142 | 247 |
| code | 127 | 238 |
| edit | 204 | 351 |
| long (1,024 tokens) | 112 | 195 |
| prose | 108 | 124 |
| **Median of 16** | **121.8** | **189.4** |

Full table: [seppia-083-vs-080.txt](../muse/results/seppia-083-vs-080.txt). Speed depends heavily on how predictable the text is, because that decides how many drafted tokens are accepted.

### Cold prefill and long output

| Prompt tokens | Prefill tok/s | Decode tok/s, 1,024 tokens |
|---:|---:|---:|
| 3.4K | 1,530-1,590 | 232-465 |
| 12K | 1,560-1,670 | 121-450 |
| 37K | 1,520 | 99-111 |
| 73K | 1,310-1,330 | 69-99 |

### Real agent work (10,413 requests)

Cache hit rate 95%. Prefill 1,026 tok/s, decode 85.7 tok/s overall. Agent time: decode 57%, prefill 26%, tools and harness 12%, cooling pauses 4%.

| Context | Requests | Prefill tok/s | Decode tok/s | Time to first token |
|---|---:|---:|---:|---:|
| 0-16K | 525 | 1,305 | 221 | 1.03 s |
| 16-32K | 1,208 | 1,237 | 160 | 1.38 s |
| 32-64K | 3,491 | 1,041 | 130 | 0.89 s |
| 64-96K | 4,576 | 841 | 122 | 0.86 s |
| 96-131K | 613 | 788 | 116 | 1.04 s |

### Parallel agents (4K prompts)

| Agents | 1 | 2 | 3 | 4 | 5 | 8 |
|---|---:|---:|---:|---:|---:|---:|
| Total tok/s | 76 | 76 | 78 | 86 | 95 | 80 |
| Turns per minute | 15.2 | 15.2 | 15.6 | 17.1 | 19.0 | 16.0 |

Parallel agents add little total throughput. Two or three is the practical limit. A later run at 30K+ context showed no gain at all from 2 or 3.

## Quality checks

### Choosing the weights

| Build | Broken tool names in llama.cpp | Refusals of 8 | Mean KL to parent |
|---|---|---|---:|
| Stock Q4_K_M | 0/40 | 3 | - |
| Meta QAT INT4 | 1/40 | - | - |
| Heretic Q4_K_M | 4/25 | 0 | 0.811 |
| Heretic Q6_K | 4/19 | - | - |
| mrfakename abliterated QAT | 0/40 | 0 | 0.461 |
| Unbound abliterated QAT | 3/40 | 0 | 0.562 |

The Heretic weights garbled tool calls in both engines. When output looks corrupted, compare against llama.cpp and a stock checkpoint before blaming the engine.

### Long-context retrieval (seeded puzzles, low effort)

| Context | 4K | 16K | 32K | 64K | 96K |
|---|---:|---:|---:|---:|---:|
| Correct | 33/33 | 42/42 | 41/42 | 31/33 | 11/11 |

### Coding agents on 13 small tasks

| Harness | Passed | Median time |
|---|---:|---:|
| Pi | 13/13 | 130 s |
| OpenCode | 12/13 | 190 s |
| Claude Code | 12/13 | 170 s |
| Codex | 11/13 | 236 s |

One task is a trap with a contradictory test, and only the Pi run handled it correctly. Without it the four harnesses passed 47 of 48.

### Fidelity against llama.cpp

Same weights and token IDs, 150 positions at each depth, against llama.cpp `d5a0235` with f16 KV.

| Depth | Top-1 agreement, INT8 KV | BF16 KV |
|---|---:|---:|
| 6K | 83.1% | 87.3% |
| 40K | 81.2% | 83.3% |
| 90K | 83.2% | 87.9% |

This measures difference from llama.cpp, not which engine is more accurate. Meta trained these INT4 weights for INT8 activations, which Seppia uses. BF16 KV costs no speed or VRAM at 131K, but above 131K it does not fit with batching and prompt caching, so INT8 stays in production.

## DeepSWE v1.1

113 real software engineering tasks in offline sandboxes. OpenCode 1.19.6, `xhigh` effort, 131K context, one attempt per task, one RTX 3090.

| Metric | Value |
|---|---|
| Passed | 60/113 = 53.1% (95% interval 43.9-62.0) |
| Passed with corrected graders | 54/113 = 47.8% |
| Mean share of hidden tests passed | 0.946 |
| Agent time per task | 13.9 min median, 17.4 mean |
| Model requests per task | 78 median |
| Output tokens per task | 43.6K median |
| Peak context | 99K median |
| Electricity at $0.15/kWh | $0.0095 per task, $0.018 per solved task |

Failures are narrow: 18 of the 53 missed by at most one hidden test.

| Model, same 113 tasks ([public board](https://deepswe.datacurve.ai), mini-swe-agent) | Passed | Median time | Cost per task |
|---|---:|---:|---:|
| GPT-6 Astra xhigh | 74.1% | 16.0 min | $4.43 |
| Claude Opus 5 max | 73.8% | 30.0 min | $11.84 |
| Claude Fable 5 high | 68.7% | 15.0 min | $9.18 |
| DeepSeek V4 Flash max | 53.3% | 23.1 min | $0.10 |
| **Muse, this box** | **53.1%** | **13.9 min** | **$0.0095** |
| Claude Sonnet 5 max | 53.1% | 72.4 min | $26.40 |

The harnesses differ, so this is not a like-for-like comparison. Full list: [report-main.txt](../muse/deepswe/report-main.txt).

Meta reports 74.1% for the full-precision model with mini-swe-agent. A community leaderboard reports about 63-68% for 4-bit builds with Pi at 262K context.

### Follow-ups, stopped early

- **mini-swe-agent at 196K with the commentary fix:** stopped after 10 tasks. It passed 7; OpenCode passed 6 of the same 10. Too few to show a difference.
- **Model as judge between two patches:** right in 4 of 6 trials before being stopped. Too few to tell from chance.
- **Untested idea:** several attempts plus a selector. On public results, models near 53% would reach about 67-70% with a perfect pick from two attempts and 74-78% from three. These are upper limits, and such a score is not comparable to single-attempt results.

## Cooling

With a dead fan, sustained load throttled the card. A root service ([gpu-governor](../muse/cooling/gpu-governor.py)) now adjusts the power limit between 150 and 300 W to hold the core at 78 C and memory junction at 100 C, with a -2000 memory offset, case fans at 100% and a 95 W CPU cap. Memory temperature is the limit.

| Power limit, -2000 memory offset | Prefill tok/s | Decode tok/s |
|---|---:|---:|
| 220 W | 1,269 | 84 |
| 250 W | 1,522 | 106 |
| 300 W | 1,650 | 123 |

(+100 core offset.) Five back-to-back soaks settled at 230-245 W, core 76-77 C, memory 98-99 C. The service is enabled at boot but has not been tested through a reboot.

## What did not work

- Heretic weights (garbled tool calls).
- Restricting the draft vocabulary, INT4 drafter and several dense-kernel variants: no gain in the full model.
- Parallel agents as a speed-up.
- Undervolting, within the range tried.
- BF16 KV above 131K context.

## Reproduce

1. Clone Seppia, check out `580619d`, apply the patch, build the `sm86` preset.
2. Run [muse-fetch](../muse/serve/muse-fetch) in `~/inference/models/muse` to download and verify the weights.
3. Put the files from [`muse/serve`](../muse/serve/) in `~/inference/bin`. Paths are hard-coded to my machine, and the gateway's systemd units and web front end are not included.
4. For DeepSWE, see [`muse/deepswe`](../muse/deepswe/). It needs [Pier](https://github.com/datacurve-ai/pier), the DeepSWE task repository and offline agent builds, which are not included.

## Open items

- Commit the engine patch and add a test for the commentary routing.
- Try OpenCode 2 (2.6.7 is now installed). Every number above used 1.19.6 or earlier.
- 32 GB more RAM and XMP are still to be installed.
