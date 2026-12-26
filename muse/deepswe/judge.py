import glob, json, sys, tomllib, urllib.request
from concurrent.futures import ThreadPoolExecutor
def rewards(path):
    return {row["task"]: row["reward"] for row in map(json.loads, open(path)) if row["reward"] is not None}
def patch(label, task):
    return open(glob.glob(f"jobs/{label}.{task}/*/artifacts/model.patch")[0], errors="replace").read()[:80000]
def ask(task, first, second):
    spec = open(f"tasks-repo/tasks/{task}/instruction.md").read()
    prompt = f"Two engineers implemented the same task. Exactly one patch passes a hidden test suite that checks every requirement, including edge cases; the other fails it. Check each requirement in the task against both patches, then end with exactly 'ANSWER: A' or 'ANSWER: B'.\n\n<task>\n{spec}\n</task>\n\n<patch_A>\n{first}\n</patch_A>\n\n<patch_B>\n{second}\n</patch_B>"
    body = {"model": "muse-glimmer-1.5", "messages": [{"role": "user", "content": prompt}], "max_tokens": 16000, "reasoning_effort": "high"}
    request = urllib.request.Request("http://127.0.0.1:18013/v1/chat/completions", data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    text = json.load(urllib.request.urlopen(request, timeout=900))["choices"][0]["message"].get("content") or ""
    return text.rsplit("ANSWER:", 1)[-1].strip()[:1] if "ANSWER:" in text else "?"
base, new = rewards("results.jsonl"), rewards("mini.jsonl")
correct = total = 0
for task in sorted(base.keys() & new.keys()):
    if base[task] == new[task]:
        continue
    good, bad = ("main", "mini") if base[task] > new[task] else ("mini", "main")
    picks = [ask(task, patch(good, task), patch(bad, task)) == "A", ask(task, patch(bad, task), patch(good, task)) == "B"]
    correct += sum(picks)
    total += 2
    print(task, "right in", sum(picks), "of 2 orders", flush=True)
print(f"judge correct {correct}/{total}")
