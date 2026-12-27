"""Read a SCPI multimeter over a raw TCP socket (ut161e-scpi, QtDMM)."""

import socket
import time

PREFIXES = [(1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n")]


def format_reading(value, unit):
    """Five significant digits with an SI prefix."""
    if abs(value) >= 9.905e37:
        return "----"
    if abs(value) >= 9.9e37:
        return "OL"
    scale, prefix = 1, ""
    if unit in ("V", "A", "Ohm", "F", "Hz") and value:
        scale, prefix = next((p for p in PREFIXES if abs(value) >= p[0]), PREFIXES[-1])
    number = value / scale
    decimals = max(0, 5 - len(str(int(abs(number)))))
    return f"{number:.{decimals}f} {prefix}{'Ω' if unit == 'Ohm' else unit}".strip()


def readings(host, port, interval):
    """Yield (value, unit, configuration) until the connection fails."""
    with socket.create_connection((host, port), timeout=3) as sock:
        lines = sock.makefile("rb")
        while True:
            sock.sendall(b"READ?;UNIT?;CONF?\n")
            reply = lines.readline().decode().strip()
            if not reply:
                raise OSError("connection closed")
            value, unit, conf = reply.split(";")
            yield float(value), unit.strip('"'), conf.strip('"')
            time.sleep(interval)
