# Claudex MCP v2

An independent, local MCP engine for coordinating an owner, a planner/reviewer, and a coding worker. This repository contains only the new v2 implementation. It does not import the v1 server or read its task database.

**Status:** `2.0.0-dev.1` development checkpoint. The core task and account flow works, but this is not a replacement for the v1 dashboard yet.

## Current workflow

1. Link a project and assign its planner/reviewer and coding worker.
2. The reviewer records the agreed plan and creates a task with frozen acceptance criteria.
3. The worker claims the task, implements it, and submits a report.
4. The reviewer claims the submitted task, checks evidence, and records PASS, FAIL, or a blocker. The reviewer reports the result to the owner in the owner's language.
5. The owner can inspect the simple Account and Task menus. Technical details are available in Advanced task listing.

The main menu has **Account** and **Task**. The running version appears below the menu. See [ROLE_RULES.md](ROLE_RULES.md) and [the guided menu](skills/claudexmcp/SKILL.md).

## Run locally

Requires Python 3.10 or newer. The launcher creates a separate virtual environment and installs the pinned MCP dependency on first start. Runtime state is stored in `%LOCALAPPDATA%\ClaudexMCP\v2` on Windows (or `~/.local/share/ClaudexMCP/v2` elsewhere). Set `CLAUDEX_V2_DATA` to override it.

```powershell
python launcher.py --doctor
python tests/test_engine.py
python launcher.py
```

The root `plugin.json` and `mcp.json` describe the portable Agent Plugin. `.claude-plugin/plugin.json` and `.mcp.json` describe the Claude plugin layout. Host installation and transport reconnect still depend on the client application.

## Current limits

The v2 engine does not yet include the dashboard, media evidence review, continuous standby, notification delivery, or a verified installation flow for every agent client. Re-connection in the menu checks a saved project link; it cannot revive a disconnected MCP transport. Version health compares local manifests, not GitHub releases. Keep a working v1 connection until the needed v2 features are implemented and verified.
