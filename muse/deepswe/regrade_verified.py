import json
import shutil
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from drive import pull

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "regrade" / "verified"


def regrade(task):
    out = OUT / task
    done = out / "run.json"
    if done.exists() and json.loads(done.read_text())["verdict"] != "evaluation_error":
        return
    if shutil.disk_usage(ROOT).free < 6e9:
        raise SystemExit("disk low")
    shutil.rmtree(out, ignore_errors=True)
    image = tomllib.loads((ROOT / "verified" / "tasks" / task / "task.toml").read_text())["environment"]["docker_image"]
    pull(image, attempts=10)
    patch = next((ROOT / "jobs" / f"main.{task}").glob("*/artifacts/model.patch"))
    subprocess.run([sys.executable, str(ROOT / "verified" / "tools" / "run.py"), task, "candidate", "--patch", str(patch), "--output", str(out)], capture_output=True)
    subprocess.run(["docker", "rmi", image], capture_output=True)
    print(task, json.loads(done.read_text())["verdict"] if done.exists() else "no result", flush=True)


if __name__ == "__main__":
    tasks = sorted(path.name for path in (ROOT / "tasks-repo" / "tasks").iterdir() if path.is_dir())
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(regrade, tasks))
    print("DONE", flush=True)
