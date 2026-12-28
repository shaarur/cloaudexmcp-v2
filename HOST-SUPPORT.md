# Host support and verification

The five names are selectable role bindings. That does not imply Claudex can control or resume every host's chat session. All hosts can use the MCP protocol only where their installed version supports stdio or Streamable HTTP and lets the user supply a per-role credential.

| Host | Claudex package path | Verified here | Session recovery |
| --- | --- | --- | --- |
| Codex | Local Agent Plugin marketplace `.agents/plugins/marketplace.json` | Plugin installed and version tool connected; installed package exercised with isolated role credentials. Isolated `codex app-server` thread with one completed turn resumed after server restart | Claudex adapter not implemented; app-server protocol spike only |
| Claude Code | Claude marketplace `.claude-plugin/marketplace.json` | CLI 2.1.356 installed; local marketplace and v2 dev.15 plugin installed and enabled; `claude plugin validate` passed with directory warnings. MCP health in an untrusted checkout is `Not checked` | Not implemented |
| Cursor | Configure local MCP server using `launcher.py` or loopback HTTP | Not tested in host | Not implemented |
| GitHub Copilot CLI | Configure MCP server where supported by installed version | CLI 1.0.129 installed; isolated `COPILOT_HOME` config lists Claudex v2 as enabled. No model-driven tool call or role pairing verified | Not implemented |
| OpenCode | Configure MCP server where supported by installed version | CLI v2.6.7 installed. `debug config` read the isolated project server definition, but `mcp list --standalone` returned `No MCP servers configured`; no tool call verified | Not implemented |

## Pairing rule

Run `get_server_version` to confirm the active installed version and find the plugin's credential file path. The owner sets the project roles and approved plan, issues one token per role, then pairs each token in its own plugin instance with `admin.py pair-client`. A reviewer instance must not hold a worker or owner token. A worker does not get owner/reviewer tool access. Use an isolated `CLAUDEX_V2_DATA` for testing so production owner plans and tasks remain untouched.

## Honest standby contract

The daemon keeps the task queue and dashboard available. The lease expires after 15 minutes without heartbeat and can be reclaimed by the assigned client. The dashboard shows expired work as needing resume. No host adapter currently guarantees that an exited AI conversation restarts. This is the next implementation gate, beginning with a host that exposes a supported session API.
