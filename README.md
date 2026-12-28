# Claudex MCP v2

Documentation: [English](README.md) · [Bahasa Melayu](README.ms.md) · [Bahasa Indonesia](README.id.md)

Claudex coordinates an owner, a planner/reviewer, and a coding worker through a local MCP queue. This implementation has its own SQLite data directory. It does not import the v1 database or modify the v1 repository.

**Version:** `2.0.0-dev.17` (development). The server exposes `get_server_version`; official owner reports end with `Powered by ClaudexMcp Version 2.0.0-dev.17`.

## Workflow

1. The owner links a Git project, assigns the reviewer and worker, and saves the approved plan. Binding IDs are `codex`, `claude-code`, `copilot-cli`, `cursor`, and `opencode`. Client integration for each host still needs verification.
2. The reviewer preserves discussion and decisions in the plan ledger, archives owner-supplied files up to 16 MiB with `record_plan_attachment`, then creates a short task ID with frozen acceptance criteria.
3. The worker claims the task, renews its 15-minute lease during work, commits code, and submits checks, blockers, and optional image/video paths. Scope questions go to the reviewer through the task report.
4. The reviewer claims the report, fetches required images, checks each criterion, and records PASS or FAIL. FAIL includes a scoped repair instruction returned on the worker's next claim. A full report in the owner's language is saved with the decision; image links and the evidence folder are included when present.
5. The dashboard shows project, coding, review and completed-task status. It refreshes every three seconds, with Simple and Advanced views. An expired lease is shown as needing an agent to resume; the server cannot assert that an AI client's chat process is alive.

The v2 dashboard reads only linked v2 projects. Advanced view shows the database path used by the current server. If the dashboard is empty, confirm the project has been linked in v2 and check the displayed data path; tasks on the old v1 dashboard are not imported automatically. See the [dashboard data audit](AUDIT-DASHBOARD-2026-12-28.md).

The guided menu has **Account** (link status, reconnect check, remove link, change role) and **Task** (status, list, delete, project folder status). Version appears below the menu. See [role rules](ROLE_RULES.md) and the [single plugin skill](skills/claudexmcp/SKILL.md).

## Run

Requires Python 3.10+, Git, and Windows for the optional scheduled task. The launcher makes a private virtual environment from pinned `requirements.txt`. Runtime data defaults to `%LOCALAPPDATA%\ClaudexMCP\v2` on Windows; set `CLAUDEX_V2_DATA` to use another directory. Keep credentials out of Git.

```powershell
python launcher.py --doctor
python admin.py bootstrap-owner
python launcher.py --http
```

The bootstrap command prints a one-time owner credential. Save it securely; `python admin.py rotate-owner` recovers a lost credential and ends old dashboard sessions. Visit `http://127.0.0.1:8765/` and enter it to view the dashboard. `/health` reports the running version. On Windows, `powershell -NoProfile -File scripts/install-daemon.ps1 -Port 8765` installs or updates the sign-in task and one-minute watchdog. Both scheduled actions use `pythonw.exe`, so they do not open terminal windows at sign-in. Run the same command with your existing port to repair an older installation; a different server path or port is rejected. The watchdog restarted the tested server after its process was stopped. It does not restart an exited AI chat session. On a fresh plugin installation, run `python <installed-plugin-path>\launcher.py --prepare` before the first MCP connection; creating the private runtime may exceed a client's connection timeout.

Before a version change, save a consistent SQLite backup with `python admin.py backup C:\path\to\claudex-backup.sqlite3`. It includes owner and role credentials, so store it privately. `python admin.py restore C:\path\to\claudex-backup.sqlite3 C:\path\to\new-empty-data-dir` verifies and restores into a **new** data directory; it refuses to overwrite the active store. Point `CLAUDEX_V2_DATA` at the restored directory only after stopping the server and checking the backup. This operation does not switch a running client automatically.

For a **stdio** plugin host, run `python <installed-plugin-path>\launcher.py --doctor`, then `python <installed-plugin-path>\launcher.py --prepare` if it reports `ready=False`, before the first MCP connection. In an isolated Windows test, preparation took about 40 seconds and a prepared MCP handshake took 1.07 seconds. The bundled MCP config points at a private `credentials.json` under that host's persistent plugin data directory. Call `get_server_version` in a new client session to see its `credential_file` path. The owner calls `configure_agents`, then `issue_role_token` for each role. Pair each credential locally with `python admin.py pair-client <credential-file> <project-path-or-*> <owner|reviewer|worker>`; the CLI prompts for the secret and never puts it in shell history. Use `*` for the owner credential. A plugin instance holds **one role**, across several projects; use separate client instances for owner, reviewer and worker. Restart/reconnect the MCP client after pairing. A standalone stdio launch can instead use a process-scoped `CLAUDEX_V2_TOKEN`. Never put an owner credential in a global environment shared by worker clients. For **HTTP** hosts, connect to `http://127.0.0.1:8765/mcp` with `Authorization: Bearer <role credential>`. These are local connections only.

Root `plugin.json` and `mcp.json` form a portable Agent Plugin. `.claude-plugin/marketplace.json` is the Claude Code marketplace; `.agents/plugins/marketplace.json` is the Codex local marketplace. Installation in those hosts, credential injection, and updates depend on the host. The manifests do not store credentials.

See the [host support matrix](HOST-SUPPORT.md) for what has been verified and what remains host-specific.

The [14-phase roadmap](ROADMAP-V2-14-PHASES.md) records the next implementation gates and the official sources behind the transport and host decisions.

For a complete demo without installing or logging into four AI host apps, run `python scripts/demo-hosts.py`. It creates temporary Git projects and uses MCP SDK clients for the four host role labels. It verifies role denial, reconnect after client exit, worker report, reviewer PASS, owner-language report, and standby. See the [five-phase demo plan](DEMO-ROADMAP.md). This proves the MCP workflow, not the behavior of the host apps themselves.

For an existing local Codex marketplace installation, `codex plugin add claudex-mcp-v2@shaarur-claudex` installs the current package version. Start a new Codex session or reconnect the MCP server afterward; an open session can still show the older plugin process version through `get_server_version`.

For Claude Code, add this checkout with `claude plugin marketplace add C:\dev\cloaudexmcp-v2`, then run `claude plugin install claudex-mcp-v2@shaarur-claudex`. Confirm the installed version and reconnect Claude Code before trusting the running MCP version.

## Verify

```powershell
python tests/test_engine.py
python -m compileall -q engine.py server.py launcher.py admin.py
```

The tests exercise stdio and HTTP MCP calls, role rejection, plan history, lease recovery, dashboard authentication, and image fetch before PASS. See [quality score](QUALITY.md) for scored evidence and remaining gates.

## Current limits

- The HTTP server stays available, but no adapter automatically resumes an exited Codex, Claude Code, Cursor, Copilot CLI, or OpenCode conversation. A client must reconnect and reclaim its task after lease expiry.
- Video files are accepted as evidence paths and hashes; the MCP image fetch tool does not inspect videos. A reviewer must inspect each video separately and submit a concrete `video_inspection` note for its media ID before PASS. The server cannot verify that the video was actually watched.
- The owner report format is structurally required. Automated checks cannot prove the prose is accurate or actually in the owner's language.
- Plugin host installation and automatic updates have not been verified in all five clients. Do not replace a working v1 setup solely on this development build.
