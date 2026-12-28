# Design: what Cursor may see (data sharing with AI models)

Status: recommendation only. Nothing is decided here. The owner (and, for client code, the client contract) decides.
Question from owner: may Terraform source code be sent to Cursor's AI models?
Related: status.md item S3, plan phase M2 (T-2.x, T2-07), skill `mcp-cursor-tools`.

## Short answer (recommended)

Yes, but only under these conditions:

1. Cursor is used through a company plan (Teams or Business), not a personal account.
2. Privacy Mode is turned on and enforced by an admin for every member.
3. Models that are outside Cursor's zero-data-retention (ZDR) agreements stay disabled.
4. The AI workspace contains source code only, never secrets, real account values, state files or plans.
5. The client contract (SBE) allows sending its code to third-party AI providers. If it does not, the AI works only on a sanitized copy.

Until all five are confirmed in writing, the AI workspace uses sanitized sample code only (`tests/fixtures/`), not the real SBE repository.

## Current setup (owner's statement, 28 Dec 2026)

- The Cursor account in use is the owner's **personal** setup, not a company Teams or Business plan.
- Condition 1 above is therefore **not met yet**. Condition 2 (Privacy Mode enforced by an admin) cannot be enforced on a personal account; the owner must turn Privacy Mode on in their own Cursor settings and keep it on.
- Until a company plan and client approval exist, the AI works only on sanitized sample code (`tests/fixtures/`), not on the real SBE Terraform source.
- Personal use on the platform's own sample code is acceptable with Privacy Mode on. Using the personal account on client code needs the client contract and the company's approval first.

## Model choice (owner decides in Cursor, not in this repo)

- The AI model is chosen by the owner inside Cursor's own settings. This repo does not set, pin, or recommend a model name, and no config file here selects one.
- The only condition the platform relies on: the model chosen in Cursor must be inside the company's approved list (zero-data-retention, or admin-approved in the Cursor dashboard).
- Changing the model later is also a Cursor-side change. It does not require a code change or a new decision entry here, but the owner records it in the Cursor dashboard (not in the repo).

## What the sources say (checked on the web, 28 Dec 2026)

- When AI features are used, prompts and code context are sent to model providers (OpenAI, Anthropic, Google, and others).
- With Privacy Mode on, Cursor enforces zero-data-retention agreements with the providers. On Teams plans, Privacy Mode is on by default and an admin can force it so members cannot switch it off.
- Models that need data retention by the provider fall outside ZDR. They are off by default and need admin approval. For Enterprise customers and accounts with Privacy Mode on, requests to such models fail until approved.
- If you use your own provider API keys, ZDR does not apply; the provider's own policy applies.
- Without Privacy Mode, ZDR is not guaranteed (a Cursor staff reply on the community forum says so).
- Abuse detection can store data even with Privacy Mode (Cursor's overview says so).
- `.cursorignore` (root file, `.gitignore` syntax) blocks matching files from indexing and the Agent, but it is best-effort. Terminal commands and MCP tools can still read ignored files, and a file already opened in chat may still be sent. It is not a security boundary.
- From Cursor 3.11 the ignore setting moved to Cursor Settings > Indexing > Ignore Files.

Sources: [Cursor privacy and data governance (enterprise docs)](https://cursor.com/docs/enterprise/privacy-and-data-governance), [Cursor privacy](https://cursor.com/help/security-and-privacy/privacy), [Cursor data use overview](https://cursor.com/data-use), [Cursor ignore files](https://cursor.com/docs/context/ignore-files).

The community forum and third-party pages were not used as authority. Re-check the official pages and the owner's Cursor dashboard before relying on any detail (for example the model list and the plan limits).

## Data classes and what may go to the AI

| Data | May go to Cursor AI? | Why |
|---|---|---|
| Terraform source code (`.tf`) without real values | Yes, once the 5 conditions above hold | Needed for the work; contains resource names and structure |
| `terraform.tfvars` with real values | No | Real account and network values |
| `*.tfstate`, state backups | No, never | Can contain secrets and full resource details |
| Saved plan files (`*.tfplan`) | No, never | Can contain secret values |
| `.env`, tokens, keys, certificates | No, never | Credentials |
| AWS account IDs, role ARNs, KMS ARNs | No (use variables; real values come from the registry) | Account routing data |
| Git history with old secrets | No; check before using a repo | Old commits can hold secrets |
| Client-specific names and IPs | Only if the client contract allows | Client confidentiality |

## How the platform applies this (planned, M2)

1. The AI works only in a disposable clone (already in the plan). The clone is created by the backend from the source repo, not from the owner's working tree.
2. The backend does not copy `*.tfstate`, `*.tfplan`, `.env*`, or `*.tfvars` with real values into the clone. Real values come from the registry at plan time, in GitHub Actions, not in the AI workspace.
3. The clone also gets a `.cursorignore` as an extra layer (best-effort, see above).
4. Because the MCP tools and terminal can read ignored files, the rule is simpler: if a file must never reach the AI, it must not exist in the clone at all.
5. The MCP tools return only the data each tool needs (the request, the schema, sanitized inventory). They never return raw AWS responses that could contain secrets.

## What the owner must confirm (answers needed)

1. Which Cursor plan does the company use: Teams, Business, Enterprise, or a personal account?
2. Is Privacy Mode enforced for all members? (Admin dashboard, Cursor settings.)
3. Are any non-ZDR models enabled? (If unknown, they should be disabled.)
4. Does the SBE client contract allow sending its code to third-party AI providers?
5. Who may use Cursor on the platform (names or roles, not personal data in the repo)?

## Action items (owner)

- Check the Cursor plan and Privacy Mode in the dashboard; save a screenshot in the company's private records (not in this repo).
- Confirm the client contract point in question 4.
- Keep the AI workspace on sanitized sample code until both are confirmed.
