"""Lab 7, task 6: evidence for SR1 — no overlapping confirmed holds on one table.

rules.overlapping_confirmed_pairs reads the store after the fact. The sequential
case keeps the list empty. The concurrent case leaves a pair in the store today,
so that test is a strict expected failure naming H1. Break the barrier race (or
fix the lock) and the marker comes off; CI goes red until then if the marker
is removed early.

Before trusting the xfail, run:

    python -m pytest tests/test_overlap_invariant.py -q --runxfail

The concurrent case fails with a non-empty pairs list. That is the proof the
test can fail.
"""

import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import rules, store
from app.main import app
from app.models import Requester, Reservation
from tests.conftest import TABLE, body, window

H1 = (
    "H1: two confirmed holds can overlap on one table. "
    "Lab 7 evidence for SR1; accepted in writing until the check and write are one step."
)


def test_overlapping_confirmed_pairs_is_empty_when_holds_do_not_overlap():
    store.reset()
    starts_at, ends_at = window()
    client = TestClient(app)
    first = client.post(f"/v1/tables/{TABLE}/reservations", json=body(starts_at, ends_at))
    later_start = (datetime.fromisoformat(ends_at) + timedelta(hours=1)).isoformat()
    later_end = (datetime.fromisoformat(ends_at) + timedelta(hours=3)).isoformat()
    second = client.post(f"/v1/tables/{TABLE}/reservations", json=body(later_start, later_end))
    assert first.status_code == 201
    assert second.status_code == 201
    assert rules.overlapping_confirmed_pairs(store.reservations_for(TABLE)) == []
    store.reset()


def test_overlapping_confirmed_pairs_names_a_pair_already_in_the_store():
    """The helper can fail: two overlapping confirmed rows produce one pair."""
    store.reset()
    tz = ZoneInfo("America/Chicago")
    day = (datetime.now(tz) + timedelta(days=3)).date()
    start = datetime.combine(day, datetime.min.time(), tzinfo=tz).replace(hour=14)
    requester = Requester(display_name="Lab 7", email="lab7@example.edu")
    left = Reservation(
        reservation_id="rsv_overlapleft0001",
        table_id=TABLE,
        starts_at=start,
        ends_at=start + timedelta(hours=2),
        requester=requester,
        status="confirmed",
        created_at=start,
    )
    right = Reservation(
        reservation_id="rsv_overlapright001",
        table_id=TABLE,
        starts_at=start + timedelta(hours=1),
        ends_at=start + timedelta(hours=3),
        requester=requester,
        status="confirmed",
        created_at=start,
    )
    store.RESERVATIONS[left.reservation_id] = left
    store.RESERVATIONS[right.reservation_id] = right
    pairs = rules.overlapping_confirmed_pairs(store.reservations_for(TABLE))
    store.reset()
    assert pairs == [("rsv_overlapleft0001", "rsv_overlapright001")]


@pytest.mark.xfail(strict=True, reason=H1)
def test_no_overlapping_confirmed_holds_after_two_creates_in_flight(monkeypatch):
    """SR1 evidence. After two concurrent creates for the same window, pairs must be empty."""
    store.reset()
    both_have_checked = threading.Barrier(2)
    real_find_conflict = rules.find_conflict

    def find_conflict_then_wait(*args, **kwargs):
        found = real_find_conflict(*args, **kwargs)
        try:
            both_have_checked.wait(timeout=2)
        except threading.BrokenBarrierError:
            pass
        return found

    monkeypatch.setattr(rules, "find_conflict", find_conflict_then_wait)
    starts_at, ends_at = window(day_offset=4, hour=15)

    def hold():
        client = TestClient(app, raise_server_exceptions=False)
        client.post(f"/v1/tables/{TABLE}/reservations", json=body(starts_at, ends_at))

    threads = [threading.Thread(target=hold) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    pairs = rules.overlapping_confirmed_pairs(store.reservations_for(TABLE))
    store.reset()
    assert pairs == []
