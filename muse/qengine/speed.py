import json
import time
from pathlib import Path

import requests

fixture = json.loads(Path(__file__).with_name("prompts.json").read_text())
tasks = fixture["tasks"]


def measure(name, p, t, i, limit=1024):
    start = time.monotonic()
    response = requests.post(
        "http://127.0.0.1:8003/v1/chat/completions",
        json=dict(
            model="muse-glimmer-1.5",
            messages=[dict(role="user", content=p)],
            temperature=t,
            seed=317 + 100 * i,
            max_tokens=limit,
            reasoning_effort="low",
        ),
        timeout=200,
    )
    response.raise_for_status()
    a = response.json()
    choice = a["choices"][0]
    c = choice["message"]["content"] or ""
    row = dict(
        task=name,
        rep=i,
        wall=time.monotonic() - start,
        finish=choice["finish_reason"],
        visible=len(c),
        correct=c.strip() == fixture["expected"] if name == "edit" else None,
        **a["timings"],
    )
    print(json.dumps(row), flush=True)


for i in range(1, 6):
    for task in tasks:
        measure(*task, i)
