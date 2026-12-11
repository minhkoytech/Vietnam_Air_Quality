"""What a run does when something fails, without the network."""

import pytest

from airq import load


def fail():
    raise RuntimeError("the source is down")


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
