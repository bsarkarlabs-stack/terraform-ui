# 20-minute alignment review (SBE-ALIGN-20)

1. Exactly one schedule per checkout. Check the existing job list before creating one.
2. The schedule is session-only and fires only while the session is idle. If it cannot fire, review at each
   stage gate or about every 20 minutes of work, and record that it was a checkpoint, not a timer.
   Mandatory checkpoint: before handling any agent handback or user status request, compare the clock with the
   last audit entry in docs/EVIDENCE.md; if it is 20 minutes or older, launch the review first. Never run two.
3. Naina follows the `sbe-alignment` skill, read-only, on the delta since the last verdict.
4. Aarav relays corrections unchanged to the lead, records the response in docs/EVIDENCE.md and verifies closure
   at the next review.
5. A review never blocks development: independent work continues while it runs; only a finding about a
   security, data-loss or scope breach pauses the affected path until corrected.
