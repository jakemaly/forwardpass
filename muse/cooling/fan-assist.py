import ctypes as ct
import fcntl
import os
from pathlib import Path
import signal
import struct
import sys
import time

BOARD = Path('/sys/bus/pci/devices/0000:01:00.0')
FACTORY = {0: (1, 0, 0), 2: (3, 0, 0)}
DUTIES = (75, 85, 95, 100)
ROOT = Path(__file__).resolve().parent
MARK = Path(os.environ.get('XDG_RUNTIME_DIR', '/run/user/1002')) / 'hermes-fan3.active'
lib = ct.CDLL('libi2c.so.0')

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def read(fd, reg, size):
    buf = (ct.c_ubyte * 32)()
    require(lib.i2c_smbus_read_i2c_block_data(fd, reg, size, buf) == size, 'short iCX3 read')
    return bytes(buf[:size])

def connect():
    ids = [int((BOARD / key).read_text(), 16) for key in ('vendor', 'device', 'subsystem_vendor', 'subsystem_device')]
    require(ids == [0x10de, 0x2204, 0x3842, 0x3982], 'board identity changed')
    # Adapter numbering may change after a reboot. Never scan other devices.
    matches = [p.name for p in BOARD.glob('i2c-*') if (p/'name').read_text().strip() == 'NVIDIA i2c adapter 1 at 1:00.0']
    require(len(matches) == 1, 'missing or ambiguous FTW3 I2C adapter')
    fd = os.open('/dev/' + matches[0], os.O_RDONLY)
    fcntl.ioctl(fd, 0x0703, 0x2d)
    require(read(fd, 177, 6)[2:] == bytes([45, 2, 1, 22]), 'unexpected controller or firmware')
    return fd

def fan(fd, channel):
    return struct.unpack_from('<BhBBH', read(fd, 80 + channel, 9), 1)

def apply(fd, channel, setting):
    require(setting == FACTORY[channel] or setting in [(2, 0, d) for d in DUTIES], 'invalid target')
    require(read(fd, 178, 5)[1] == 0xfc, 'controller does not accept fan commands')
    payload = struct.pack('<BBhBBHB', 8, *setting, 0, 0, 0)
    buf = (ct.c_ubyte * 9).from_buffer_copy(payload)
    require(lib.i2c_smbus_write_i2c_block_data(fd, 80 + channel, 9, buf) == 0, 'fan command failed')
    time.sleep(.15)
    require(fan(fd, channel)[:3] == setting, f'fan {channel + 1} did not acknowledge target')

def release(fd):
    if not MARK.exists():
        return
    for channel, factory in FACTORY.items():
        if fan(fd, channel)[:3] in [(2, 0, d) for d in DUTIES]:
            apply(fd, channel, factory)
    print('Restored fans 1 and 3 to factory control', flush=True)
    MARK.unlink(missing_ok=True)

def target(temp, power, previous, inactive):
    if not previous and temp < 60 and power < 90:
        return 0
    if inactive >= 35 and temp <= 56:
        return 0
    # Higher speeds latch until cooldown, avoiding constant I2C writes and fan hunting.
    floor = 100 if temp >= 80 else 95 if temp >= 73 else 85 if temp >= 66 else 75
    if inactive >= 12 and temp < 63:
        return 75
    return max(previous, floor)

def run(fd):
    nv = ct.CDLL('libnvidia-ml.so.1')
    handle = ct.c_void_p()
    require(nv.nvmlInit_v2() == 0, 'NVML init failed')
    require(nv.nvmlDeviceGetHandleByPciBusId_v2(b'00000000:01:00.0', ct.byref(handle)) == 0, 'GPU missing')
    def get(fn,*args):
        value = ct.c_uint()
        require(fn(handle,*args,ct.byref(value)) == 0, 'NVML sensor read failed')
        return value.value
    current = 0
    last_busy = time.monotonic()
    missed = dict.fromkeys(FACTORY, 0)
    print('Ready for load.', flush=True)
    while True:
        temp = get(nv.nvmlDeviceGetTemperature,0)
        power = get(nv.nvmlDeviceGetPowerUsage) / 1000
        now = time.monotonic()
        if power >= 80:
            last_busy = now
        wanted = target(temp, power, current, now-last_busy)
        if wanted or current:
            states = {channel: fan(fd, channel) for channel in FACTORY}
            for channel, state in states.items():
                if state[:3] != ((2, 0, current) if current else FACTORY[channel]):
                    MARK.unlink(missing_ok=True)
                    raise RuntimeError('Different fan controller detected. Leaving its settings alone.')
                missed[channel] = missed[channel] + 1 if current and state[4] < 600 else 0
                require(missed[channel] < 4, f'fan {channel + 1} RPM missing under command')
            if wanted != current:
                if wanted:
                    MARK.touch(mode=0o600)
                    for channel in FACTORY:
                        apply(fd, channel, (2, 0, wanted))
                else:
                    release(fd)
                rpm = [state[4] for state in states.values()]
                print(f'{temp} C, {power:.0f} W, fans 1 and 3 target {wanted or "factory"}, were {rpm} rpm', flush=True)
                current = wanted
                missed = dict.fromkeys(FACTORY, 0)
        time.sleep(1)

def main():
    lock = open(ROOT/'.fan-probe.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
    if sys.argv[1:] == ['restore'] and not MARK.exists():
        return
    fd = connect()
    try:
        release(fd)
        if sys.argv[1:] == ['restore']:
            return
        require(sys.argv[1:] == [],'invalid arguments')
        require(all(fan(fd, channel)[:3] == factory for channel, factory in FACTORY.items()), 'fans already manually controlled')
        signal.signal(signal.SIGTERM,lambda *_: sys.exit(0))
        try:
            run(fd)
        finally:
            release(fd)
    finally:
        os.close(fd)
if __name__ == '__main__':
    main()
