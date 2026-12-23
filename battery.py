import threading

try:
    from smbus import SMBus
except ImportError:
    SMBus = None


def read_percentage():
    if SMBus is None:
        raise RuntimeError("Python smbus is not installed")
    bus = SMBus(1)
    try:
        data = bus.read_i2c_block_data(0x43, 0x02, 2)
    finally:
        bus.close()
    if len(data) != 2:
        raise ValueError("UPS returned an incomplete voltage reading")
    voltage = ((data[0] << 8 | data[1]) >> 3) * 0.004
    return round(max(0, min(100, (voltage - 3.0) / 1.2 * 100)))


def read_charging():
    if SMBus is None:
        raise RuntimeError("Python smbus is not installed")
    bus = SMBus(1)
    try:
        data = bus.read_i2c_block_data(0x43, 0x01, 2)
    finally:
        bus.close()
    if len(data) != 2:
        raise ValueError("UPS returned an incomplete shunt reading")
    raw = data[0] << 8 | data[1]
    if raw & 0x8000:
        raw -= 0x10000
    if raw >= 10:
        return True
    if raw <= -10:
        return False
    return None


class BatteryMonitor:
    def __init__(self):
        self.percent = None
        self.charging = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()

    def _poll(self):
        reported_error = False
        reported_shunt_error = False
        candidate = None
        consecutive = 0
        while not self._stop.is_set():
            try:
                self.percent = read_percentage()
                if reported_error:
                    print("UPS battery monitoring recovered.")
                    reported_error = False
            except (OSError, RuntimeError, ValueError) as error:
                self.percent = None
                if not reported_error:
                    print(f"UPS battery reading unavailable: {error}")
                    reported_error = True
            try:
                reading = read_charging()
                if reported_shunt_error:
                    print("UPS charging reading recovered.")
                    reported_shunt_error = False
            except (OSError, RuntimeError, ValueError) as error:
                reading = None
                if not reported_shunt_error:
                    print(f"UPS charging reading unavailable: {error}")
                    reported_shunt_error = True
            if reading is None:
                candidate = None
                consecutive = 0
                self.charging = None
            else:
                if reading == candidate:
                    consecutive += 1
                else:
                    candidate = reading
                    consecutive = 1
                    self.charging = None
                if consecutive >= 2:
                    self.charging = reading
            self._stop.wait(5)

    def close(self):
        self._stop.set()
        self._thread.join(timeout=0.2)
