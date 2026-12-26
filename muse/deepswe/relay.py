import gzip, http.server, json, os, socketserver, subprocess, threading, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
SOCK = ROOT / "sock/muse.sock"
LOG = ROOT / "requests.jsonl"
UPSTREAM = os.environ.get("UPSTREAM", "http://127.0.0.1:8003")
LIMIT = int(os.environ.get("COOL", "72"))
lock = threading.Lock()


def temperature():
    return int(subprocess.check_output(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], text=True))


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def address_string(self):
        return "sandbox"

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.do_POST()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        _, run, path = self.path.split("/", 2)
        received = time.time()
        while body and temperature() > LIMIT:
            time.sleep(1)
        begun = time.time()
        request = urllib.request.Request(f"{UPSTREAM}/{path}", data=body or None, headers={"content-type": "application/json"})
        try:
            upstream = urllib.request.urlopen(request, timeout=3600)
        except urllib.error.HTTPError as error:
            upstream = error
        self.send_response(upstream.status)
        self.send_header("content-type", upstream.headers.get("content-type", "application/json"))
        self.send_header("connection", "close")
        self.end_headers()
        self.close_connection = True
        out, first, closed = b"", None, False
        while chunk := upstream.read1(65536):
            if first is None and b"data: {" in chunk:
                first = time.time()
            out += chunk
            try:
                self.wfile.write(chunk)
                self.wfile.flush()
            except OSError:
                closed = True
                break
        upstream.close()
        if not body:
            return
        text = out.decode(errors="replace")
        events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: {")] or ([json.loads(text)] if text.startswith("{") else [])
        choices = [choice for event in events for choice in event.get("choices", [])]
        usage = next((event["usage"] for event in reversed(events) if event.get("usage")), None)
        spoken = "".join((choice.get("delta") or choice.get("message") or {}).get("content") or "" for choice in choices)
        finish = next((choice["finish_reason"] for choice in reversed(choices) if choice.get("finish_reason")), None)
        errors = [event["error"] for event in events if event.get("error")]
        ident = next((event["id"] for event in events if event.get("id")), None)
        sent = json.loads(body)
        row = dict(
            run=run, id=ident, status=upstream.status, received=received, cool_s=round(begun - received, 2),
            first_s=round((first or time.time()) - begun, 3), total_s=round(time.time() - begun, 3), closed=closed,
            messages=len(sent["messages"]), tools=len(sent.get("tools") or []), effort=sent.get("reasoning_effort"),
            temperature=sent.get("temperature"), top_p=sent.get("top_p"), max_tokens=sent.get("max_tokens"),
            reasoning_back=sum(bool(m.get("reasoning_content")) for m in sent["messages"]),
            assistant=sum(m["role"] == "assistant" for m in sent["messages"]),
            finish=finish, usage=usage, leak="atem:" in spoken or "<|" in spoken,
            error=text[:400] if upstream.status != 200 else str(errors[0])[:400] if errors else "",
        )
        if row["leak"] or row["error"] or finish not in ("stop", "tool_calls"):
            (ROOT / "bodies").mkdir(exist_ok=True)
            (ROOT / "bodies" / f"{run}-{begun:.0f}.json.gz").write_bytes(gzip.compress(body))
            (ROOT / "bodies" / f"{run}-{begun:.0f}.out.gz").write_bytes(gzip.compress(out))
        with lock, LOG.open("a") as log:
            log.write(json.dumps(row) + "\n")


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        request, _ = super().get_request()
        return request, ("sandbox", 0)


SOCK.parent.mkdir(exist_ok=True)
SOCK.unlink(missing_ok=True)
server = Server(str(SOCK), Handler)
SOCK.chmod(0o666)
server.serve_forever()
