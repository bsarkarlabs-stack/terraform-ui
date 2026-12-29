---
name: devsecops-review
description: Security checks for the SBE platform before a commit or an integration: secret scanning, secret handling, token storage, logging and exposure rules. Use when staging a commit, reviewing a security-sensitive change, or handling credentials, tokens or sessions.
---

# DevSecOps checks

Run these before every commit, and again before integration.

1. Secret scan on the staged files. Look for AWS access key IDs (`AKIA`, `ASIA` plus 16 characters), GitHub tokens
   (`ghp_`, `gho_`, `github_pat_`), private key headers (`BEGIN ... PRIVATE KEY`), and any value that looks like a
   password or session secret. Report any hit. Do not commit it, and do not print the value back.
2. Never commit `.env`, `*.tfvars` with real values, state files, plan files, `.mock-source` contents from outside the
   repo, or anything under `work/` that is not a sanitized report.
3. Tokens and session secrets: store only a SHA-256 digest. Compare with `hmac.compare_digest`. Require an expiry. Never
   return a raw token from an API except once, at creation.
4. MCP and agent credentials never appear in model-visible tool arguments or responses, and never in logs.
5. Logs and API errors show a sanitized message. Do not return stack traces, SQL text, file paths from the host or
   secret names in responses.
6. Authorization is enforced in FastAPI for every route and MCP tool, not only in the UI. Check the project and target
   on each request.
7. Do not disable TLS checks, do not add `verify=False`, and do not widen CORS to `*` for authenticated routes.
8. Dependency pins: add only the pinned versions the phase file names. Report any new dependency to the Tech Lead.
9. Anything that touches credentials, production, or live AWS or GitHub needs owner authorisation first. Stop and report.
