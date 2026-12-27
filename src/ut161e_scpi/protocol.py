"""The meter's frames, as implemented in QtDMM (unit_idmm.cpp). No I/O."""

from dataclasses import dataclass

OVERLOAD, NO_VALUE = 9.9e37, 9.91e37
FRAME_LENGTH = 19

# button -> command byte
KEYS = {
    "MINMAX": 0x41, "MINMAX_OFF": 0x42, "RANGE": 0x46, "AUTO": 0x47, "REL": 0x48,
    "HZ": 0x49, "HOLD": 0x4A, "LIGHT": 0x4B, "SELECT": 0x4C, "PEAK": 0x4D,
    "PEAK_OFF": 0x4E,
}

_VOLTS = [2.2, 22, 220, 1000]
_OHMS = [220, 2.2e3, 22e3, 220e3, 2.2e6, 22e6, 220e6]
# function code -> (SCPI name, unit, scale per range digit,
#                   full scale per range digit in base units, from the manual)
FUNCTIONS = {
    0: ("VOLT:AC", "V", [1], _VOLTS),
    1: ("VOLT:AC", "V", [1e-3], [0.22]),
    2: ("VOLT:DC", "V", [1], _VOLTS),
    3: ("VOLT:DC", "V", [1e-3], [0.22]),
    4: ("FREQ", "Hz", [1, 1, 1e3, 1e3, 1e3, 1e6, 1e6, 1e6],
        [22, 220, 2.2e3, 22e3, 220e3, 2.2e6, 22e6, 220e6]),
    5: ("DCYC", "%", [1], []),
    6: ("RES", "Ohm", [1, 1e3, 1e3, 1e3, 1e6, 1e6, 1e6], _OHMS),
    7: ("CONT", "Ohm", [1], []),
    8: ("DIOD", "V", [1], []),
    9: ("CAP", "F", [1e-9, 1e-9, 1e-6, 1e-6, 1e-6, 1e-3, 1e-3, 1e-3],
        [22e-9, 220e-9, 2.2e-6, 22e-6, 220e-6, 2.2e-3, 22e-3, 220e-3]),
    12: ("CURR:DC", "A", [1e-6], [220e-6, 2200e-6]),
    13: ("CURR:AC", "A", [1e-6], [220e-6, 2200e-6]),
    14: ("CURR:DC", "A", [1e-3], [22e-3, 220e-3]),
    15: ("CURR:AC", "A", [1e-3], [22e-3, 220e-3]),
    16: ("CURR:DC", "A", [1], [20]),
    17: ("CURR:AC", "A", [1], [20]),
    18: ("HFE", "", [1], []),
    20: ("NCV", "", [1], []),
    24: ("VOLT:AC", "V", [1], _VOLTS),  # low-pass filter
    25: ("VOLT:DC", "V", [1], _VOLTS),  # AC+DC: alternates, see decode()
}

# (byte of the frame, bit, name)
_FLAGS = [
    (14, 0x02, "HOLD"), (14, 0x01, "REL"), (14, 0x08, "MAX"), (14, 0x04, "MIN"),
    (16, 0x06, "PEAK"), (15, 0x02, "LOWBATT"),
]


@dataclass(frozen=True)
class Reading:
    value: float = NO_VALUE  # SI base units
    unit: str = ""
    function: str = "UNKNOWN"
    manual: bool = False
    full_scale: float | None = None
    flags: tuple[str, ...] = ()

    @property
    def configuration(self):
        return f"{self.function} {'MAN' if self.manual else 'AUTO'}"


def _per_range(values, digit):
    return values[min(max(0, digit), len(values) - 1)]


def decode(frame):
    """Decode a 19-byte frame."""
    code = frame[3] & 0x7F
    function, unit, scales, ranges = FUNCTIONS.get(code, ("UNKNOWN", "", [1], []))
    if code == 25 and frame[16] & 0x08:
        function = "VOLT:AC"
    digit = frame[4] - ord("0")
    text = frame[5:12].decode("ascii", "replace").replace(" ", "")
    if text.replace(".", "").lstrip("-") == "OL":
        value = -OVERLOAD if text.startswith("-") else OVERLOAD
    else:
        try:
            value = float(text) * _per_range(scales, digit)
        except ValueError:
            value = NO_VALUE
    return Reading(
        value=value,
        unit=unit,
        function=function,
        manual=bool(frame[15] & 0x04),
        full_scale=_per_range(ranges, digit) if ranges else None,
        flags=tuple(name for byte, bit, name in _FLAGS if frame[byte] & bit),
    )


def _with_checksum(data):
    return data + sum(data).to_bytes(2, "big")


POLL = _with_checksum(b"\xab\xcd\x03\x5e")


def key_frame(key):
    return _with_checksum(b"\xab\xcd\x03" + bytes([KEYS[key]]))


def take_frame(buf):
    """Return the first valid reading frame in buf and drop it, or None."""
    while (start := buf.find(b"\xab\xcd")) >= 0 and len(buf) - start >= FRAME_LENGTH:
        frame = bytes(buf[start : start + FRAME_LENGTH])
        if frame[2] == 16 and sum(frame[:17]) == int.from_bytes(frame[17:], "big"):
            del buf[: start + FRAME_LENGTH]
            return frame
        del buf[: start + 2]
    return None
