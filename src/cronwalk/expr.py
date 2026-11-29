"""Cron expression parsing for cronwalk.

Supports the standard 5-field cron syntax (Vixie/POSIX semantics):

    minute(0-59) hour(0-23) day-of-month(1-31) month(1-12) day-of-week(0-7)

Each field accepts ``*``, lists (``a,b,c``), ranges (``a-b``), steps
(``*/n``, ``a-b/n``) and names for months (JAN-DEC) and weekdays
(SUN-SAT, with 7 == Sunday). ``?`` is accepted in day fields as an alias
for ``*`` (Quartz compatibility). The ``@yearly @annually @monthly
@weekly @daily @midnight @hourly`` shorthands are supported, as is
``@reboot`` (which parses but cannot be predicted).

Semantics notes:
- A day matches when: both day fields unrestricted -> always; only one
  restricted -> that one must match; both restricted -> either matching
  counts (Vixie cron behaviour).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Iterable

MONTH_NAMES = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}
DOW_NAMES = {"SUN": 0, "MON": 1, "TUE": 2, "WED": 3, "THU": 4, "FRI": 5, "SAT": 6}

ALIASES = {
    "@yearly": "0 0 1 1 *",
    "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *",
    "@weekly": "0 0 * * 0",
    "@daily": "0 0 * * *",
    "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}

FIELD_SPECS = {
    0: ("minute", 0, 59),
    1: ("hour", 0, 23),
    2: ("day-of-month", 1, 31),
    3: ("month", 1, 12),
    4: ("day-of-week", 0, 7),
}


class CronParseError(ValueError):
    """Raised for invalid cron expressions."""


@dataclass(frozen=True)
class Field:
    """One cron field: the allowed integer values plus how it was written."""

    name: str
    tokens: tuple[str, ...]
    values: frozenset[int]
    unrestricted: bool = field(default=False)

    def describe(self) -> str:
        if self.unrestricted:
            return f"every {self.name}"
        ordered = sorted(self.values)
        return f"{self.name} in {summarize(ordered)}"


def summarize(values: Iterable[int]) -> str:
    """Render a sorted int list with compact ranges, e.g. 0-5,10,55."""
    vals = list(values)
    if not vals:
        return "(none)"
    parts: list[str] = []
    start = prev = vals[0]
    for v in vals[1:] + [None]:
        if v is not None and v == prev + 1:
            prev = v
            continue
        if start == prev:
            parts.append(str(start))
        elif prev == start + 1:
            parts.append(f"{start},{prev}")
        else:
            parts.append(f"{start}-{prev}")
        if v is not None:
            start = prev = v
    return ",".join(parts)


@dataclass(frozen=True)
class CronExpr:
    raw: str
    minute: Field
    hour: Field
    dom: Field
    month: Field
    dow: Field

    def fields(self) -> tuple[Field, ...]:
        return (self.minute, self.hour, self.dom, self.month, self.dow)

    def describe(self) -> dict[str, str]:
        return {f.name: f.describe() for f in self.fields()}


def _to_int(token: str, low: int, high: int, name: str, names: dict[str, int] | None) -> int:
    if names and token.upper() in names:
        value = names[token.upper()]
    else:
        if not re.fullmatch(r"\d+", token):
            raise CronParseError(f"{name}: {token!r} is not a number or known name")
        value = int(token)
    if value < low or value > high:
        raise CronParseError(f"{name}: {token!r} is out of range ({low}-{high})")
    return value


def _parse_term(term: str, low: int, high: int, name: str,
                names: dict[str, int] | None) -> tuple[set[int], bool]:
    """Parse one comma-separated term (range[/step] or *[/step])."""
    if term == "":
        raise CronParseError(f"{name}: empty field")
    base, sep, step_s = term.partition("/")
    if sep:
        if not re.fullmatch(r"\d+", step_s) or int(step_s) == 0:
            raise CronParseError(f"{name}: step must be a positive integer, got {step_s!r}")
        step = int(step_s)
    else:
        step = 1

    if base == "*":
        values = set(range(low, high + 1, step))
        unrestricted = sep == "" and step == 1
        return values, unrestricted

    if "-" in base:
        first, _, second = base.partition("-")
        a = _to_int(first, low, high, name, names)
        b = _to_int(second, low, high, name, names)
        if a > b:
            raise CronParseError(f"{name}: range {base!r} is reversed")
        values = set(range(a, b + 1, step))
        return values, False

    # Single value, possibly with a step (meaningless but tolerated: a/n == a).
    a = _to_int(base, low, high, name, names)
    return {a}, False


def _parse_field(index: int, text: str, allow_qmark: bool,
                 names: dict[str, int] | None) -> Field:
    name, low, high = FIELD_SPECS[index]
    if allow_qmark and text in ("?",):
        text = "*"
    if text in ("*", "?"):
        return Field(name, (text,), frozenset(range(low, high + 1)), True)

    seen_values: set[int] = set()
    tokens: list[str] = []
    for term in text.split(","):
        values, unrestricted = _parse_term(term, low, high, name, names)
        seen_values |= values
        tokens.append(term)
        if unrestricted:
            return Field(name, ("*",), frozenset(range(low, high + 1)), True)
    if not seen_values:
        raise CronParseError(f"{name}: field matched no values")
    return Field(name, tuple(tokens), frozenset(seen_values), False)


def parse(expression: str) -> CronExpr:
    """Parse a cron expression or @alias into a CronExpr."""
    if not isinstance(expression, str) or not expression.strip():
        raise CronParseError("expression is empty")

    raw = expression.strip()
    normalized = raw
    if raw.lower() in ALIASES:
        normalized = ALIASES[raw.lower()]
    elif raw.lower() == "@reboot":
        raise CronParseError("@reboot cannot be predicted (no fixed clock time)")

    parts = normalized.split()
    if len(parts) != 5:
        raise CronParseError(
            f"expected 5 fields (minute hour dom month dow), got {len(parts)}"
        )

    minute = _parse_field(0, parts[0], False, None)
    hour = _parse_field(1, parts[1], False, None)
    dom = _parse_field(2, parts[2], True, None)
    month = _parse_field(3, parts[3], False, MONTH_NAMES)
    dow = _parse_field(4, parts[4], True, DOW_NAMES)
    dow = dow if 7 not in dow.values else Field(
        dow.name, dow.tokens, frozenset(0 if v == 7 else v for v in dow.values),
        dow.unrestricted,
    )
    return CronExpr(raw=raw, minute=minute, hour=hour, dom=dom, month=month, dow=dow)


def _day_matches(expr: CronExpr, date: dt.date) -> bool:
    dom_hit = date.day in expr.dom.values
    # cron dow: 0=Sunday; python weekday(): Monday=0 .. Sunday=6
    dow_hit = ((date.weekday() + 1) % 7) in expr.dow.values
    month_hit = date.month in expr.month.values
    if not month_hit:
        return False
    if expr.dom.unrestricted and expr.dow.unrestricted:
        return True
    if expr.dom.unrestricted:
        return dow_hit
    if expr.dow.unrestricted:
        return dom_hit
    return dom_hit or dow_hit  # both restricted: Vixie OR semantics


def _candidate_times(expr: CronExpr, date: dt.date) -> list[dt.time]:
    out: list[dt.time] = []
    for hour in sorted(expr.hour.values):
        for minute in sorted(expr.minute.values):
            out.append(dt.time(hour, minute))
    return out


def next_runs(expr: CronExpr, after: dt.datetime, count: int,
              max_days: int = 366 * 5) -> list[dt.datetime]:
    """Return up to ``count`` next run datetimes strictly after ``after``.

    Uses naive local datetimes (documented DST caveat in the README).
    """
    if count < 1:
        raise ValueError("count must be >= 1")
    results: list[dt.datetime] = []
    date = after.date()
    seen_for_date = False
    for _ in range(max_days):
        if _day_matches(expr, date):
            for time in _candidate_times(expr, date):
                candidate = dt.datetime.combine(date, time)
                if candidate <= after:
                    continue
                results.append(candidate)
                if len(results) == count:
                    return results
        date += dt.timedelta(days=1)
        seen_for_date = True
    raise CronParseError(f"no matching time within {max_days} days (check month/day fields)")
