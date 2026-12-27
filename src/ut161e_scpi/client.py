"""Talk to ut161e-scpi."""

import socket

from .protocol import NO_VALUE, OVERLOAD, Reading

PREFIXES = [(1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n")]
QUERY = "READ?;UNIT?;CONF?;:SENS:RANG?;:SYST:FLAG?"


def _prefixed(value, unit):
    """(number, unit with SI prefix)"""
    scale, prefix = 1, ""
    if unit in ("V", "A", "Ohm", "F", "Hz") and value:
        scale, prefix = next((p for p in PREFIXES if abs(value) >= p[0]), PREFIXES[-1])
    return value / scale, f"{prefix}{'Ω' if unit == 'Ohm' else unit}"


def format_value(value, unit):
    """Five significant digits with an SI prefix."""
    if abs(value) >= NO_VALUE:
        return "----"
    if abs(value) >= OVERLOAD:
        return "OL"
    number, unit = _prefixed(value, unit)
    decimals = max(0, 5 - len(str(int(abs(number)))))
    return f"{number:.{decimals}f} {unit}".strip()


def format_range(full_scale, unit):
    if unit == "V" and full_scale >= 1:  # the meter says 1000 V, not 1 kV
        return f"{full_scale:g} V"
    number, unit = _prefixed(full_scale, unit)
    return f"{number:g} {unit}"


def format_reading(reading):
    """One line, like the meter's screen."""
    parts = [f"{format_value(reading.value, reading.unit):>12}", reading.configuration]
    if reading.full_scale is not None:
        parts[-1] += f" {format_range(reading.full_scale, reading.unit)}"
    parts += reading.flags
    return "  ".join(parts)


class Meter:
    def __init__(self, host, port):
        self._socket = socket.create_connection((host, port), timeout=3)
        self._lines = self._socket.makefile("rb")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._lines.close()
        self._socket.close()

    def _ask(self, command):
        try:
            self._socket.sendall(command.encode() + b"\n")
        except BrokenPipeError:  # not to be mistaken for one of stdout
            raise OSError("connection closed") from None
        reply = self._lines.readline().decode().strip()
        if not reply:
            raise OSError("connection closed")
        return reply

    def read(self):
        value, unit, conf, full_scale, flags = self._ask(QUERY).split(";")
        function, mode = conf.strip('"').split()
        full_scale = float(full_scale)
        return Reading(
            value=float(value),
            unit=unit.strip('"'),
            function=function,
            manual=mode == "MAN",
            full_scale=None if full_scale >= NO_VALUE else full_scale,
            flags=tuple(f for f in flags.strip('"').split(",") if f),
        )

    def press(self, key):
        """Press a button. Returns the bridge's error reply."""
        return self._ask(f"SYST:KEY {key};:SYST:ERR?")
