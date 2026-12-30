# Muse Glimmer 1.5

RTX 3090 setup for Muse Glimmer 1.5 30B abliterated INT4, served by QEngine with an INT4 assistant.
Key things that helped: `gpu-unlock`, custom kernels, custom patched inference engines, and hill-climbing w. Opus 5.6 and 6.3 Astra

## Runtime

- Context: 262,144 tokens per conversation
- Engine slots: 8
- Gateway requests: 6
- Prefill: one prompt round, 2,048-token chunks
- Idle unload: 30 minutes

The launcher and gateway are in [`muse/serve`](muse/serve). GPU cooling control is in [`muse/cooling`](muse/cooling).

## Benchmark

OpenCode 2.7.0, five concurrent agents, DeepSWE v1.1, one attempt per task.

| Measure | Result |
|---|---:|
| Original grader | 67/113 |
| Corrected grader | 60/113 |
| Seppia 0.8.3 baseline, original grader | 60/113 |
| Seppia baseline, corrected grader | 54/113 |
| Median single-request decode | 286.6 tok/s |
| Cold prefill at 63K tokens | 3,198 tok/s |

Paired outcomes and full-run records are in [`muse/qengine`](muse/qengine).
