"""Read, log and press buttons of the multimeter through ut161e-scpi."""

import argparse
import csv
import itertools
import math
import os
import sys
import time
from datetime import datetime

from .client import Meter, format_reading
from .protocol import KEYS
from .server import NO_ERROR

SETTLE = 1.0  # seconds until the meter reports its new state


def read(meter, args):
    print(format_reading(meter.read()).strip())


def log(meter, args):
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if args.csv:
        writer.writerow(["time", "value", "unit", "function", "range", "flags"])
    for n in itertools.count(1):
        r = meter.read()
        now = datetime.now().astimezone()
        if args.csv:
            writer.writerow([
                now.isoformat(timespec="milliseconds"), r.value, r.unit,
                r.configuration, r.full_scale, " ".join(r.flags),
            ])
        else:
            print(f"{now:%H:%M:%S}  {format_reading(r)}")
        sys.stdout.flush()
        if n == args.count:
            break
        time.sleep(args.interval)


def press(meter, args):
    error = meter.press(args.button.upper().replace("-", "_"))
    if error != NO_ERROR:
        sys.exit(f"Refused: {error}")
    time.sleep(SETTLE)
    read(meter, args)


def count(text):
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def interval(text):
    seconds = float(text)
    if not (math.isfinite(seconds) and seconds >= 0):
        raise argparse.ArgumentTypeError("must be 0 or more")
    return seconds


def parse(argv):
    connection = argparse.ArgumentParser(add_help=False)
    connection.add_argument("--host", default="127.0.0.1")
    connection.add_argument("--port", type=int, default=5025)

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(function, help):
        sub = commands.add_parser(function.__name__, help=help, parents=[connection])
        sub.set_defaults(function=function)
        return sub

    command(read, "print one reading")
    sub = command(log, "print readings until Ctrl+C")
    sub.add_argument("-i", "--interval", type=interval, default=0.5, help="seconds")
    sub.add_argument("-n", "--count", type=count, help="stop after this many")
    sub.add_argument("--csv", action="store_true", help="CSV in SI base units")
    sub = command(press, "press a button of the meter")
    sub.add_argument("button", choices=[k.lower().replace("_", "-") for k in KEYS])
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    try:
        with Meter(args.host, args.port) as meter:
            args.function(meter, args)
            sys.stdout.flush()
    except BrokenPipeError:  # stdout's reader left, e.g. `| head`
        # Python flushes stdout again on exit: give it somewhere to go
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (OSError, ValueError) as error:
        sys.exit(f"{args.host}:{args.port}: {error}")
    except KeyboardInterrupt:
        pass
