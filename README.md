# cronwalk

Explain cron expressions and predict their next run times. One command, pure
Python stdlib, no dependencies.

```bash
$ cronwalk "*/15 9-17 * * 1-5" --next 3 --explain
expression: */15 9-17 * * 1-5
  minute in 0,15,30,45
  hour in 9-17
  every day-of-month
  every month
  day-of-week in 1-5

2026-12-01 10:45:00
2026-12-01 11:00:00
2026-12-01 11:15:00
```

## Install

```bash
pip install cronwalk
```

or from source:

```bash
git clone https://github.com/loedejb3-creator/cronwalk.git
cd cronwalk && pip install -e .[dev] && pytest
```

## Usage

```bash
cronwalk "0 9 * * MON-FRI" --next 5        # next five runs
cronwalk "@daily" --at 2026-12-01T05:00    # runs after a fixed moment
cronwalk "*/5 * * * *" --format json       # machine-readable output
cronwalk "30 4 1,15 * *" --explain         # field-by-field breakdown
```

## What it supports

- Standard 5-field syntax: `minute hour dom month dow`
- Lists, ranges, steps (`*/5`, `1-9/2`, `1,15,30`), freely combinable
- Month names (`JAN`-`DEC`) and weekday names (`SUN`-`SAT`)
- `7` accepted as Sunday in the dow field (normalized to `0`)
- `?` in the day fields (Quartz-style alias for `*`)
- Aliases: `@yearly` `@annually` `@monthly` `@weekly` `@daily` `@midnight`
  `@hourly` (`@reboot` parses as an explicit "cannot predict" error)
- **Vixie day semantics**: if both day-of-month and day-of-week are
  restricted, a day matches when *either* field matches — the behaviour of
  real crons, which many naive calculators get wrong

## Design notes

- **Pure stdlib**: the whole library is regex + `datetime`; nothing to
  install or audit.
- **Deterministic tests**: `--at` pins the clock, so every next-run
  assertion in the test suite is fixed — including the leap-day case
  (`0 0 29 2 *` → `2028-02-29`).
- **DST caveat, documented**: predictions use naive local times. On
  clock-change days a wall-clock time may not exist (spring-forward) or may
  occur twice (fall-back); cronwalk does not shift runs across the change —
  matching how a naive cron behaves. If you schedule across DST boundaries,
  run crons in UTC.
- **Validation is strict**: out-of-range values, reversed ranges, zero
  steps, extra fields, and unknown names are rejected with field-specific
  messages. `@reboot` is rejected for `--next` because it has no clock time.
- **CI-friendly**: `--format json`, meaningful exit codes (0 valid,
  2 parse/usage error).

## Status

v0.1.0 — Python 3.9+. Tests run on 3.9-3.13 in CI.

## License

MIT
