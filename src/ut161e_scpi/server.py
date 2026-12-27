"""SCPI server for a UNI-T UT161E on the UT-D09 cable.

Answers in SI base units, 9.9E+37 for overload, 9.91E+37 when there is no value.
"""

import argparse
import dataclasses
import os
import socketserver
import sys
import threading
import time

from .cable import Cable
from .protocol import KEYS, NO_VALUE, Reading

STALE_AFTER = 5.0  # seconds
NO_ERROR = '0,"No error"'


class Latest:
    """The last reading, shared between the cable and the clients."""

    def __init__(self):
        self._lock = threading.Lock()
        self._reading = Reading()
        self._time = -STALE_AFTER

    def set(self, reading):
        with self._lock:
            self._reading, self._time = reading, time.monotonic()

    def get(self):
        with self._lock:
            if time.monotonic() - self._time >= STALE_AFTER:
                return dataclasses.replace(self._reading, value=NO_VALUE, flags=())
            return self._reading


def answer(line, latest, press, errors):
    """Run one line of ;-separated SCPI commands. Returns the reply or None."""
    reading = latest.get()
    full_scale = NO_VALUE if reading.full_scale is None else reading.full_scale
    replies = []
    for command in line.split(";"):
        match command.strip().lstrip(":").upper().split():
            case []:
                pass
            case ["*IDN?"]:
                replies.append("UNI-T,UT161E,0,bridge-2")
            case ["READ?" | "FETC?" | "FETCH?" | "MEAS?" | "MEASURE?"]:
                replies.append(f"{reading.value:+.6E}")
            case ["UNIT?"]:
                replies.append(f'"{reading.unit}"')
            case ["CONF?" | "CONFIGURE?"]:
                replies.append(f'"{reading.configuration}"')
            case ["SENS:RANG?"]:
                replies.append(f"{full_scale:+.6E}")
            case ["SENS:RANG:AUTO?"]:
                replies.append("0" if reading.manual else "1")
            case ["SENS:RANG:STEP"]:
                press("RANGE")
            case ["SENS:RANG:AUTO", "ON" | "1"]:
                press("AUTO")
            case ["SYST:FLAG?"]:
                replies.append(f'"{",".join(reading.flags)}"')
            case ["SYST:KEY", key] if key in KEYS:
                press(key)
            case ["SYST:ERR?"]:
                replies.append(errors.pop(0) if errors else NO_ERROR)
            case _:
                errors.append('-100,"Command error"')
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


def serve(fd, host, port, on_ready=None):
    """Serve the cable on fd until it goes away (OSError)."""
    cable = Cable(fd)
    with Server((host, port), Handler) as server:
        server.latest = Latest()
        server.press = cable.press
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"SCPI on {host}:{server.server_address[1]}", flush=True)
        if on_ready:
            on_ready(server.server_address[1])
        try:
            cable.run(server.latest.set)
        finally:
            server.shutdown()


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

    try:
        serve(fd, args.host, args.port)
    except OSError as error:
        sys.exit(f"Stopped: {error}")
    except KeyboardInterrupt:
        pass
