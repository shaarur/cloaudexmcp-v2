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
| Multi-platform CI results | 5 | GitHub Actions run `52257682905` completed successfully |

## Current verified score

**95/100.** The plugin's live credential pairing after installation has not yet been exercised through the installed host, so the plugin gate receives 5/10. The scheduled daemon and watchdog earn 5/5 after a real forced-exit recovery test. CI earns 5/5: Windows/Linux on Python 3.10/3.13 passed in run `52257682905`. This score covers the local core only.

The 22 local tests pass on Python 3.13 on Windows, including a complete stdio MCP handoff, dashboard state transitions, read-only polling for both session checks and snapshots, relink after unlink, distinct reviewer/worker roles, duplicate frozen-criteria rejection, detection of media changed between fetch and PASS, and required video inspection notes. `compileall`, `git diff --check`, dashboard JavaScript syntax, and portable plugin/MCP JSON Schema checks also pass. A Pydantic dependency warning remains. Claude Code, Cursor, Copilot CLI and OpenCode host installations are unverified, and no client adapter automatically resumes an exited AI conversation.

## Release threshold

For a stable release, test the actual installed plugin credential path and the GitHub Actions matrix. Do not change the score by rewriting the rubric after results are known.
