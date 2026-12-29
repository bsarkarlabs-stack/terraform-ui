# Agent skill index

Each named agent has a separate procedure, hard case and expected handoff. The project contains 22 personal skills and 10 reusable specialties. An agent preloads its own procedure and one relevant specialty. Read other guidance only for an actual dependency.

## Shared procedures

| Skill | Purpose |
|---|---|
| [sbe-alignment](.claude/skills/sbe-alignment/SKILL.md) | Audit task drift at each scheduled check or gate transition. |
| [sbe-cursor](.claude/skills/sbe-cursor/SKILL.md) | Build the private MCP boundary and simulated Cursor execution. |
| [sbe-data](.claude/skills/sbe-data/SKILL.md) | Change or test PostgreSQL 16, Alembic, leases and SSE durability. |
| [sbe-delivery](.claude/skills/sbe-delivery/SKILL.md) | Verify simulated workflows and controlled final platform Git delivery. |
| [sbe-fullstack](.claude/skills/sbe-fullstack/SKILL.md) | Implement a vertical portal slice across Next.js, TypeScript and FastAPI. |
| [sbe-inventory](.claude/skills/sbe-inventory/SKILL.md) | Review dynamic selectors, inventory provenance and S4 resource routing. |
| [sbe-qa](.claude/skills/sbe-qa/SKILL.md) | Verify a candidate independently and report test quality honestly. |
| [sbe-reliability](.claude/skills/sbe-reliability/SKILL.md) | Prepare a safe Windows, Docker and PostgreSQL environment. |
| [sbe-security](.claude/skills/sbe-security/SKILL.md) | Review identity, tenant isolation, redaction and release readiness. |
| [sbe-validation](.claude/skills/sbe-validation/SKILL.md) | Check Stage F controls and offline validation without rewriting HCL. |

## Individual procedures

| Personal skill | Role | Required handoff |
|---|---|---|
| [Aarav Mehta](.claude/skills/sbe-aarav-mehta/SKILL.md) | Acting Owner, PM and Senior Developer Lead | Task decisions, local and live gate states, QA verdict, published SHA or honest delivery hold. |
| [Naina Kapoor](.claude/skills/sbe-naina-kapoor/SKILL.md) | Second Owner and alignment reviewer | Timestamp, task, clause, evidence, verdict, accountable lead and next verification. Use one line when aligned. |
| [Kavya Rao](.claude/skills/sbe-kavya-rao/SKILL.md) | Development Lead | Dependency order, reviewed diff references, consumer test IDs and outstanding contract risks. |
| [Meera Shah](.claude/skills/sbe-meera-shah/SKILL.md) | QA Lead | Matrix by stage, exact candidate, missing cases and independent verdict. Exclude all live claims without real evidence. |
| [Vikram Sen](.claude/skills/sbe-vikram-sen/SKILL.md) | Reliability Lead | Service versions, isolated resource map, restart timings, residual risks and readiness result. |
| [Arjun Nair](.claude/skills/sbe-arjun-nair/SKILL.md) | Senior Application Developer · API and data | Transaction trace, one-head evidence, role checks and regression cases for conflicting writes. |
| [Isha Kapoor](.claude/skills/sbe-isha-kapoor/SKILL.md) | Senior Application Developer · Web | Field coverage and browser traces for loading, empty, denied, ready and reconnect states. |
| [Kabir Joshi](.claude/skills/sbe-kabir-joshi/SKILL.md) | Senior Application Developer · Platform integration | Contract matrix, idempotency demonstration and proof no client HCL or workflow was edited. |
| [Neha Verma](.claude/skills/sbe-neha-verma/SKILL.md) | Developer 01 · Dashboard and requests | Component tests and a browser trace of both request origins with no manual refresh. |
| [Rohan Das](.claude/skills/sbe-rohan-das/SKILL.md) | Developer 02 · Request service | Paired origin tests, duplicate counts, denial evidence and resulting state transitions. |
| [Ananya Reddy](.claude/skills/sbe-ananya-reddy/SKILL.md) | Developer 03 · Resource forms | Positive and negative fixtures for each form, visible errors, review summary and keyboard navigation. |
| [Aditya Bose](.claude/skills/sbe-aditya-bose/SKILL.md) | Developer 04 · Discovery and identity | Eligibility table for exact, ambiguous, stale, missing and wrong-project records. |
| [Priya Iyer](.claude/skills/sbe-priya-iyer/SKILL.md) | Developer 05 · MCP and workspace | Two-session transcript with synthetic identifiers, bounded errors and unchanged source on submit. |
| [Karan Malhotra](.claude/skills/sbe-karan-malhotra/SKILL.md) | Developer 06 · Validation | Negative pre-init cases, offline check results and a one-commit proof in a disposable local repository. |
| [Sana Khan](.claude/skills/sbe-sana-khan/SKILL.md) | Developer 07 · Onboarding and identity | Two-tenant onboarding, revocation, stale draft and failed save cases with no leaked configuration. |
| [Dev Patel](.claude/skills/sbe-dev-patel/SKILL.md) | Developer 08 · Runs and approvals | Run timeline and negative tests for wrong target, self-approval, stale or replaced plans and redaction. |
| [Nikhil Banerjee](.claude/skills/sbe-nikhil-banerjee/SKILL.md) | Senior Reliability Developer 01 · Local platform | Sanitized tool versions, service readiness, isolated PostgreSQL 16 run, exact dependency resolution and resource checks. |
| [Tanvi Kulkarni](.claude/skills/sbe-tanvi-kulkarni/SKILL.md) | Senior Reliability Developer 02 · Recovery | Timeline, row counts, visible event IDs and repeatable restart tests on disposable data. |
| [Omkar Gupta](.claude/skills/sbe-omkar-gupta/SKILL.md) | Senior Reliability Developer 03 · Isolation | No-egress proof, resource-limit outcomes, digest evidence and comparison against a known-good controlled fixture. |
| [Ritu Saxena](.claude/skills/sbe-ritu-saxena/SKILL.md) | QA 01 · Browser and UX | Case counts by identity and viewport, sanitized screenshots or traces, failures and a reproducible retest. |
| [Aman Singh](.claude/skills/sbe-aman-singh/SKILL.md) | QA 02 · API and persistence | Exact failing or passing assertions, request counts and database invariants on a fresh PostgreSQL 16 instance. |
| [Zoya Mirza](.claude/skills/sbe-zoya-mirza/SKILL.md) | QA 03 · Security and workflow | Sanitized positive and negative evidence, unchanged real resources and explicit pending real checks. |

## Small assignment format

```text
Task / test ID =
Base and permitted paths =
Objective / acceptance check =
One relevant contract or master clause =
Known failure and forbidden effects =
Return changed paths, evidence, verdict and next action.
```

Use [the roster](TEAMS.md) for exact agent IDs. Never load every role's instructions into one context. A skill can describe how to verify something. Only execution evidence proves the result.
