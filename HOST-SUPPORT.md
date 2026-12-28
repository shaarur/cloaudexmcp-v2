# Host support and verification

The [standalone demo](DEMO-ROADMAP.md) exercises all four non-Codex host **role labels** through real MCP SDK client calls. It needs none of those apps and proves the server workflow only; the installed host applications retain the verification status below.

The five names are selectable role bindings. That does not imply Claudex can control or resume every host's chat session. All hosts can use the MCP protocol only where their installed version supports stdio or Streamable HTTP and lets the user supply a per-role credential.

| Host | Claudex package path | Verified here | Session recovery |
| --- | --- | --- | --- |
| Codex | Local Agent Plugin marketplace `.agents/plugins/marketplace.json` | New `codex exec` session called `get_server_version` on dev.15. With separate temporary role keyrings, a reviewer created a task and a Codex worker claimed, committed, and submitted a report. A specific CLI thread ID resumed after process exit; the app-server protocol resume spike also passed | Automatic Claudex session supervisor not implemented; an older open session can still run an older MCP process |
| Claude Code | Claude marketplace `.claude-plugin/marketplace.json` | CLI 2.1.356 and v2 dev.17 plugin installed; `claude auth status` reports `loggedIn: false`, so a role-bound tool call is unavailable | Not implemented |
| Cursor | Configure local MCP server using `launcher.py` or loopback HTTP | Cursor (User) 3.36.16 installed through WinGet; no account or role-bound MCP call tested | Not implemented |
| GitHub Copilot CLI | Configure MCP server where supported by installed version | CLI 1.0.129 installed; isolated `COPILOT_HOME` config lists Claudex v2 as enabled. A real tool-call attempt stopped before execution because Copilot reported no GitHub authentication. No role pairing verified | Not implemented |
| OpenCode | Configure MCP server where supported by installed version | CLI v2.6.7 installed. `debug config` read the isolated project server definition, but `mcp list --standalone` returned `No MCP servers configured`; an attempted `opencode run` stopped at expired ChatGPT sign-in before any tool call. The listing symptom matches [OpenCode's project-config issue](https://github.com/anomalyco/opencode/issues/64941), so listing alone is not a connection proof | Not implemented |

## Pairing rule

Run `get_server_version` to confirm the active installed version and find the plugin's credential file path. The owner sets the project roles and approved plan, issues one token per role, then pairs each token in its own plugin instance with `admin.py pair-client`. A reviewer instance must not hold a worker or owner token. A worker does not get owner/reviewer tool access. Use an isolated `CLAUDEX_V2_DATA` for testing so production owner plans and tasks remain untouched.

## Honest standby contract

The daemon keeps the task queue and dashboard available. The lease expires after 15 minutes without heartbeat and can be reclaimed by the assigned client. The dashboard shows expired work as needing resume. No host adapter currently guarantees that an exited AI conversation restarts. This is the next implementation gate, beginning with a host that exposes a supported session API.
