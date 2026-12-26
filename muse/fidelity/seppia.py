import json, sys, time
from probe import post, SPAN
ids = json.load(open("ids.json"))
reference = json.load(open("llama.json"))
rows, started = {}, time.time()
for start, ref in reference.items():
    start = int(start)
    rows[start] = []
    for i in range(SPAN):
        out = post(18013, "/v1/completions", {"model": "muse-glimmer-1.5", "prompt": ids[:start + i], "max_tokens": 1, "temperature": 0, "logprobs": 5})
        rows[start].append((out["choices"][0]["logprobs"]["top_logprobs"] or [{}])[0])
    print(start, "done", round(time.time() - started), flush=True)
json.dump(rows, open(sys.argv[1], "w"))
