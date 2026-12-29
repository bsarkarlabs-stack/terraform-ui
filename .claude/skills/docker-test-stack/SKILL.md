---
name: docker-test-stack
description: Docker Compose test-stack rules for the SBE platform: unique Compose projects, isolated databases, port rules and the shared E2E stack. Use when starting, stopping or reusing a Docker stack for tests, or when changing docker-compose files.
---

# Docker test-stack rules

- Compose files are `docker-compose.yml` and `docker-compose.test.yml`. Run tests with
  `docker compose -p <unique-name> -f docker-compose.yml -f docker-compose.test.yml run --rm tests`.
- Give every run its own `-p` project name, so containers, networks and volumes never collide with another worktree.
- Tear down your own project with `down -v` when you finish. Do not remove another project's containers or volumes.
- Ports: never publish 3000, 8000, 13000 or 18000 for tests. The shared E2E stack (web 13000, API 18000) belongs to the
  agent the Tech Lead assigns it to. Check that no E2E test is running before you reuse it.
- Dev ports bind to 127.0.0.1 only. API docs are on only when `APP_ENV=local`.
- Test passwords and MCP tokens are test-only values. Never print them into logs or chat.
- Docker Desktop must be running. If a `docker` command hangs, check Docker Desktop first and report the state. Do not
  start a second build while the first is still running.
- Shell scripts must keep LF line endings (`*.sh text eol=lf` in `.gitattributes`). A CRLF script breaks in a container.
- Rebuild a container only when its image inputs changed. Reuse a passing result when nothing relevant changed.
