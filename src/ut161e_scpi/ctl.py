"""Press a button of the multimeter through ut161e-scpi."""

import argparse
import socket
import sys
import time

from .bridge import KEYS, NO_ERROR
from .client import format_reading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("button", choices=[k.lower().replace("_", "-") for k in KEYS])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5025)
    args = parser.parse_args()
    key = args.button.upper().replace("-", "_")

    try:
        with socket.create_connection((args.host, args.port), timeout=3) as sock:
            lines = sock.makefile("rb")
            sock.sendall(f"SYST:KEY {key};:SYST:ERR?\n".encode())
            error = lines.readline().decode().strip()
            if error != NO_ERROR:
                sys.exit(f"Refused: {error or 'connection closed'}")
            time.sleep(1)  # until the meter reports its new state
            sock.sendall(b"READ?;UNIT?;CONF?\n")
            value, unit, conf = lines.readline().decode().strip().split(";")
            text = format_reading(float(value), unit.strip('"'))
            conf = conf.strip('"')
            print(f"{text}  {conf}")
    except (OSError, ValueError) as error:
        sys.exit(f"{args.host}:{args.port}: {error}")


if __name__ == "__main__":
    main()
