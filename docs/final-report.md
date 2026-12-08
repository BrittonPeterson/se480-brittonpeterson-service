# Final report: Table Hold

- **Deployed at:** https://se480-brittonpeterson-service.onrender.com
- **Repository:** https://github.com/BrittonPeterson/se480-brittonpeterson-service
- **Tag submitted:** `final`

## What the service is, and who it is for

Table Hold is a small HTTP API for one game store. A player lists tables, asks when a table is free on a day, holds a table for one to six hours, and can move or cancel that hold. Errors are problem+json. The primary user is a player booking from a phone before they head to the store. The forgotten user is the group that already holds the table: a wrong answer costs them the seat, and they may never call the API.

## What shipped against the proposal, and what did not

Shipped: the eight operations in `openapi.yaml` v1, deployed on Render; `client/example.py` that lists, holds, and shows a conflict; structured JSON logs with request ids; `/health` with store counts, uptime, and commit; `/metrics` with request counts, a duration histogram, and `table_conflicts_total`; an SLO (`docs/slo.md`); a postmortem for the double booking (`docs/postmortem.md`); and this Lab 7 hazards analysis (`docs/hazards.md`).

Did not ship, on purpose and named in Known limits: a lock (or store rule) that makes overlapping confirmed holds impossible; a durable store that survives Render restarts; and login. The proposal put preventing the race after Milestone 2; Lab 7 accepts H1 in writing with evidence that the gap still stands.

## How it is built and run

The contract is `openapi.yaml`. FastAPI routers under `/v1` call plain rules in `app/rules.py` and an in-memory store. Lab 5's middleware gives every request an id, one JSON log line, and Prometheus counters; `/health` and `/metrics` are quiet so Render's probes do not drown the journey. The SLO in `docs/slo.md` measures that journey from `/metrics` (99% not 5xx and under one second). The postmortem in `docs/postmortem.md` shows why those signals still miss H1: both false 201s look healthy. Lab 7's table and SR1 turn that into a shall-never requirement whose new evidence is `tests/test_overlap_invariant.py`.

## What comes next

Make the check and the write one step (or teach the store to refuse overlaps), remove the strict xfails on the concurrency and overlap tests, add a metric that must read zero overlapping confirmed pairs, and move off the in-memory store so holds survive sleep. Until then Known limits and `docs/hazards.md` stay the record.

## Fresh-clone check

Run from the README alone on this machine (venv from `pip install -r requirements.txt`), and against the deployed URL:

- **What worked:** `python -m pytest -q` (make test), `ruff` + coverage + pip-audit (make check), `python -m uvicorn app.main:app --port 8000`, `GET /v1/tables`, and deployed `GET /health` returning `status=ok` with a commit hash.
- **What I had to guess:** nothing beyond the README for those steps. On Windows, `python` on PATH may be the Store alias; the README's Codespace path uses the devcontainer's Python, which is fine for the marker.
- **What failed:** nothing in that path. (`make` itself is not installed on this Windows host; the README documents the underlying commands, and Codespaces has `make`.)
- **The fix:** none required for the clone path. Lab 7's new overlap tests were added so `make test` still finishes green with two strict xfails.

## Safety case fragment (Lab 7, task 8)

**Claim.** Table Hold does not yet prevent hazard H1 (two confirmed reservations overlapping on the same table and window), and it says so in a way a reviewer can check: Known limits, the postmortem, and two strict expected-failure tests.

**Argument.** H1 is the worst likely loss (L1: two groups, one table). The create path still checks for overlap and then writes with nothing holding the table between those steps, so the hazardous state can persist. The response chosen in `docs/hazards.md` is accept in writing, not control: SR1 is stated as a shall-never, and the evidence on file is that the requirement does **not** hold under concurrency. That is stronger than a silent backlog item: CI stays green only while the xfails remain, and goes red the day the gap is closed if someone removes the markers early, or green without markers once a real fix lands.

**Evidence.**

- README Known limits, double-booking bullet, linking `scripts/double_hold.py`, `tests/test_concurrency.py`, and `docs/postmortem.md`.
- `tests/test_concurrency.py` — strict xfail: two in-flight creates must not both return success with one hold; today they can.
- `tests/test_overlap_invariant.py::test_no_overlapping_confirmed_holds_after_two_creates_in_flight` — Lab 7 strict xfail naming H1/SR1: after the same race, `rules.overlapping_confirmed_pairs` must be empty; today it is not.
- Render run recorded in the postmortem: 1 of 20 pairs both received 201; log lines 1 ms apart, both status 201.

**What would make the claim false.** A change that makes both strict xfails pass without the markers (one 201 and one 409, and no overlapping confirmed pair in the store), plus Known limits and this fragment updated to say H1 is controlled, would falsify the claim that the gap still stands. A missing Known-limits line, or tests that cannot fail, would falsify the claim that the service "says so in a way a reviewer can check."
