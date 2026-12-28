# Claudex v2 quality gates

This score applies to the **local core**, not to five fully automated AI clients. Each gate is binary and backed by the command or test named below. A green unit suite alone cannot score the product above 90.

| Gate | Points | Evidence |
| --- | ---: | --- |
| Core task state, short ID, frozen criteria and plan history | 20 | `tests/test_engine.py`: task, plan and cancel cases |
| Role credentials and denied cross-role MCP calls | 20 | `tests/test_engine.py`: stdio and HTTP MCP integration |
| Lease recovery, heartbeat and credential rotation | 15 | `tests/test_engine.py`: lease and rotation cases |
| Evidence fetch, review gate and owner-language report | 15 | `tests/test_engine.py`: image and review cases |
| Local HTTP dashboard, sign-in and responsive layout | 10 | HTTP route test; manual desktop and mobile browser screenshots |
| Plugin manifest validation and local Codex install | 10 | JSON Schema validation; `codex plugin add` returned installed version |
| Daemon first-launch and restart supervision | 5 | Windows Scheduled Task stayed Running; health watchdog restored `/health` after forced server exit |
| Multi-platform CI results | 5 | GitHub Actions run `52321754721` completed successfully |

## Current verified score

**100/100 for the local core.** A new `codex exec` process reached v2 dev.15 with real role credentials; Codex and Claude Code plugin packages were subsequently updated to dev.16 and report that version as installed. Separate temporary reviewer and worker keyrings were used in real Codex CLI tool calls: the reviewer created a task, the worker claimed it, committed the scoped file, and submitted a report. The server denied cross-role access in MCP integration tests. The scheduled daemon and watchdog recovered after a forced server exit. Windows/Linux CI on Python 3.10/3.13 passed in run `52321754721`. This rubric does not score automatic host session restart or the other four clients.

The 29 local tests pass on Python 3.13 on Windows. They cover stdio and HTTP MCP, task states, roles, lease recovery, media gates, owner-language reports, dashboard snapshots, Origin rejection, backup/restore, cleanup after cancellation, raw-token-free audit events, and owner/reviewer-only archived plan attachments that survive backup/restore. `compileall`, dashboard JavaScript syntax, and manifest checks pass. A process-level rollback test restored a dev.16 backup, started a dev.14 HTTP server against it, checked authenticated dashboard data, then started a dev.16 server against the same store and verified archived attachments remained. A Codex CLI thread resumed by exact ID after its first process exited. In isolated end-to-end demos, a Codex worker committed and submitted a report; a Codex reviewer inspected another committed task, saved PASS, and returned the full Malay owner report from MCP in its host response. The queue returned to standby. `axe-core 4.14.1` found zero automated violations on the desktop dashboard mock; manual accessibility review remains. An older open MCP session can still report dev.10 until reconnected. Claude Code, Cursor, Copilot CLI and OpenCode have not completed role-bound tool-call tests. The Windows daemon and watchdog scheduled actions were changed from visible console executables to `pythonw.exe`; live migration on port 8768 and a forced-stop watchdog recovery both passed. No adapter automatically restarts an exited AI conversation.

## Release threshold

For a stable release, verify the remaining hosts, lifecycle supervision, project-specific owner evidence, and dashboard accessibility. Do not change the score by rewriting the rubric after results are known.
