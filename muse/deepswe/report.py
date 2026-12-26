import csv, json, math, random, re, statistics as st, sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
label = sys.argv[1] if len(sys.argv) > 1 else "main"
TARIFF = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15

ours = {}
for line in (ROOT / "results.jsonl").read_text().splitlines():
    if line.startswith("{"):
        row = json.loads(line)
        if row["label"] == label and row["reward"] is not None:
            ours[row["task"]] = row
tasks = sorted(ours)

requests = defaultdict(list)
for line in (ROOT / "requests.jsonl").read_text().splitlines():
    row = json.loads(line)
    prefix, _, task = row["run"].partition(".")
    if prefix == label and task in ours:
        requests[task].append(row)

perf = {}
for log in sorted(Path("/home/jake/inference/logs").glob("muse-seppia-*.log")):
    if log.stat().st_mtime < 1798053800:
        continue
    for m in re.finditer(r"request id=(\S+) reuse=(\S+) reused=(\d+) prefilled=(\d+) generated=(\d+) prefill_s=([\d.]+) decode_s=([\d.]+)", log.read_text(errors="ignore")):
        perf[m[1]] = dict(reuse=m[2], reused=int(m[3]), prefilled=int(m[4]), generated=int(m[5]), prefill_s=float(m[6]), decode_s=float(m[7]))

power = [(float(a), float(b), int(c)) for a, b, c, *_ in csv.reader((ROOT / "power.csv").open()) if a and b.replace(".", "").isdigit()]


pauses = [(float(a), float(b)) for a, b, _ in csv.reader((ROOT / "pauses.csv").open())]


def paused(begin, end):
    return sum(max(0, min(b, end) - max(a, begin)) for a, b in pauses if b > begin and a < end)


def window_of(task):
    return json.loads(next((ROOT / "jobs" / f"{label}.{task}").glob("*/agent/timing.json")).read_text())


def energy_wh(task):
    timing = window_of(task)
    window = [p for p in power if timing["started"] <= p[0] <= timing["finished"]]
    return sum((b[0] - a[0]) * a[1] for a, b in zip(window, window[1:])) / 3600


def quantiles(values):
    values = sorted(values)
    pick = lambda q: values[min(len(values) - 1, int(q * len(values)))]
    return f"median {st.median(values):.1f}  p10 {pick(.1):.1f}  p90 {pick(.9):.1f}  mean {st.mean(values):.1f}"


passed = [ours[t]["reward"] for t in tasks]
n, p = len(tasks), st.mean(passed)
z = 1.96
centre, half = (p + z * z / 2 / n) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
print(f"{label}: {sum(passed)}/{n} = {p:.1%}  Wilson 95% [{centre - half:.1%}, {centre + half:.1%}]")
print("mean partial", round(st.mean(ours[t]["partial"] for t in tasks), 3), " all new tests passed but regression:", sum(1 for t in tasks if not ours[t]["reward"] and eval(ours[t]["f2p"]) == 1), " zero new tests:", sum(1 for t in tasks if eval(ours[t]["f2p"]) == 0))

agent = [ours[t]["agent_s"] / 60 for t in tasks]
cooling = {t: (sum(r["cool_s"] for r in requests[t]) + paused(window_of(t)["started"], window_of(t)["finished"])) / 60 for t in tasks}
out = {t: sum((r["usage"] or {}).get("completion_tokens", 0) for r in requests[t]) for t in tasks}
into = {t: sum((r["usage"] or {}).get("prompt_tokens", 0) for r in requests[t]) for t in tasks}
fresh = {t: into[t] - sum(((r["usage"] or {}).get("prompt_tokens_details") or {}).get("cached_tokens", 0) for r in requests[t]) for t in tasks}
peak = {t: max([(r["usage"] or {}).get("prompt_tokens", 0) for r in requests[t]] or [0]) for t in tasks}
energy = {t: energy_wh(t) for t in tasks}
print("agent minutes   ", quantiles(agent))
print("cooling minutes ", quantiles(cooling.values()))
print("without cooling ", quantiles([a - c for a, c in zip(agent, cooling.values())]))
print("model requests  ", quantiles([len(requests[t]) for t in tasks]))
print("output tokens   ", quantiles(out.values()))
print("input tokens    ", quantiles(into.values()))
print("uncached input  ", quantiles(fresh.values()))
print("peak context    ", quantiles(peak.values()))
print("GPU Wh          ", quantiles(energy.values()), f" -> ${st.mean(energy.values()) / 1000 * TARIFF:.4f}/task at ${TARIFF}/kWh, ${sum(energy.values()) / 1000 * TARIFF / max(1, sum(passed)):.4f}/solved")

rows = [(r, perf[r["id"]]) for t in tasks for r in requests[t] if r["id"] in perf]
for r, q in rows:
    begin = r["received"] + r["cool_s"]
    first = begin + q["prefill_s"]
    q["prefill_s"], q["decode_s"] = max(1e-3, q["prefill_s"] - paused(begin, first)), max(1e-3, q["decode_s"] - paused(first, first + q["decode_s"]))
print(f"\nengine-timed requests {len(rows)}; cache hit {sum(q['reused'] for _, q in rows) / max(1, sum(q['reused'] + q['prefilled'] for _, q in rows)):.1%}")
print("prefill tok/s overall", round(sum(q["prefilled"] for _, q in rows) / sum(q["prefill_s"] for _, q in rows)), " decode tok/s overall", round(sum(q["generated"] for _, q in rows) / sum(q["decode_s"] for _, q in rows), 1))
total_prefill, total_decode, total_agent = sum(q["prefill_s"] for _, q in rows), sum(q["decode_s"] for _, q in rows), sum(agent) * 60
print(f"where agent time goes: prefill {total_prefill / total_agent:.0%}  decode {total_decode / total_agent:.0%}  cooling {sum(cooling.values()) * 60 / total_agent:.0%}  tools and harness {1 - (total_prefill + total_decode + sum(cooling.values()) * 60) / total_agent:.0%}")
print("context     n   prefill(>=1K new)  decode(>=64 out)  time to first token")
for low, high in ((0, 16), (16, 32), (32, 64), (64, 96), (96, 131)):
    group = [q for r, q in rows if low * 1000 <= q["reused"] + q["prefilled"] < high * 1000]
    fills = [q["prefilled"] / q["prefill_s"] for q in group if q["prefilled"] >= 1000 and q["prefill_s"]]
    speeds = [q["generated"] / q["decode_s"] for q in group if q["generated"] >= 64 and q["decode_s"]]
    if fills and speeds:
        print(f"{low:3}-{high:3}K {len(group):5}  {st.median(fills):10.0f}       {st.median(speeds):10.1f}         {st.median(q['prefill_s'] for q in group):.2f}s")
flags = [(r["run"], r["finish"], r["leak"], r["error"][:120]) for t in tasks for r in requests[t] if r["leak"] or r["error"] or r["finish"] not in ("stop", "tool_calls")]
print("anomalies", len(flags), flags[:12])

board = defaultdict(lambda: defaultdict(list))
for row in json.loads((ROOT / "trials.json").read_text())["rows"]:
    if row["included_in_score"] and row["score_value"] is not None and row["task_name"] in ours:
        board[row["config"]][row["task_name"]].append(row)
table = [("** MUSE LOCAL **", p, None, None, st.median(agent), st.median(out.values()), st.mean(energy.values()) / 1000 * TARIFF)]
rng = random.Random(1)
for config, by_task in board.items():
    shared = [t for t in tasks if t in by_task]
    means = {t: st.mean(r["score_value"] for r in by_task[t]) for t in shared}
    diffs = [ours[t]["reward"] - means[t] for t in shared]
    boots = sorted(st.mean(rng.choices(diffs, k=len(diffs))) for _ in range(1000))
    flat = [r for t in shared for r in by_task[t]]
    costs = [r["cost_usd"] for r in flat if r["cost_usd"] is not None]
    table.append((config.replace("mini_swe_agent_", ""), st.mean(means.values()), boots[25], boots[974], st.median(r["agent_duration_seconds"] for r in flat if r["agent_duration_seconds"]) / 60, st.median(r["n_output_tokens"] or 0 for r in flat), st.mean(costs) if costs else float("nan")))
print(f"\nSAME {n} TASKS  (diff = ours minus theirs, 95% paired bootstrap)")
for name, score, lo, hi, minutes, tokens, cost in sorted(table, key=lambda r: -r[1]):
    diff = "" if lo is None else f"[{lo:+.0%}, {hi:+.0%}]"
    print(f"{name:42}{score:7.1%} {diff:>16} {minutes:6.1f} min {tokens:8.0f} tok ${cost:.4f}")
