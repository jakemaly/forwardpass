import glob
import json
import pathlib
import random
import sys
import time
import urllib.request

URL = "http://127.0.0.1:8003/v1/chat/completions"


def source_text(seed):
    files = sorted(glob.glob(f"{sys.argv[1]}/src/pier/**/*.py", recursive=True))
    random.Random(seed).shuffle(files)
    return "".join(
        f"# file {index}\n{pathlib.Path(name).read_text()}"
        for index, name in enumerate(files)
    )


def ask(prompt):
    body = dict(
        model="muse-glimmer-1.5",
        messages=[dict(role="user", content=prompt)],
        max_tokens=1024,
    )
    request = urllib.request.Request(
        URL, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read())


for size in [4000, 14000, 42000, 84000, 96000]:
    for trial in range(3):
        task = "\n\nPick the longest function above, repeat it exactly, then suggest one improvement."
        prompt = (
            f"Run {size}-{trial}-{time.time()}.\n"
            + source_text(trial)[: int(size * 3.6)]
            + task
        )
        reply = ask(prompt)
        print(
            json.dumps(
                dict(
                    size=size,
                    trial=trial,
                    finish=reply["choices"][0]["finish_reason"],
                    **reply["timings"],
                )
            ),
            flush=True,
        )
