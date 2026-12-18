"""The pure parts of the load test (backend/loadtest/run.py): it never leaves this computer, and it can see a drone
flying twice."""
from datetime import datetime, timedelta

import pytest

from loadtest.run import overlaps, pct, require_local


@pytest.mark.parametrize("url", [
    "http://localhost:8123", "http://127.0.0.1:8123", "http://[::1]:8123",
    "postgresql+asyncpg://user:secret@localhost:5432/dronex_e2e_0123abcd"])
def test_local_addresses_pass(url):
    assert require_local(url) == url


@pytest.mark.parametrize("url", [
    "https://dronex-api.onrender.com", "http://192.168.1.10:8000", "http://0.0.0.0:8000", "http://localhost.example.com",
    "http://localhost@example.com", "postgresql+asyncpg://user:secret@ep-x.eu-central-1.aws.neon.tech/dronex",
    "postgresql:///dronex", "example.com"])
def test_anything_else_stops_the_run(url):
    with pytest.raises(SystemExit) as e:
        require_local(url)
    assert "not a local address" in str(e.value) and "secret" not in str(e.value)


def test_overlapping_flights_of_one_drone_are_found():
    t = lambda m: datetime(2026, 12, 18, 12) + timedelta(minutes=m)  # noqa: E731
    back_to_back = [("DX-01", t(0), t(10)), ("DX-01", t(10), t(20)), ("DX-02", t(5), t(15))]  # another drone may overlap
    assert overlaps(back_to_back) == []
    late = ("DX-01", t(19), t(30))
    assert overlaps(back_to_back + [late]) == [(("DX-01", t(10), t(20)), late)]
    # a short flight inside a long one does not hide the long one from the next
    assert len(overlaps([("DX-01", t(0), t(30)), ("DX-01", t(1), t(2)), ("DX-01", t(20), t(40))])) == 2


def test_percentile():
    assert pct([], 95) == 0
    assert pct([3, 1, 2], 50) == 2
    assert pct(list(range(1, 101)), 95) == 95
