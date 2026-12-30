# Two delivery teams on Laptop 1 (owner directive, 2026-12-30; D-022)

Laptop 2 has its own team: [plan](LAPTOP_2_DEVELOPMENT_PLAN.md). Current assignments: [task register](TASK_REGISTER.md).

Aarav dispatches, integrates and is the only committer on Laptop 1 (branch `dev`, D-036). Kavya coordinates development, Meera owns QA
clearance, Vikram reliability, Naina audits. Subagents cannot launch agents: a team lead reviews, unblocks and
proposes assignments; Aarav dispatches them.

| | Team 1 · Stages A-D | Team 2 · Stages E-F (user priority) |
|---|---|---|
| Lead | Isha Kapoor | Kabir Joshi |
| Developers | Arjun, Rohan, Ananya, Aditya, Neha, Sana | Priya, Karan, Omkar, Tanvi, Neha (F06) |
| Reliability | Nikhil (compose, boot) | Omkar (validator), Tanvi (recovery) |
| QA | Aman (API, data), Ritu (browser) | Zoya (security, workflow) |

Order in each team: implement -> focused tests -> independent verification -> defect fix -> integrate and commit on
`dev` -> team E2E. Then one cross-stage A-F E2E on the committed SHA. G-K follow as capacity permits.
Shared files have one writer at a time; cross-team needs are reported to Aarav.
Concurrency: at most 8 agents on this host (free memory observed 0.2-0.9 GB).
