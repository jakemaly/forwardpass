import json, math
def load(path):
    rows = {}
    for line in open(path):
        if line.startswith("{"):
            row = json.loads(line)
            if row["reward"] is not None:
                rows[row["task"]] = row
    return rows
base, new = load("results.jsonl"), load("mini.jsonl")
both = sorted(base.keys() & new.keys())
if both:
    won = sum(new[t]["reward"] > base[t]["reward"] for t in both)
    lost = sum(new[t]["reward"] < base[t]["reward"] for t in both)
    n = won + lost
    p = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(won, lost) + 1)) / 2 ** n)
    for name, rows in (("opencode", base), ("mini-swe", new)):
        print(f"{name}: {sum(rows[t]['reward'] for t in both):.0f}/{len(both)} passed, mean partial {sum(rows[t]['partial'] for t in both) / len(both):.3f}")
    print(f"mini-swe only {won}, opencode only {lost}, exact McNemar p={p:.3f}")
