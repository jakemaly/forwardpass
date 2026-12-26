import os, signal, subprocess, sys, time

HOT, COOL, TRIP = 83, 78, 89
fields = ["nvidia-smi", "--query-gpu=power.draw,temperature.gpu,utilization.gpu,clocks.sm", "--format=csv,noheader,nounits"]


def engine():
    pid = subprocess.run(["systemctl", "--user", "show", "-p", "MainPID", "--value", "qwen4-lab"], capture_output=True, text=True).stdout.strip()
    return int(pid) if pid.isdigit() else 0


def read():
    row = subprocess.check_output(fields, text=True, timeout=10).strip().replace(" ", "")
    print(f"{time.time():.2f},{row}", flush=True)
    return int(row.split(",")[1])


def signal_engine(pid, number):
    try:
        os.kill(pid, number)
    except ProcessLookupError:
        pass


held = 0
try:
    while True:
        try:
            core = read()
        except (subprocess.SubprocessError, ValueError, IndexError):
            time.sleep(1)
            continue
        if core >= TRIP:
            print("TRIP", time.time(), core, file=sys.stderr, flush=True)
            subprocess.run(["systemctl", "--user", "stop", "qwen4-lab"])
        elif core >= HOT and (pid := engine()):
            held, begun = pid, time.time()
            signal_engine(pid, signal.SIGSTOP)
            while time.time() - begun < 20 and read() > COOL:
                time.sleep(.4)
            signal_engine(pid, signal.SIGCONT)
            held = 0
            with open("pauses.csv", "a") as log:
                log.write(f"{begun:.2f},{time.time():.2f},{core}\n")
        time.sleep(1)
finally:
    if held:
        signal_engine(held, signal.SIGCONT)
