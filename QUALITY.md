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
| Multi-platform CI results | 5 | GitHub Actions run `52303942783` completed successfully |

## Current verified score

**95/100.** The installed Codex plugin package passed an isolated stdio pairing test for owner, reviewer and worker, including worker access denial and task claim. The Codex host's own live credential injection remains unverified, so the plugin gate remains 5/10. The scheduled daemon and watchdog earn 5/5 after a real forced-exit recovery test. CI earns 5/5: Windows/Linux on Python 3.10/3.13 passed in run `52303942783`. This score covers the local core only.

The 26 local tests pass on Python 3.13 on Windows, including a complete stdio MCP handoff, dashboard state transitions, standby after plan revision/relink, read-only polling for both session checks and snapshots, distinct reviewer/worker roles, duplicate frozen-criteria rejection, detection of media changed between fetch and PASS, required video inspection notes, HTTP Origin rejection, and SQLite backup/restore into a new directory, and rejection of an unrelated SQLite file, and cancellation/deletion cleanup of reviewer image fetches. `compileall`, `git diff --check`, dashboard JavaScript syntax, and portable plugin/MCP JSON Schema checks also pass. An isolated test launched the installed `2.0.0-dev.10` plugin's `launcher.py` with separate role credential files; owner configuration, reviewer task creation, worker claim, and worker deletion denial worked. For dev.11, `--doctor` reported an unprepared runtime, `--prepare` completed in about 40 seconds and a prepared MCP handshake took 1.07 seconds; the installed dev.11 package connected in 1.37 seconds. The Codex plugin package is installed at dev.14 and `launcher.py --doctor` reports ready; the current open MCP session still reports dev.10, so a host reconnect remains necessary. An isolated rollback smoke test restored a dev.15 backup into a new directory and read its task, plan and owner credential with dev.14 engine code. A Pydantic dependency warning remains. Claude Code, Cursor, Copilot CLI and OpenCode host installations are unverified, and no client adapter automatically resumes an exited AI conversation.

## Release threshold

For a stable release, test credential injection from the actual Codex host UI and the other supported hosts. Do not change the score by rewriting the rubric after results are known.
