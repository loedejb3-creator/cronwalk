from __future__ import annotations

import datetime as dt
import json

import pytest

from cronwalk.cli import main, parse_at
from cronwalk.expr import CronParseError, next_runs, parse


AT = dt.datetime(2026, 12, 1, 10, 30)  # a Tuesday


def test_parse_and_describe_basic():
    expr = parse("*/15 9-17 * * 1-5")
    assert expr.minute.values == frozenset(range(0, 60, 15))
    assert expr.hour.values == frozenset(range(9, 18))
    assert expr.dom.unrestricted and expr.month.unrestricted
    assert not expr.dow.unrestricted
    assert expr.dow.values == frozenset(range(1, 6))  # MON-FRI
    assert "every day-of-month" in expr.describe()["day-of-month"]


def test_parse_names_and_7_sunday():
    expr = parse("0 0 * JAN MON")
    assert expr.month.values == {1}
    assert expr.dow.values == {1}
    expr7 = parse("0 0 * * 7")
    assert expr7.dow.values == {0}  # 7 normalizes to Sunday


def test_parse_qmark_in_day_fields():
    expr = parse("0 0 ? * ?")
    assert expr.dom.unrestricted and expr.dow.unrestricted


def test_parse_aliases():
    assert parse("@daily").minute.values == {0}
    with pytest.raises(CronParseError):
        parse("@reboot")


def test_parse_rejects_bad_input():
    for bad in ["", "*/5 * * *", "* * * * * *", "60 * * * *", "* 24 * * *",
                "*/0 * * * *", "5-1 * * * *", "hello * * * *", "* * FOO * *",
                "0 0 32 1 *", "0 0 * 13 *", "0 0 * * 8"]:
        with pytest.raises(CronParseError):
            parse(bad)


def test_next_run_simple_minutes():
    expr = parse("*/15 * * * *")
    runs = next_runs(expr, AT, 3)
    assert runs == [
        dt.datetime(2026, 12, 1, 10, 45),
        dt.datetime(2026, 12, 1, 11, 0),
        dt.datetime(2026, 12, 1, 11, 15),
    ]


def test_next_run_strictly_after():
    expr = parse("0 * * * *")  # on the hour
    runs = next_runs(expr, dt.datetime(2026, 12, 1, 10, 0), 1)
    assert runs == [dt.datetime(2026, 12, 1, 11, 0)]


def test_next_run_respects_weekday_range():
    expr = parse("0 12 * * 1-5")  # weekdays at noon
    runs = next_runs(expr, AT, 3)
    # Dec 1 2026 is a Tuesday; its noon is still upcoming (AT is 10:30)
    assert [r.strftime("%a") for r in runs] == ["Tue", "Wed", "Thu"]
    assert all(r.hour == 12 for r in runs)


def test_next_run_specific_month_day():
    expr = parse("0 0 25 12 *")  # Christmas, midnight
    runs = next_runs(expr, AT, 2)
    assert runs == [
        dt.datetime(2026, 12, 25, 0, 0),
        dt.datetime(2027, 12, 25, 0, 0),
    ]


def test_next_run_vixie_or_semantics():
    # dom restricted to the 13th, dow restricted to Friday: Vixie cron
    # matches on the 13th OR on any Friday.
    expr = parse("0 12 13 * 5")
    runs = next_runs(expr, AT, 3)
    # Dec 2026 Fridays: 4, 11, 18...; the 13th is a Sunday (dom hit)
    assert runs[0] == dt.datetime(2026, 12, 4, 12, 0)
    assert runs[1] == dt.datetime(2026, 12, 11, 12, 0)
    assert runs[2] == dt.datetime(2026, 12, 13, 12, 0)


def test_next_run_month_names():
    expr = parse("0 0 1 JAN,FEB *")
    runs = next_runs(expr, AT, 2)
    assert runs == [dt.datetime(2027, 1, 1, 0, 0), dt.datetime(2027, 2, 1, 0, 0)]


def test_cli_text_and_exit_codes(capsys):
    assert main(["*/5 * * * *", "--at", "2026-12-01T10:30", "--next", "2"]) == 0
    out = capsys.readouterr().out
    assert "2026-12-01 10:35:00" in out
    assert "2026-12-01 10:40:00" in out

    assert main(["60 * * * *"]) == 2
    assert main(["@daily", "--at", "not-a-date"]) == 2
    assert main(["@daily", "--next", "0"]) == 2


def test_cli_explain_and_json(capsys):
    assert main(["@daily", "--at", "2026-12-01T05:00", "--explain", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["expression"] == "@daily"
    assert payload["explanation"]["minute"] == "minute in 0"
    assert payload["next"][0] == "2026-12-02T00:00:00"
    assert payload["next"][1] == "2026-12-03T00:00:00"


def test_parse_at_accepts_multiple_formats():
    assert parse_at("2026-12-01") == dt.datetime(2026, 12, 1)
    assert parse_at("2026-12-01 10:30") == dt.datetime(2026, 12, 1, 10, 30)
    assert parse_at("2026-12-01T10:30:45") == dt.datetime(2026, 12, 1, 10, 30, 45)
