# Hazards: Table Hold

Lab 7. Losses are what a person stands to lose. Hazards are states the system can sit in. The table asks four questions of the two operations the proposal circled: create a hold, and cancel one. Rows marked **Safe for whom** come from who the service assumes its user is. The model-call row is on paper only; Table Hold does not call a language model today.

## Losses

- **L1.** A group arrives at the store and finds someone else already at the table they were told was theirs. They lose the evening they planned.
- **L2.** A group that already holds a table loses that hold without choosing to, and finds out only when they arrive or when a friend cannot join them.
- **L3.** A player who should be able to book cannot finish a hold, or cannot tell whether theirs worked, because of how the service reads a name, a clock, a body, or a dropped connection.

## Hazards

- **H1.** Two confirmed reservations overlap on the same table and window. → L1
- **H2.** A confirmed reservation exists that its requester does not know about (client never got the 201, or thinks it failed). → L1, L3
- **H3.** Players still hold confirmations, but the store no longer has those reservations. → L1, L2
- **H4.** A confirmed reservation can be cancelled by anyone who knows its id. → L2
- **H5.** Openings or a list of holds show a window as free while a confirmed hold already covers it. → L1

H1 is the top hazard by severity and likelihood once the store does real I/O. It is the Lab 5 postmortem failure. Accepted in writing in Known limits until the check and the write become one step.

## The table

Operations: **Create** = `POST /v1/tables/{table_id}/reservations`. **Cancel** = `DELETE /v1/reservations/{reservation_id}`.

| # | Operation | Guide word | Hazardous control action / state | Leads to | Cause | Controlled today by | Response |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Create | Not provided when needed | A player needs a hold and never gets a confirmed one | L3 | Validation refuses a usable request, or the process is down | Window and seats rules in `app/rules.py`; problem+json 400 bodies; `/health` and Render health checks | Control (rules + tests); Detect (health) |
| 2 | Create | Provided when it should not | Two confirmed holds overlap on the same table and window (H1) | H1 → L1 | Check-then-insert with no lock (`rules.find_conflict` then store write) | Sequential creates: 409 + `table_conflicts_total`. Concurrent: nothing prevents H1. Named in Known limits; `tests/test_concurrency.py` | Accept in writing |
| 3 | Create | Provided too early / late / out of order | A hold is confirmed for a start already in the past | L1, L3 | Clock skew or a missing past check | `rules.window_errors(..., check_past=True)`; tests for past starts | Control |
| 4 | Create | Stopped too soon / held too long | A hold shorter than 1 hour or longer than 6 is confirmed | L1 | Bounds not applied | `MIN_LENGTH` / `MAX_LENGTH` in `app/rules.py`; unit and contract tests | Control |
| 5 | Cancel | Not provided when needed | A player needs to free a table and cannot | L3 | Lost reservation id; no login to look holds up by email | Id returned in create body and `Location` header; Known limits: no login | Accept in writing |
| 6 | Cancel | Provided when it should not | Someone else cancels a group's confirmed hold (H4) | H4 → L2 | Reservation id is the only key; DELETE has no auth | None. Spec and README Known limits say so | Accept in writing |
| 7 | Cancel | Provided too early / late / out of order | Cancel arrives after the group is already seated; store says cancelled, they still sit | L2 | Cancel is allowed any time before or during the window | None for "too late relative to arrival". Cancel of an already-cancelled hold is 204 and a no-op | Accept in writing |
| 8 | Cancel | Stopped too soon / held too long | Does not apply: cancel has no duration. The hold's duration is owned by create/patch. | — | — | — | N/A (no duration on cancel) |
| 9 | Create | **Safe for whom** | A player whose email the pattern rejects never gets a hold | L3 | `Requester.email` uses a simple `[^@]+@[^@]+\.[^@]+` pattern | 400 naming the field; they can change the address. Plus-tags and some valid forms may still fail | Detect (actionable 400); Accept residual pattern gaps in writing |
| 10 | Create | **Safe for whom** | A player who omits a time-zone offset, or assumes another zone than the table's `America/Chicago`, never gets a hold or books the wrong civil hour | L3 | `AwareDatetime` requires an offset; tables are seeded in Chicago only | 400 on missing offset; openings and conflict text name the table zone | Control (offset required); Accept single-zone seed store |
| 11 | Create | **Safe for whom** | A player on a phone whose request drops after the server wrote the hold believes they have no table (H2), while the seat is taken | H2 → L1, L3 | No idempotency key; create is not safely retried | None. Retry can 409 against their own unknown hold | Accept in writing |
| 12 | Create | **Safe for whom** | A wheelchair user cannot tell from list-tables alone which tables they can use without reading each table | L3 | `wheelchair_accessible` is on the table but list has no filter for it | Field is present on each table in `GET /v1/tables`; no `wheelchair_accessible=` query | Accept in writing |
| 13 | Create | Model call (on paper) | If a model were asked "when is Table 4 free?" and answered with a confident wrong stretch, a player would book into a taken window | H1 or H5 → L1 | Wrong fluent answer; also slow/down/over-budget like any dependency | N/A today — openings are computed in `rules.free_stretches`, not by a model | Remove (do not add an unverified model to this path); if added later: Detect + Control against store |

## Safety requirements

- **SR1.** The service shall never have two confirmed reservations that overlap on the same table. (H1) Evidence: `tests/test_overlap_invariant.py::test_no_overlapping_confirmed_holds_after_two_creates_in_flight` (strict xfail, Lab 7); `tests/test_concurrency.py` (strict xfail, Lab 5); sequential refusal in create path + `table_conflicts_total`. Gap named in Known limits and `docs/postmortem.md`.
- **SR2.** The service shall always refuse a create whose window overlaps an existing confirmed hold when requests are handled one at a time. (H1, sequential case) Evidence: reservation conflict tests; `client/example.py` conflict path; metric `table_conflicts_total`.
- **SR3.** The service shall always refuse a hold that starts in the past, is outside open hours, or is shorter than one hour or longer than six. (related to create guide words) Evidence: `tests/test_rules.py`, create/patch tests, `openapi.yaml` descriptions.
- **SR4.** The service shall always say in Known limits that a reservation id is enough to cancel a hold and that the in-memory store drops every hold on restart. (H3, H4) Evidence: README Known limits; this file rows 5–7; `/health` `store` counts (contents not durable).
- **SR5.** The service shall always log each create and cancel with a request id and a route template, never the reservation id or the requester's name or email. (supports Detect on H1/H2 after the fact) Evidence: `app/observability.py`; `tests/test_observability.py`.

## Second review (task 7)

Reviewed by Cursor against the three handout questions after this draft, not before. Input only; each point checked against Table Hold.

**Kept.** Safe for whom: the table originally under-weighted a dropped connection after a successful create (H2). Row 11 was added so the person who never saw the 201 is named, and so retry-as-duplicate is visible as a real outcome. That matches how create works today (no idempotency key).

**Rejected.** Evidence suggestion to treat `table_conflicts_total` alone as proof of SR1. Rejected because that counter only moves when a create is refused; it stays quiet when two 201s both land, which is exactly H1. SR1's evidence is the overlap invariant test and the concurrency xfail, not the conflict counter.
