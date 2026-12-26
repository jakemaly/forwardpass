import datetime
import http.client
import json
import socket
import sys
import time
import urllib.parse


class Docker(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect("/var/run/docker.sock")


def call(method, path):
    connection = Docker("docker", timeout=300)
    connection.request(method, path)
    return json.loads(connection.getresponse().read())


def parents(entry):
    return entry.get("Parents") or entry.get(" Parents") or []


def idle(entry):
    used = datetime.datetime.fromisoformat(entry["LastUsedAt"][:19] + "+00:00")
    return not entry["InUse"] and time.time() - used.timestamp() > 300


def benchmark_entries(entries):
    known = {entry["ID"]: entry for entry in entries}
    children = {}
    for entry in entries:
        for parent in parents(entry):
            children.setdefault(parent, []).append(entry["ID"])
    owned = {entry["ID"] for entry in entries if "COPY test.sh /tests/test.sh" in entry["Description"]}
    pending = list(owned)
    while pending:
        for parent in parents(known.get(pending.pop(), {})):
            if parent in known and parent not in owned:
                owned.add(parent)
                pending.append(parent)
    pending = list(owned)
    while pending:
        for child in children.get(pending.pop(), []):
            if "/tests/" in known[child]["Description"] and child not in owned:
                owned.add(child)
                pending.append(child)
    foreign = {
        parent
        for entry in entries
        if entry["ID"] not in owned
        for parent in parents(entry)
    }
    return [known[name] for name in owned if name not in foreign and idle(known[name])]


def main():
    usage = call("GET", "/system/df?type=build-cache")
    entries = usage.get("BuildCache") or usage.get("BuildCacheUsage", {}).get("Items") or []
    owned = benchmark_entries(entries)
    print(f"{len(owned)} of {len(entries)} entries, {sum(entry['Size'] for entry in owned) / 1e9:.2f} GB")
    if "--prune" in sys.argv:
        freed = 0
        for entry in sorted(owned, key=lambda entry: entry["CreatedAt"], reverse=True):
            query = urllib.parse.urlencode({"all": "true", "filters": json.dumps({"id": [entry["ID"]]})})
            freed += call("POST", f"/build/prune?{query}").get("SpaceReclaimed", 0)
        print(f"freed {freed / 1e9:.2f} GB")
    else:
        for entry in sorted(owned, key=lambda entry: -entry["Size"])[:12]:
            print(round(entry["Size"] / 1e6), entry["CreatedAt"][:16], entry["Description"][:90])


if __name__ == "__main__":
    main()
