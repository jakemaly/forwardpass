from datetime import datetime
import json
import statistics as s
from collections import Counter
from pathlib import Path

root = Path(__file__).parent


def read(name):
    return [
        json.loads(line) for line in (root / f"{name}.jsonl").read_text().splitlines()
    ]


def show(name, values):
    print(f"{name:20} {s.median(values):8.1f}  [{min(values):.1f}, {max(values):.1f}]")


speed = read("speed")
assert len(speed) == 80 and all(r["visible"] for r in speed)
medians = []
for task in dict.fromkeys(r["task"] for r in speed):
    group = [r for r in speed if r["task"] == task]
    assert len(group) == 5
    rates = [r["tok_s"] for r in group]
    show(task, rates)
    medians.append(s.median(rates))
print("Median of task medians", s.median(medians))
print(
    "Pooled decode",
    round(
        1000
        * sum(r["predicted_n"] for r in speed)
        / sum(r["predicted_ms"] for r in speed),
        1,
    ),
)
print(
    "Exact edits",
    sum(bool(r["correct"]) for r in speed),
    Counter(r["finish"] for r in speed),
)
for size in (4000, 14000, 42000, 84000, 96000):
    rows = [r for r in read("cold") if r["size"] == size]
    assert len(rows) == 3 and all(r["predicted_n"] == 1024 for r in rows)
    for k in ("prompt_n", "prompt_per_second", "tok_s", "ttft_s"):
        show(k, [r[k] for r in rows])

tasks = json.loads((root / "tasks.json").read_text())
for name in ("seppia", "q1", "q2"):
    group = [r for r in tasks if r["engine"] == name]
    assert len(group) == 10
    rr = read(name)
    bad = [
        r
        for r in rr
        if r["status"] != 200
        or r["closed"]
        or r["error"]
        or not r["usage"]
        or r["finish"] not in ("stop", "tool_calls")
    ]
    print(
        name,
        len(rr),
        "requests",
        len(bad),
        "abnormal",
        Counter(r["effort"] for r in rr),
    )
    valid = [r for r in rr if r["usage"]]
    out = sum(r["usage"]["completion_tokens"] for r in valid)
    inp = sum(r["usage"]["prompt_tokens"] for r in valid)
    cache = sum(r["usage"]["prompt_tokens_details"]["cached_tokens"] for r in valid)
    reasoning = sum(
        r["usage"]["completion_tokens_details"]["reasoning_tokens"] for r in valid
    )
    print(
        "reasoning",
        reasoning,
        "other",
        out - reasoning,
        "length stops",
        sum(r["finish"] == "length" for r in rr),
    )
    seconds = sum(r["agent_s"] for r in group)
    span = max(r["finished"] for r in group) - min(r["started"] for r in group)
    print(
        "passes",
        sum(r["reward"] for r in group),
        "mean min",
        round(seconds / 600, 2),
        "agent s",
        seconds,
        "out",
        out,
        "uncached",
        inp - cache,
        "cache %",
        round(100 * cache / inp, 2),
    )
    if name != "seppia":
        job_s = (
            max(datetime.fromisoformat(r["job_end"]) for r in group)
            - min(datetime.fromisoformat(r["job_start"]) for r in group)
        ).total_seconds()
        print(
            "Including setup and grading",
            round(job_s, 2),
            "s",
            round(out / job_s, 2),
            "tok/s",
        )
        print("other tok/s", round((out - reasoning) / job_s, 2))
        print("span s", round(span, 2), "wall tok/s", round(out / span, 2))
        show("first event s", [r["first_s"] for r in valid])
        show(
            "stream tok/s",
            [
                (r["usage"]["completion_tokens"] - 1) / (r["total_s"] - r["first_s"])
                for r in valid
                if r["total_s"] > r["first_s"]
            ],
        )
    if all(r["timings"] for r in valid):
        ttft = [r["timings"]["ttft_s"] for r in valid]
        print(
            "TTFT s median and p95",
            s.median(ttft),
            s.quantiles(ttft, n=20, method="inclusive")[18],
        )
        for key in ("prompt", "predicted"):
            print(
                key,
                round(
                    1000
                    * sum(r["timings"][key + "_n"] for r in valid)
                    / sum(r["timings"][key + "_ms"] for r in valid),
                    2,
                ),
            )
for task in sorted({r["task"] for r in tasks}):
    group = [r for r in tasks if r["task"] == task]
    assert len({r["checksum"] for r in group}) == 1
    print(task, *[r["reward"] for r in group])

samples = []
for line in (root / "gpu.csv").read_text().splitlines():
    timestamp, watts, temp, utilization, limit = line.split(",")
    samples.append(
        (
            datetime.strptime(timestamp, "%Y/%m/%d %H:%M:%S.%f"),
            float(watts),
            float(temp),
        )
    )
intervals = [(b[0] - a[0]).total_seconds() for a, b in zip(samples, samples[1:])]
wh = sum((a[1] + b[1]) * dt / 7200 for a, b, dt in zip(samples, samples[1:], intervals))
print(
    "GPU samples",
    len(samples),
    "max gap s",
    max(intervals),
    "peak C",
    max(a[2] for a in samples),
    "mean W",
    round(wh * 3600 / sum(intervals), 2),
    "Wh",
    round(wh, 2),
    "USD per task",
    round(wh * 0.15 / 10000, 5),
)
