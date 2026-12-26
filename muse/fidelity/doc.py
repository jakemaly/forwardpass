import json, glob, sys
from pathlib import Path
bench = Path.home() / "inference/bench/deepswe"
tools = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": {k: {"type": "string"} for k in keys}}}} for n, d, keys in [
    ("read", "Read a file", ["filePath"]), ("bash", "Run a command", ["command", "description"]), ("edit", "Edit a file", ["filePath", "oldString", "newString"]),
    ("write", "Write a file", ["content", "filePath"]), ("grep", "Search files", ["pattern", "path"]), ("glob", "Find files", ["pattern"])]]
def conversation(path):
    messages = [{"role": "system", "content": "You are a coding agent working in /app."}, {"role": "user", "content": "Implement the requested feature in this repository."}]
    turns = {}
    for line in open(path, errors="ignore"):
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        part = event.get("part") or {}
        if event["type"] not in ("reasoning", "text", "tool_use"):
            continue
        turn = turns.setdefault(part["messageID"], {"role": "assistant", "content": "", "reasoning_content": "", "tool_calls": [], "results": []})
        if event["type"] == "reasoning":
            turn["reasoning_content"] += part["text"]
        elif event["type"] == "text":
            turn["content"] += part["text"]
        else:
            state = part["state"]
            turn["tool_calls"].append({"id": part["callID"], "type": "function", "function": {"name": part["tool"], "arguments": state.get("input") or {}}})
            turn["results"].append({"role": "tool", "tool_call_id": part["callID"], "content": str(state.get("output") or state.get("error"))})
    for turn in turns.values():
        results = turn.pop("results")
        if not turn["tool_calls"]:
            del turn["tool_calls"]
        messages.append(turn)
        messages.extend(results)
    return messages
paths = sorted(glob.glob(str(bench / "jobs/main.*/*/agent/opencode.txt")), key=lambda p: -Path(p).stat().st_size)
json.dump({"messages": conversation(paths[0]), "tools": tools}, open("conversation.json", "w"))
print(paths[0])
