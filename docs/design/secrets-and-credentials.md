# Secrets and credentials

Contract: master sections 11 and 17.10.

- Store references (name, ARN, opaque handle), never values, in forms, database, prompts, Git, logs, events or audit.
- Reject secret-like values in ordinary fields; keep benign tokenizer and numeric lifetime values valid.
- `SBE_MCP_TOKEN` and database passwords come from the git-ignored `.env` or the environment; never print them.
- No raw state, binary plan or patch bytes in API responses, events or audit.
- A new secret value, where ever needed, uses a separate secured input path, outside this local assignment.
- Disconnecting a client revokes its references and keeps audit history.
