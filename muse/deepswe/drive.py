import json, random, statistics, subprocess, sys, threading, time, tomllib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent
TASKS = ROOT / "tasks-repo/tasks"


def balanced_order():
    scores = defaultdict(list)
    for row in json.loads((ROOT / "trials.json").read_text())["rows"]:
        if row["included_in_score"] and row["score_value"] is not None:
            scores[row["task_name"]].append(row["score_value"])
    ranked = sorted(scores, key=lambda name: statistics.mean(scores[name]))
    rng = random.Random(20261223)
    strata = [ranked[i:i + 12] for i in range(0, len(ranked), 12)]
    for stratum in strata:
        rng.shuffle(stratum)
    order = []
    while any(strata):
        rng.shuffle(strata)
        order += [stratum.pop() for stratum in strata if stratum]
    return order


def pull(image, attempts=30, pause=60):
    for attempt in range(attempts):
        if subprocess.run(["docker", "pull", "-q", image], capture_output=True).returncode == 0:
            return True
        if attempt + 1 < attempts:
            time.sleep(pause)
    return False


def solve(task, label, extra):
    job = ROOT / "jobs" / f"{label}.{task}"
    if list(job.glob("*/verifier/reward.json")):
        return
    if job.exists():
        job.rename(job.with_name(f"broken-{int(time.time())}.{job.name}"))
    image = tomllib.loads((TASKS / task / "task.toml").read_text())["environment"]["docker_image"]
    pull(image)
    subprocess.run([str(ROOT / "one.sh"), task, label, *extra])
    subprocess.run(["docker", "rmi", image], capture_output=True)
    rewards = list(job.glob("*/verifier/reward.json"))
    reward = json.loads(rewards[0].read_text()) if rewards else None
    timing = [json.loads(path.read_text()) for path in job.glob("*/agent/timing.json")]
    seconds = round(timing[0]["finished"] - timing[0]["started"]) if timing else None
    print(json.dumps(dict(label=label, task=task, reward=reward and reward["reward"], partial=reward and round(reward["partial"], 3), f2p=reward and f'{reward["f2p_passed"]}/{reward["f2p_total"]}', p2p=reward and f'{reward["p2p_passed"]}/{reward["p2p_total"]}', agent_s=seconds)), flush=True)


if __name__ == "__main__":
    label, names, *extra = sys.argv[1:]
    order = balanced_order()
    tasks = order if names == "all" else order[:int(names)] if names.isdigit() else names.split(",")
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda task: solve(task, label, extra), tasks))
    print("DONE", label, file=sys.stderr, flush=True)
