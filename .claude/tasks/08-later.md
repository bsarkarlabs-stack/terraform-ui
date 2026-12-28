# Later (not scheduled)

Each item needs an owner decision before it starts.

- [ ] L-1 Cursor background worker (phase 2). Blocked by: Cursor SDK billing, plan limits, and organisation approval for sending source code to the model. Also needs queue idempotency, retries, timeout, cancellation.
- [ ] L-2 Cursor extension panel (Q1 option B). Same API as the portal; no backend change.
- [ ] L-3 GitHub Team or Enterprise upgrade. Only if SBE or production needs branch protection or environment reviewers. Currently not needed (owner decision).
- [ ] L-4 Drift detection job (`terraform-drift.yml`), read-only plan on a schedule.
- [ ] L-5 Destroy workflow: disabled by default; separate policy and approval.
- [ ] L-6 SBE EKS-dependent stacks; needs runner network design for private endpoint.
- [ ] L-7 Future client onboarding: separate source repo, automation repo, state, IAM, credentials, and audit namespace per client. Isolation tests across two clients.
- [ ] L-8 Secret-value entry path (write-only or ephemeral) for new secrets.
