import ctypes as ct
import json
import mmap
import os
from pathlib import Path
import signal
import sys
import time

GPU = '0000:01:00.0'
CONFIG = Path('/home/jake/inference/tuning/governor/config.json')
STATUS = Path('/run/gpu-governor.json')
SAFE_WATTS = 220
PERIOD = 2
CPU = Path('/sys/class/powercap/intel-rapl:0')
FIXED = {'clock_offset': 0, 'memory_clock': 0, 'memory_offset': 0, 'cpu_watts': 255}
BOUNDS = {
    'core_target': (65, 82, 78),
    'memory_target': (80, 104, 98),
    'min_watts': (120, 300, 150),
    'max_watts': (150, 350, 300),
    'clock_offset': (0, 200, 0),
    'case_percent': (0, 100, 0),
    'memory_clock': (0, 9751, 0),
    'memory_offset': (-2000, 0, 0),
    'cpu_watts': (45, 255, 255),
}


def settings(path=CONFIG):
    try:
        with open(path) as handle:
            chosen = json.loads(handle.read(4096))
        return {key: min(high, max(low, int(chosen.get(key, default)))) for key, (low, high, default) in BOUNDS.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {key: default for key, (_, _, default) in BOUNDS.items()}


def next_limit(limit, margin, previous_margin, watts, chosen):
    change = .5 * margin + 4 * (margin - previous_margin)
    if change > 0 and (watts < .85 * limit or margin <= 0):
        change = 0
    return min(chosen['max_watts'], max(chosen['min_watts'], limit + min(10, max(-25, change))))


class Card:
    def __init__(self):
        self.nv = ct.CDLL('libnvidia-ml.so.1')
        self.handle = ct.c_void_p()
        self.check(self.nv.nvmlInit_v2())
        self.check(self.nv.nvmlDeviceGetHandleByPciBusId_v2(GPU.encode(), ct.byref(self.handle)))
        self.registers = None
        try:
            fd = os.open(f'/sys/bus/pci/devices/{GPU}/resource0', os.O_RDONLY)
            try:
                self.registers = mmap.mmap(fd, 0x21000, mmap.MAP_SHARED, mmap.PROT_READ)
            finally:
                os.close(fd)
        except (OSError, ValueError) as error:
            print('memory temperature unavailable:', error, flush=True)

    def check(self, code):
        if code:
            raise RuntimeError(f'NVML error {code}')

    def get(self, name, *args):
        value = ct.c_uint()
        self.check(getattr(self.nv, name)(self.handle, *args, ct.byref(value)))
        return value.value

    def register(self, offset):
        return ct.c_uint32.from_buffer_copy(self.registers, offset).value if self.registers else 0

    def read(self):
        return {
            'core': self.get('nvmlDeviceGetTemperature', 0),
            'watts': self.get('nvmlDeviceGetPowerUsage') / 1000,
            'clock': self.get('nvmlDeviceGetClockInfo', 1),
            'memory': (self.register(0xE2A8) & 0xFFF) // 32,
            'hotspot': self.register(0x2046C) >> 8 & 0xFF,
        }

    def limit(self, watts):
        self.check(self.nv.nvmlDeviceSetPowerManagementLimit(self.handle, round(watts) * 1000))

    def memory_clock(self, megahertz):
        if megahertz:
            self.check(self.nv.nvmlDeviceSetMemoryLockedClocks(self.handle, megahertz, megahertz))
        else:
            self.check(self.nv.nvmlDeviceResetMemoryLockedClocks(self.handle))

    def memory_offset(self, megahertz):
        self.check(self.nv.nvmlDeviceSetMemClkVfOffset(self.handle, ct.c_int(megahertz)))

    def clock_offset(self, megahertz):
        self.check(self.nv.nvmlDeviceSetGpcClkVfOffset(self.handle, ct.c_int(megahertz)))


class CaseFans:
    def __init__(self):
        chips = [path for path in Path('/sys/class/hwmon').glob('hwmon*') if (path / 'name').read_text().startswith('nct6')]
        self.headers = [path for path in chips[0].glob('pwm[0-9]')] if chips else []
        self.original = {}

    def rpm(self):
        return {path.name: int(path.with_name(path.name.replace('pwm', 'fan') + '_input').read_text()) for path in self.headers if path.with_name(path.name.replace('pwm', 'fan') + '_input').exists()}

    def raise_to(self, percent):
        for path in self.headers:
            mode = path.with_name(path.name + '_enable')
            if path not in self.original:
                self.original[path] = mode.read_text().strip(), int(path.read_text())
            mode.write_text('1')
            path.write_text(str(max(self.original[path][1], round(percent * 2.55))))

    def restore(self):
        for path, (mode, duty) in self.original.items():
            path.write_text(str(duty))
            path.with_name(path.name + '_enable').write_text(mode)
        self.original = {}


def cpu_watts(watts):
    (CPU / 'constraint_0_power_limit_uw').write_text(str(watts * 1000000))


def attempt(action, value):
    try:
        action(value)
    except (RuntimeError, OSError) as error:
        print(action.__name__, value, 'rejected:', error, flush=True)


def fixed_actions(card):
    return {'clock_offset': card.clock_offset, 'memory_clock': card.memory_clock, 'memory_offset': card.memory_offset, 'cpu_watts': cpu_watts}


def run(card, fans):
    limit = SAFE_WATTS
    previous = None
    actions = fixed_actions(card)
    applied = {'limit': 0, 'case': 0, **FIXED}
    busy_until = 0
    while True:
        chosen = settings()
        now = card.read()
        margin = min(chosen['core_target'] - now['core'], chosen['memory_target'] - now['memory'])
        limit = next_limit(limit, margin, margin if previous is None else previous, now['watts'], chosen)
        previous = margin
        if abs(limit - applied['limit']) >= 2:
            card.limit(limit)
            applied['limit'] = round(limit)
        for key, action in actions.items():
            if chosen[key] != applied[key]:
                attempt(action, chosen[key])
                applied[key] = chosen[key]
        if now['watts'] > 90 or now['core'] > 65:
            busy_until = time.monotonic() + 120
        case = chosen['case_percent'] if time.monotonic() < busy_until else 0
        if case != applied['case']:
            fans.raise_to(case) if case else fans.restore()
            applied['case'] = case
        draft = STATUS.with_suffix('.tmp')
        draft.write_text(json.dumps({'time': round(time.time(), 1), **now, **applied, 'rpm': fans.rpm()}))
        draft.chmod(0o644)
        draft.replace(STATUS)
        time.sleep(PERIOD)


def main():
    card = Card()
    if sys.argv[1:] == ['restore']:
        for key, action in fixed_actions(card).items():
            attempt(action, FIXED[key])
        card.limit(SAFE_WATTS)
        return
    fans = CaseFans()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print('case fan headers:', fans.rpm(), flush=True)
    try:
        run(card, fans)
    finally:
        fans.restore()


if __name__ == '__main__':
    main()
