"""What a run does when something fails, without the network."""

import json
from datetime import UTC, datetime

import pytest

from airq import __main__ as command
from airq import load
from airq.run_log import Run, planned_time


def fail():
    raise RuntimeError("the source is down")


@pytest.fixture
def steps(tmp_path, monkeypatch):
    """Replace every step with one that only notes its name. Returns the notes and the file of the log."""
    done, target = [], tmp_path / "run_log.jsonl"
    monkeypatch.setattr(command, "Run", lambda: Run(target))
    monkeypatch.setattr(command, "LOADERS", {name: lambda n=name: done.append(n) for name in load.LOADERS})
    for name in ("build", "publish", "check_freshness"):
        monkeypatch.setattr(command, name, lambda n=name: done.append(n))
    return done, target


def log_of(target):
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize(
    ("started_at", "planned_at"),
    [
        (datetime(2026, 12, 10, 18, 52, tzinfo=UTC), datetime(2026, 12, 10, 18, 40, tzinfo=UTC)),
        # The first scheduled run of this repository, 14 hours and 45 minutes late.
        (datetime(2026, 12, 11, 9, 25, 47, tzinfo=UTC), datetime(2026, 12, 10, 18, 40, tzinfo=UTC)),
    ],
)
def test_a_late_run_is_compared_with_the_day_it_was_meant_for(started_at, planned_at):
    assert planned_time("40 18 * * *", started_at) == planned_at


def test_one_source_down_does_not_stop_the_others(steps, monkeypatch):
    done, target = steps
    monkeypatch.setitem(command.LOADERS, "stations", fail)

    assert command.main() == 1  # so the job still turns red

    assert done == ["forecast", "cams", "weather", "map", "build", "publish", "check_freshness"]
    failed = [step for step in log_of(target) if not step["ok"]]
    assert [(step["step"], step["error"]) for step in failed] == [
        ("stations", "RuntimeError: the source is down")
    ]


def test_the_reason_of_a_failure_survives_a_long_address(tmp_path):
    def ask():
        raise RuntimeError(f"GET https://example.com/?latitude={'21.0,' * 321} failed: 503 busy")

    run = Run(tmp_path / "run_log.jsonl")
    assert not run.step("map", ask)
    error = log_of(run.target)[0]["error"]
    assert error.startswith("RuntimeError: GET https://example.com/")
    assert error.endswith("failed: 503 busy") and len(error) < 420


def test_no_page_is_written_when_a_dbt_test_fails(steps, monkeypatch):
    done, target = steps
    monkeypatch.setattr(command, "build", fail)
    assert command.main() == 1
    assert "publish" not in done
    assert [step["step"] for step in log_of(target)] == [*load.LOADERS, "build"]


def test_a_run_without_failures(steps):
    done, target = steps
    assert command.main() == 0
    assert done == [*load.LOADERS, "build", "publish", "check_freshness"]
    assert command.main("load") == 0
    assert len(log_of(target)) == 2 * len(load.LOADERS) + 3


def test_a_broken_station_does_not_stop_the_others(monkeypatch):
    asked = []

    def load_station(con, station_id):
        asked.append(station_id)
        return ["2026-12"] if station_id != 2 else fail()

    monkeypatch.setattr(load.config, "station_ids", lambda: list(range(10)))
    monkeypatch.setattr(load.openaq, "load_station", load_station)
    with pytest.raises(RuntimeError, match="1 stations failed, the first was 2"):
        load.load_stations()
    assert sorted(asked) == list(range(10))


def test_an_archive_that_is_down_is_not_asked_for_every_station(monkeypatch):
    asked = []

    def load_station(con, station_id):
        asked.append(station_id)
        fail()

    monkeypatch.setattr(load.config, "station_ids", lambda: list(range(100)))
    monkeypatch.setattr(load.openaq, "load_station", load_station)
    with pytest.raises(RuntimeError):
        load.load_stations()
    assert len(asked) < 2 * load.GIVE_UP_AFTER  # four threads may each have one more on the way
