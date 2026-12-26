import glob
import json
import pathlib
import random
import re
import sys
import time
import urllib.request

URL = "http://127.0.0.1:18003/v1/chat/completions"


def source_text(seed):
    files = sorted(glob.glob("/home/jake/inference/bench/deepswe/pier/src/pier/**/*.py", recursive=True))
    random.Random(seed).shuffle(files)
    return "".join(f"# file {index}\n{pathlib.Path(name).read_text()}" for index, name in enumerate(files))


def ask(prompt):
    body = dict(model="muse-glimmer-1.5", messages=[dict(role="user", content=prompt)], max_tokens=1024)
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read())


def timing(request_id):
    time.sleep(1)
    logs = sorted(pathlib.Path("/home/jake/inference/logs").glob("muse-seppia-*.log"), key=lambda path: path.stat().st_mtime)
    pattern = rf"request id={re.escape(request_id)} .*?reused=(\d+) prefilled=(\d+) generated=(\d+) prefill_s=([\d.]+) decode_s=([\d.]+)"
    return [float(value) for value in re.search(pattern, logs[-1].read_text(errors="ignore")).groups()]


for size in [int(value) for value in sys.argv[1:]]:
    for trial in range(2):
        nonce = f"{size}-{trial}-{time.time()}"
        task = "\n\nPick the longest function above, repeat it exactly, then suggest one improvement."
        prompt = f"Run {nonce}.\n" + source_text(trial)[: int(size * 3.6)] + task
        reply = ask(prompt)
        reused, prefilled, generated, prefill_s, decode_s = timing(reply["id"])
        print(json.dumps(dict(prompt=int(reused + prefilled), reused=int(reused), generated=int(generated), prefill=round(prefilled / prefill_s), decode=round(generated / decode_s, 1))), flush=True)
