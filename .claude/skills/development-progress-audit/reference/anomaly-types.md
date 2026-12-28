# Alert types

| Type | Trigger | Severity | Recommended action |
|---|---|---|---|
| `file_overlap` | the same file changed on two branches | high | Confirm ownership from the registry. Reassign or split. Do not merge either branch yet. |
| `duplicate_work` | two open tasks share a `topic` | high | Keep one owner. Stop or merge the other scope at the leader's decision. |
| `scope_deviation` | a branch changes files outside its `allowed` globs | high | Ask the owner of the branch to move the change or get the scope widened. |
| `shared_file_touched` | a shared file (`status.md`, decisions, CLAUDE.md, migrations, pins, package files) changed without `shared_ok` | high | Leader only. Revert the developer's copy of that file or assign it explicitly. |
| `dependency_unmet` | a task is `active` while a `depends_on` task is not `done` | high | Pause the dependent task, or record the decision that allows it. |
| `repeated_retry` | `retries` at or above the limit (3) | high | Stop retrying. Look at the last failing output and decide the fix owner. |
| `blocked` | `blocked` for more than 20 minutes | high | Name the blocker. Ask the owner only if it is a real decision. Otherwise run an independent task. |
| `idle` | `active`, commit older than 30 minutes, and no tool process alive | medium | Ask the developer for a one-line progress report. Do not interrupt a live process. |
| `done_but_dirty` | a `done` task has uncommitted files | low | Ask the developer whether the change belongs in the checkpoint or should be discarded. |
| `long_running` | a node or python process alive for more than 60 minutes | low | Information only. Check the step the process belongs to before doing anything. A build or suite may be normal. |
| `worktree_prunable` | git reports a missing worktree folder with its branch still present | low | Leader decides when the branch is integrated or abandoned, then removes it with `git worktree remove`. |

## Not an alert

- A `completed` task with a clean branch. It is recognised, and its analysis is not repeated.
- An `active` task with a live tool process and a recent commit.
- A `planned` task waiting for its dependencies. This is normal.
