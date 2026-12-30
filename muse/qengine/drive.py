import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from relay import server, SOCK

ROOT = Path(__file__).parent


def solve(task, label):
    job = ROOT / "jobs" / f"{label}.{task}"
    result = subprocess.run([str(ROOT / "one.sh"), task, label])
    rewards = list(job.glob("*/verifier/reward.json"))
    reward = json.loads(rewards[0].read_text()) if rewards else None
    timing = [json.loads(path.read_text()) for path in job.glob("*/agent/timing.json")]
    seconds = round(timing[0]["finished"] - timing[0]["started"]) if timing else None
    print(
        json.dumps(
            dict(
                label=label,
                task=task,
                reward=reward and reward["reward"],
                partial=reward and round(reward["partial"], 3),
                f2p=reward and f"{reward['f2p_passed']}/{reward['f2p_total']}",
                p2p=reward and f"{reward['p2p_passed']}/{reward['p2p_total']}",
                agent_s=seconds,
            )
        ),
        flush=True,
    )

    trials = list(job.glob("*/result.json"))
    return (
        result.returncode == 0
        and reward is not None
        and len(trials) == 1
        and not json.loads(trials[0].read_text()).get("exception_info")
    )


if __name__ == "__main__":
    dry = os.getenv("DRY_RUN") == "1"
    label = ("dry" if dry else "main") + str(time.time_ns())
    tasks = [
        line.split("\t")[1] for line in (ROOT / "tasks.tsv").read_text().splitlines()
    ]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with ThreadPoolExecutor(1 if dry else int(os.getenv("AGENTS", "5"))) as pool:
            results = list(pool.map(lambda task: solve(task, label), tasks))
        raise SystemExit(0 if all(results) else 1)
    finally:
        server.shutdown()
        server.server_close()
        SOCK.unlink(missing_ok=True)
