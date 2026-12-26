import json, sys, time, urllib.request
def post(port, path, body):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=900))
def tokens():
    conversation = json.load(open("conversation.json"))
    prompt = post(18100, "/apply-template", conversation)["prompt"]
    ids = post(18100, "/tokenize", {"content": prompt, "add_special": False, "parse_special": True})["tokens"]
    return ids
STARTS, SPAN = (6000, 40000, 90000), 150
def llama(ids, length):
    out = post(18100, "/completion", {"prompt": ids[:length], "n_predict": 1, "n_probs": 10, "temperature": 0, "cache_prompt": True, "post_sampling_probs": False})
    return [(row["id"], row["logprob"], row["token"]) for row in out["completion_probabilities"][0]["top_logprobs"]]
if __name__ == "__main__":
    ids = tokens()
    json.dump(ids, open("ids.json", "w"))
    print("tokens", len(ids), flush=True)
    rows = {}
    started = time.time()
    for start in STARTS:
        if start + SPAN < len(ids):
            rows[start] = [llama(ids, start + i) for i in range(SPAN)]
            hit = sum(rows[start][i][0][0] == ids[start + i] for i in range(SPAN))
            print(start, "gold top1", hit / SPAN, round(time.time() - started), flush=True)
    json.dump(rows, open("llama.json", "w"))
