"""Command-line interface for cronwalk."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from . import __version__
from .expr import CronParseError, next_runs, parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cronwalk",
        description="Explain a cron expression and predict its next run times.",
        epilog="examples:  cronwalk '*/15 9-17 * * 1-5' --next 5 --explain",
    )
    parser.add_argument("expression", help="cron expression, or an @alias like @daily")
    parser.add_argument("--next", type=int, default=3, metavar="N",
                        help="how many upcoming runs to show (default: 3)")
    parser.add_argument("--at", metavar="ISO_DATETIME", default=None,
                        help="compute runs after this moment instead of now "
                             "(e.g. 2026-12-01T10:00 or 2026-12-01 10:00:30)")
    parser.add_argument("--explain", action="store_true",
                        help="print a field-by-field breakdown")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="output format (default: text)")
    parser.add_argument("--version", action="version", version=f"cronwalk {__version__}")
    return parser


def parse_at(value: str | None) -> dt.datetime:
    if value is None:
        return dt.datetime.now()
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"invalid --at datetime: {value!r}")


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        expr = parse(args.expression)
        after = parse_at(args.at)
        if args.next < 1:
            raise ValueError("--next must be >= 1")
        runs = next_runs(expr, after, args.next)
    except (CronParseError, ValueError) as exc:
        print(f"cronwalk: error: {exc}", file=sys.stderr)
        return 2

    if args.format == "json":
        print(json.dumps({
            "expression": expr.raw,
            "after": after.isoformat(),
            "next": [r.isoformat() for r in runs],
            "explanation": expr.describe(),
        }, indent=2))
        return 0

    if args.explain:
        print(f"expression: {expr.raw}")
        for f in expr.fields():
            print(f"  {f.describe()}")
        print()
    for r in runs:
        print(r.strftime("%Y-%m-%d %H:%M:%S"))
    return 0


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
