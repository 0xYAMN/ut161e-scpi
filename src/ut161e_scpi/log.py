"""Print the readings of a SCPI multimeter in the terminal, or as CSV."""

import argparse
import csv
import itertools
import sys
from datetime import datetime

from .client import format_reading, readings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", nargs="?", default="127.0.0.1")
    parser.add_argument("port", nargs="?", type=int, default=5025)
    parser.add_argument("-i", "--interval", type=float, default=0.5, help="seconds")
    parser.add_argument("-n", "--count", type=int, help="stop after this many")
    parser.add_argument("--csv", action="store_true", help="CSV in SI base units")
    args = parser.parse_args()

    writer = csv.writer(sys.stdout, lineterminator="\n")
    if args.csv:
        writer.writerow(["time", "value", "unit", "function"])
    try:
        source = readings(args.host, args.port, args.interval)
        for value, unit, conf in itertools.islice(source, args.count):
            now = datetime.now().astimezone()
            if args.csv:
                writer.writerow([now.isoformat(timespec="milliseconds"), value, unit, conf])
            else:
                text = format_reading(value, unit)
                print(f"{now:%H:%M:%S}  {text:>12}  {conf}")
            sys.stdout.flush()
    except (OSError, ValueError) as error:
        sys.exit(f"{args.host}:{args.port}: {error}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
