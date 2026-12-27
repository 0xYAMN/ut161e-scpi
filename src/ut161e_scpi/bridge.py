"""SCPI server for a UNI-T UT161E on the UT-D09 cable (CH9329 version).

Sends the "give me a reading" request and, on SYST:KEY, a button press.
Protocol as implemented in QtDMM (unit_idmm.cpp). Answers like QtDMM's SCPI
server: SI base units, 9.9E+37 for overload, 9.91E+37 when there is no value.
"""

import argparse
import os
import select
import socketserver
import sys
import threading
import time

POLL = bytes.fromhex("abcd035e01d9")
OVERLOAD, NO_VALUE = 9.9e37, 9.91e37
STALE_AFTER = 5.0  # seconds
# button -> command byte
KEYS = {
    "MINMAX": 0x41, "MINMAX_OFF": 0x42, "RANGE": 0x46, "AUTO": 0x47, "REL": 0x48,
    "HZ": 0x49, "HOLD": 0x4A, "LIGHT": 0x4B, "SELECT": 0x4C, "PEAK": 0x4D,
    "PEAK_OFF": 0x4E,
}
NO_ERROR = '0,"No error"'
SCALE = {"": 1.0, "n": 1e-9, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}

# function code -> (SCPI name, unit, prefix per range digit)
FUNCTIONS = {
    0: ("VOLT:AC", "V", [""]),
    1: ("VOLT:AC", "V", ["m"]),
    2: ("VOLT:DC", "V", [""]),
    3: ("VOLT:DC", "V", ["m"]),
    4: ("FREQ", "Hz", ["", "", "k", "k", "k", "M", "M", "M"]),
    5: ("DCYC", "%", [""]),
    6: ("RES", "Ohm", ["", "k", "k", "k", "M", "M", "M"]),
    7: ("CONT", "Ohm", [""]),
    8: ("DIOD", "V", [""]),
    9: ("CAP", "F", ["n", "n", "µ", "µ", "µ", "m", "m", "m"]),
    12: ("CURR:DC", "A", ["µ"]),
    13: ("CURR:AC", "A", ["µ"]),
    14: ("CURR:DC", "A", ["m"]),
    15: ("CURR:AC", "A", ["m"]),
    16: ("CURR:DC", "A", [""]),
    17: ("CURR:AC", "A", [""]),
    18: ("HFE", "", [""]),
    20: ("NCV", "", [""]),
    24: ("VOLT:AC", "V", [""]),  # low-pass filter
    25: ("VOLT:DC", "V", [""]),  # AC+DC: alternates, see flag below
}

_VOLTS = ["2.2 V", "22 V", "220 V", "1000 V"]
# function code -> full scale per range digit (UT161E manual)
RANGES = {
    0: _VOLTS,
    1: ["220 mV"],
    2: _VOLTS,
    3: ["220 mV"],
    4: ["22 Hz", "220 Hz", "2.2 kHz", "22 kHz", "220 kHz", "2.2 MHz", "22 MHz",
        "220 MHz"],
    6: ["220 Ohm", "2.2 kOhm", "22 kOhm", "220 kOhm", "2.2 MOhm", "22 MOhm",
        "220 MOhm"],
    9: ["22 nF", "220 nF", "2.2 uF", "22 uF", "220 uF", "2.2 mF", "22 mF", "220 mF"],
    12: ["220 uA", "2200 uA"],
    13: ["220 uA", "2200 uA"],
    14: ["22 mA", "220 mA"],
    15: ["22 mA", "220 mA"],
    16: ["20 A"],
    17: ["20 A"],
    24: _VOLTS,
    25: _VOLTS,
}


def decode(frame):
    """Return (value in SI base units, unit, configuration) of a 19-byte frame."""
    code = frame[3] & 0x7F
    name, unit, prefixes = FUNCTIONS.get(code, ("UNKNOWN", "", [""]))
    if code == 25 and frame[16] & 0x08:
        name = "VOLT:AC"
    rng = min(max(0, frame[4] - ord("0")), len(prefixes) - 1)
    text = frame[5:12].decode("ascii", "replace").replace(" ", "")
    if text.replace(".", "").lstrip("-") == "OL":
        value = -OVERLOAD if text.startswith("-") else OVERLOAD
    else:
        try:
            value = float(text) * SCALE[prefixes[rng]]
        except ValueError:
            value = NO_VALUE
    mode = "MAN" if frame[15] & 0x04 else "AUTO"
    if ranges := RANGES.get(code):
        full_scale = ranges[min(max(0, frame[4] - ord("0")), len(ranges) - 1)]
        mode = f"{mode} {full_scale}"
    return value, unit, f"{name} {mode}"


def key_frame(key):
    frame = b"\xab\xcd\x03" + bytes([KEYS[key]])
    return frame + sum(frame).to_bytes(2, "big")


def hid_report(data):
    """HID output report of the CH9329: report ID, length, data."""
    return (b"\x00" + bytes([len(data)]) + data).ljust(65, b"\x00")


def take_frame(buf):
    """Return the first valid frame in buf and drop it, or None."""
    while (start := buf.find(b"\xab\xcd")) >= 0 and len(buf) - start >= 19:
        frame = bytes(buf[start : start + 19])
        if frame[2] == 16 and sum(frame[:17]) == int.from_bytes(frame[17:], "big"):
            del buf[: start + 19]
            return frame
        del buf[: start + 2]
    return None


class Latest:
    def __init__(self):
        self._lock = threading.Lock()
        self._reading = (NO_VALUE, "", "UNKNOWN AUTO")
        self._time = -STALE_AFTER

    def set(self, reading):
        with self._lock:
            self._reading, self._time = reading, time.monotonic()

    def get(self):
        with self._lock:
            value, unit, conf = self._reading
            if time.monotonic() - self._time >= STALE_AFTER:
                value = NO_VALUE
            return value, unit, conf


def answer(line, latest, press=None, errors=None):
    """Run one line of ;-separated SCPI commands. Returns the reply or None.

    press(key) pushes a button of the meter, errors collects the connection's
    errors for SYST:ERR?.
    """
    errors = [] if errors is None else errors
    value, unit, conf = latest.get()
    replies = []
    for command in line.split(";"):
        words = command.strip().lstrip(":").upper().split()
        if not words:
            continue
        key = None
        match words:
            case ["*IDN?"]:
                replies.append("UNI-T,UT161E,0,bridge-1")
            case ["READ?" | "FETC?" | "FETCH?" | "MEAS?" | "MEASURE?"]:
                replies.append(f"{value:+.6E}")
            case ["UNIT?"]:
                replies.append(f'"{unit}"')
            case ["CONF?" | "CONFIGURE?"]:
                replies.append(f'"{conf}"')
            case ["SYST:ERR?"]:
                replies.append(errors.pop(0) if errors else NO_ERROR)
            case ["SYST:KEY", name] if name in KEYS:
                key = name
            case ["SENS:RANG:STEP"]:
                key = "RANGE"
            case ["SENS:RANG:AUTO", "ON" | "1"]:
                key = "AUTO"
            case _:
                errors.append('-100,"Command error"')
        if key:
            try:
                press(key)
            except (OSError, TypeError):
                errors.append('-240,"Hardware error"')
    return ";".join(replies) if replies else None


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        errors = []
        try:
            while line := self.rfile.readline(1024):
                reply = answer(
                    line.decode("ascii", "replace"),
                    self.server.latest,
                    self.server.press,
                    errors,
                )
                if reply is not None:
                    self.wfile.write(reply.encode() + b"\n")
        except ConnectionError:
            pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def poll_meter(fd, latest):
    """Poll until the cable goes away (OSError)."""
    request = hid_report(POLL)
    buf = bytearray()
    while True:
        # Drop queued reports (another reader of the cable fills the queue too),
        # so that the next frame is a current one
        while select.select([fd], [], [], 0)[0]:
            if not os.read(fd, 64):
                raise OSError("end of file")
        buf.clear()
        os.write(fd, request)
        deadline = time.monotonic() + 1
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([fd], [], [], left)[0]:
                break
            report = os.read(fd, 64)
            if not report:
                raise OSError("end of file")
            buf += report[1 : 1 + report[0]]
            if frame := take_frame(buf):
                latest.set(decode(frame))
                break
        time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device", default="/dev/ut161e")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5025)
    args = parser.parse_args()

    try:
        fd = os.open(args.device, os.O_RDWR)
    except OSError as error:
        sys.exit(f"Cannot open {args.device}: {error.strerror}")

    with Server((args.host, args.port), Handler) as server:
        server.latest = Latest()
        server.press = lambda key: os.write(fd, hid_report(key_frame(key)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"SCPI on {args.host}:{args.port}", flush=True)
        try:
            poll_meter(fd, server.latest)
        except OSError as error:
            print(f"Cable gone: {error}", flush=True)
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
