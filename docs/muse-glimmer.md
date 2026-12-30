# Muse Glimmer 1.5 on one RTX 3090

Measurements from December 2026. Raw files are in [`muse/`](../muse/). Numbers come from different suites, so compare within a table, not across tables.

## QEngine and OpenCode 2.7.0 · December 29, 2026

The live endpoint serves Muse Glimmer 1.5 30B abliterated INT4 on one RTX 3090. [QEngine](https://github.com/bpx03/QEngine/tree/f74809090e9e000db07043d25135a98cf2bcd2be) uses the INT4 assistant, eight slots, a 262,144-token limit per conversation, one prompt round and 2,048-token prefill chunks. The [local patch](../muse/qengine/glimmer.patch) preserves literal `<|` text. The gateway admits six active or pending requests. The agent harness kept the previous 131,072-token context budget, 32,000-token output limit and `xhigh` reasoning effort.

### One request at a time

| Measure | Seppia 0.8.3 | QEngine |
|---|---:|---:|
| Median across 16 prompts, tok/s | 189.4 | 286.6 |
| Total output divided by total decode time, tok/s | 156.9 | 206.4 |
| Exact LRU cache edits | 3/3 | 5/5 |

The first row takes the median for each prompt, then the median of those 16 rates. Seppia had three passes and QEngine had five. The five individual QEngine suite medians ranged from 195.7 to 287.4 tok/s. Disk contention was highest at the start. All 80 requests produced visible content. The ten long generations hit their 1,024-token cap. Only the deterministic edit has an exact correctness check. These are historical comparisons between deployed configurations.

### Reading new source code

| New tokens | Prefill tok/s, median (range) | Median first token | Median decode tok/s |
|---|---:|---:|---:|
| 3,071–3,431 | 3,714 (3,594–3,782) | 0.9 s | 368 |
| 9,827–10,612 | 3,640 (3,623–3,643) | 2.8 s | 233 |
| 30,764–32,303 | 3,437 (3,436–3,444) | 9.3 s | 188 |
| 62,474–63,838 | 3,198 (3,194–3,200) | 19.8 s | 152 |
| 71,790–73,347 | 3,157 (3,017–3,159) | 22.8 s | 157 |

Three shuffled Pier source prompts per size, each with a distinct prefix and 1,024 output tokens. Prefill excludes 46–146 reused template tokens. For the two closest long prompts, total input lengths matched the [Seppia runs](../muse/deepswe/speed.jsonl) within one token. QEngine read them at 3,017 and 3,157 tok/s versus 1,326 and 1,314 tok/s. The GPU was already loaded.


### Five concurrent OpenCode agents on DeepSWE v1.1

| Same ten tasks, one attempt each | Seppia + 1.19.6 | QEngine + 1.19.6 | QEngine + 2.7.0 |
|---|---:|---:|---:|
| Passing patches | 5 | 4 | 7 |
| Unattended passes | 5 | 4 | 6 |
| Mean agent minutes per task | 11.71 | 8.14 | 12.90 |
| Batch minutes including grading | Separate runs | 19.48 | 32.31 |
| All generated tok/s over batch | — | 338.0 | 317.0 |
| Excluding reasoning, tok/s over batch | — | 147.6 | 121.3 |
| Generated tokens | 419,036 | 395,083 | 614,367 |
| Reasoning tokens | 230,587 | 222,510 | 379,286 |
| Uncached input tokens | 1,726,434 | 1,013,444 | 1,368,064 |
| Prompt cache hit rate | 95.59% | 97.18% | 97.46% |

The new run produced more passing patches but took 66% longer. The observed rates were 13.0 passing patches per hour including SQLite, 11.1 counting only unattended passes over the same elapsed time and 12.3 in the earlier QEngine batch. The ranking depends on how SQLite is counted. With one run on ten selected tasks, there is no clear winner for unattended throughput.

The historical subset selected five Seppia passes and five failures from tasks that took 5–16 minutes, favoring small Docker images. All three runs used identical task checksums and original graders. The earlier QEngine batch used a direct connection. The new one went through the live gateway. The comparison combines client, gateway, sampling and machine load. The full 113-task Seppia score below is historical.

**Reliability.** Of 762 requests, seven received HTTP 429 when the gateway reached its six-request limit. Both affected agents resumed. Two of the 755 completions hit the 32,000-token cap, each with 31,997 reasoning tokens. Median engine time to first token was 0.126 s, p95 5.22 s. Summing tokens and dividing by summed per-request phase times gives 2,711 tok/s prefill and 100.2 tok/s decode. These times overlap across agents. Batch rates above use the first job start through the last grader finish.

**SQLite.** OpenCode waited for an in-memory backup inside an open write transaction after committing its answer. I reproduced the hang and terminated that background experiment after 15 minutes. The patch before intervention and the graded artifact had identical SHA-256 `90db48ba89f0d91fe22ca1501df87e50e5547fb7b02bc216894a8d0e450789fb`. It passed 60 new and 1,038 regression tests. No model edits were made by the operator.

**Failures.** Bandit missed one of 66 new tests. Termenv missed three of 35. Go-critic missed one of three and broke one of 16 regression tests. [Per-task results](../muse/qengine/tasks.json) include test counts and elapsed time.

**Power.** The 3090 averaged 276 W and peaked at 68°C. Integrating 971 board-power samples gives 148.8 Wh for ten jobs, about $0.0022 per task at $0.15/kWh. This excludes the rest of the computer.


### Reproduction and measurements

[Measurements and scripts](../muse/qengine/) include the prompt fixtures, per-request counters and grader outcomes. The old Seppia and QEngine runs are labeled `seppia` and `q1`. The new gateway run is `q2`. Request logs omit prompt and response bodies.

Run from `muse/qengine` with the gateway on localhost port 8003. Use [Pier](https://github.com/datacurve-ai/pier/tree/b26211ed2bbee6d145f6b8c5b80e39f18b296f08) for the source prompts.

```bash
python3 report.py
python3 speed.py > new-speed.jsonl
python3 cold.py /path/to/pier > new-cold.jsonl
```

For the agent test, use a fresh directory with the harness files and Docker. Check out [DeepSWE](https://github.com/datacurve-ai/deep-swe/tree/0b9fabbb63b9104d678fe965e1632f2dd9eaa2ea) as `tasks-repo`, install the pinned Pier checkout in `venv` and pull the images in column five of `tasks.tsv`. Compile `cc -O2 -static relay.c -o tools/relay` after creating `tools`. Place the Linux x64 binary from [OpenCode 2.7.0](https://github.com/anomalyco/opencode/releases/tag/v2.7.0) at `tools/opencode`. The release tarball SHA-256 was `da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60`. Run `bash run.sh` once. The harness runs five isolated workers with network access disabled and a local relay for inference. It appends to `requests.jsonl` and `results.jsonl`. The reported run used the existing local installs. A clean installation has not been tested.

### Full DeepSWE v1.1 run with OpenCode 2.7.0

All 113 tasks ran once with the original task bundles and graders. The task checksums match the December Seppia run. Both configurations used the same Muse weights and `xhigh` effort. The Seppia run used OpenCode 1.19.6 directly; this run used OpenCode 2.7.0 through the six-request local gateway. Results and per-task paired outcomes are in [`full113-paired.json`](../muse/qengine/full113-paired.json). The two first-attempt Web Search permission errors were rerun separately after removing unavailable interactive tools. Retry results are recorded separately and do not replace first attempts in the score.

| Measure | Seppia + OpenCode 1.19.6 | QEngine + OpenCode 2.7.0 |
|---|---:|---:|
| Original grader passes | 60/113 (53.1%) | 67/113 (59.3%) |
| Corrected grader passes | 54/113 (47.8%) | 60/113 (53.1%) |
| Matched wins / losses, original | — | 24 / 17, exact paired p=0.349 |
| Matched wins / losses, corrected | — | 21 / 15, exact paired p=0.405 |
| Median / mean agent minutes | 13.9 / 17.4 | 14.7 / 21.0 |

The paired score differences are inconclusive. Two OpenCode workers hit their three-hour limit without patches. Two others stopped on Web Search permission requests and their first attempts scored zero. Separate retries passed both graders, bringing the retry-inclusive original score to 68/113 and corrected score to 62/113. The gateway returned 207 HTTP 429 responses across the run. Requests retried successfully. The GPU averaged approximately 276 W during recorded samples. See [`full113-gpu.csv`](../muse/qengine/full113-gpu.csv), [`full113-results.jsonl`](../muse/qengine/full113-results.jsonl), and [`full113-retries.jsonl`](../muse/qengine/full113-retries.jsonl).

## Previous Seppia setup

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
- OpenCode 2 was tested in the QEngine update above. The Seppia measurements used 1.19.6 or earlier.
- 32 GB more RAM and XMP are still to be installed.
