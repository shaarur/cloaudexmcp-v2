---
name: claudexmcp
description: Guide the owner and bound agents through Claudex v2 Account, Task and review workflows.
---

# Claudex MCP v2

Use the owner's language. Call `get_server_version` when opening the menu. Show the running engine version and whether it matches both plugin manifests below the menu. The **main menu has exactly two choices: Account and Task**. Ask one question for the main choice, then a new question for its sub-menu. Offer Back and Exit at each menu level. Do not treat version as a third menu choice. Use `AskUserQuestion` or another interactive question tool when available; otherwise use numbered chat choices. Call `next_step` and show one suggested action based on saved state. Translate labels and explanations for the owner, while retaining task IDs and official status codes.

**Account sub-menu:**
- **Status linking** → `account_status`: show project path, saved link, reviewer, worker and plan version. `mcp_connection=connected` means this tool call reached a running server; a saved link alone does not mean an agent client remains active. End a successful binding/status message with the returned `powered_by` footer, in the owner's language above it.
- **Re-connection** → `reconnect_project`: verify the saved project link. If the MCP transport itself is disconnected, the host app must reconnect it first; this tool cannot reconnect its own transport.
- **Remove linking** → call `preview_remove_linking`; show the exact project, roles, task count and effect. Ask the owner to confirm, then `remove_linking(owner_confirmed=true)`. Active tasks must be completed or deleted first. Completed task records remain.
- **Change role** → ask which role and agent, then `change_role`. Do not change a role during active worker/reviewer work.

**Task sub-menu:**
- **Task status** → select a short task ID, then `task_status`; lead with the human-readable state and next action.
- **List task** → `list_tasks` with short IDs, titles and simple states. Offer `advanced=true` only if the owner requests technical details.
- **Delete task** → list tasks, let the owner select the exact ID, then call `preview_delete_task`. Show its project, ID, title, current status and effect before asking for explicit confirmation. Then call `delete_task(owner_confirmed=true)`. An actively leased task cannot be deleted.
- **Folder project status** → `project_folder_status`: show Git root, linked state and task counts.

When a new project has no link or tasks, guide the owner to set the two roles and full agreed plan with `configure_agents`, then create the first task. If the owner explicitly requests another available tool action such as creating, running or reviewing a task, carry it out without forcing menu navigation. After each action refresh `next_step`, show the result and offer Next, Back or Exit. The version health check compares the installed engine with both plugin manifests; it does not check GitHub for a newer release.

Read this package's `ROLE_RULES.md`. The owner chooses agent roles through `configure_agents` and supplies separate client credentials with `issue_role_token`. A client name does not grant authorization. The plugin instance's `credential_file` is returned by `get_server_version`; guide the owner to pair it with the local `admin.py pair-client` command. Each plugin instance holds one role across projects. Do not place owner and worker credentials in one instance. Before task work call `get_project_context` and `list_tasks`.
For a new local installation, use `python launcher.py --doctor` to check `ready`. If false, run `python launcher.py --prepare` before connecting the MCP host; private runtime installation can exceed the host's first connection timeout.

**Reviewer:** Preserve the owner's full approved plan and later discussion with `record_plan_note`. `revise_plan` requires owner authorization and resolved active work. Create frozen criteria with `create_task`. Claim submitted work, call `report_preflight`, fetch each required image with `get_report_image`, inspect code and other evidence, then submit PASS or FAIL. Include evidence for every criterion on PASS. Include a scoped `repair_instruction` on FAIL. For a real owner choice, call `request_owner_decision` with options and consequences. The owner answers through `answer_owner_decision`; reclaim the review and assess whether the frozen task can continue. If a new plan supersedes it, ask the owner to close it with `cancel_task`, then revise the plan and create a new phase. Supply all `owner_report` fields (`language`, `summary`, `work_done`, `checks`, `evidence`, `decision_reason`, `next_step`, `owner_action`) in the owner's language. The tool saves the report and adds the version footer. After saving, send the returned `owner_report_text` to the owner. Do not claim an unsaved decision is official.

**Worker:** Accept coding instructions and repairs only from the reviewer through Claudex. Claim the task, keep its 15-minute lease active with `heartbeat_task`, commit the implementation, and submit a report. Put conflicts, missing access, or scope changes in `blocker` for the reviewer. Submit project-relative screenshot or video paths with `media_paths`; files must remain unchanged for review. Do not ask the owner for an implementation decision. After PASS, remain ready for the next task. The server keeps the queue, but cannot keep an exited AI chat running.

The local HTTP dashboard is available at `http://127.0.0.1:8765/` when the daemon is running. It refreshes server state but does not prove an agent process is alive. `reconnect_project` checks the saved link; only the host can reconnect its own MCP transport. Video paths are not fetched through the image tool. Inspect each video externally from its project path, then pass `video_inspection` as `{media_id: concrete inspection note}` to `submit_review`; the server requires a note for each video on PASS and rechecks its hash. Do not claim that the note itself proves viewing. Do not connect v1 data or claim host installation and auto-update are verified.
