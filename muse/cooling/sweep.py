import hashlib, json, os, random, re, signal, subprocess, sys, threading, time, urllib.request
from pathlib import Path

URL = 'http://127.0.0.1:18003'
CONFIG = Path(__file__).with_name('config.json')
source = '\n'.join(path.read_text(errors='ignore') for path in sorted(Path('/home/jake/inference/bench/deepswe/pier/src').rglob('*.py')))
prompts = [
    'Write a complete Python implementation of an LRU cache with TTL support, type hints and unit tests.',
    'Write a TypeScript function that parses ISO 8601 durations, then write tests for it.',
    'Explain step by step how a B-tree handles deletion, in detail.',
]


def running():
    return json.load(urllib.request.urlopen(URL + '/health'))['running']


def ask(prompt, tokens):
    body = {'model': 'muse-glimmer-1.5', 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': tokens, 'temperature': 0, 'stream': True, 'stream_options': {'include_usage': True}}
    request = urllib.request.Request(URL + '/v1/chat/completions', json.dumps(body).encode(), {'content-type': 'application/json'})
    begun, first, text, usage = time.time(), None, '', None
    for line in urllib.request.urlopen(request, timeout=600):
        if not line.startswith(b'data: {'):
            continue
        event = json.loads(line[6:])
        usage = event.get('usage') or usage
        for choice in event.get('choices', []):
            piece = (choice['delta'].get('content') or '') + (choice['delta'].get('reasoning_content') or '')
            if piece:
                first = first or time.time()
                text += piece
    return usage, first - begun, time.time() - first, text


def measure(label):
    rows, done = [], threading.Event()

    def watch():
        while not done.wait(.5):
            fields = subprocess.check_output(['nvidia-smi', '--query-gpu=power.draw.instant,clocks.sm,temperature.gpu,clocks.mem', '--format=csv,noheader,nounits'], text=True)
            rows.append([float(value) for value in fields.split(',')])

    threading.Thread(target=watch).start()
    start = random.randrange(len(source) - 90000)
    usage, wait, _, _ = ask(f'{random.random()}\n{source[start:start + 80000]}\nReply with one word.', 8)
    prefill = usage['prompt_tokens'] / wait
    split = len(rows)
    count = elapsed = 0
    digest = hashlib.sha256()
    for prompt in prompts:
        usage, _, seconds, text = ask(prompt, 700)
        count += usage['completion_tokens']
        elapsed += seconds
        digest.update(text.encode())
    done.set()
    mean = lambda part, column: sum(row[column] for row in part) / max(1, len(part))
    state = json.loads(Path('/run/gpu-governor.json').read_text())
    print(label, f'prefill {prefill:.0f} tok/s at {mean(rows[:split], 0):.0f} W {mean(rows[:split], 1):.0f} MHz | decode {count / elapsed:.1f} tok/s at {mean(rows[split:], 0):.0f} W {mean(rows[split:], 1):.0f} MHz | core {state["core"]} mem {state["memory"]} C at {rows[-1][3]:.0f} MHz limit {state["limit"]} text {digest.hexdigest()[:8]}', flush=True)


saved = CONFIG.read_text()
relay = int(subprocess.check_output(['systemctl', '--user', 'show', '-p', 'MainPID', '--value', 'muse-relay'], text=True))
while running():
    time.sleep(.03)
os.kill(relay, signal.SIGSTOP)
begun = time.time()
try:
    while running():
        time.sleep(.2)
    for point in sys.argv[1:]:
        watts, memory, offset, clock_offset = map(int, point.split(':'))
        CONFIG.write_text(json.dumps({**json.loads(saved), 'min_watts': watts, 'max_watts': watts, 'memory_clock': memory, 'memory_offset': offset, 'clock_offset': clock_offset}))
        while json.loads(Path('/run/gpu-governor.json').read_text())['core'] > 68:
            time.sleep(1)
        time.sleep(5)
        measure(point)
finally:
    CONFIG.write_text(saved)
    os.kill(relay, signal.SIGCONT)
    with open('/home/jake/inference/bench/deepswe/pauses.csv', 'a') as log:
        log.write(f'{begun:.2f},{time.time():.2f},0\n')
