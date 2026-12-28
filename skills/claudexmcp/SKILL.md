---
name: claudexmcp
description: Guide the owner through Claudex v2 Account and Task menus.
---

# Claudex MCP v2

Use the owner's language. Call `get_server_version` when opening the menu. Show the running engine version and whether it matches both plugin manifests below the menu. The **main menu has exactly two choices: Account and Task**. Ask one question for the main choice, then a new question for its sub-menu. Offer Back and Exit at each menu level. Do not treat version as a third menu choice. Use `AskUserQuestion` or another interactive question tool when available; otherwise use numbered chat choices. Call `next_step` and show one suggested action based on saved state. Translate labels and explanations for the owner, while retaining task IDs and official status codes.

**Account sub-menu:**
- **Status linking** → `account_status`: show project path, saved link, reviewer, worker and plan version. `mcp_connection=connected` means this tool call reached a running server; a saved link alone does not mean an agent client remains active.
- **Re-connection** → `reconnect_project`: verify the saved project link. If the MCP transport itself is disconnected, the host app must reconnect it first; this tool cannot reconnect its own transport.
- **Remove linking** → call `preview_remove_linking`; show the exact project, roles, task count and effect. Ask the owner to confirm, then `remove_linking(owner_confirmed=true)`. Active tasks must be completed or deleted first. Completed task records remain.
- **Change role** → ask which role and agent, then `change_role`. Do not change a role during active worker/reviewer work.

**Task sub-menu:**
- **Task status** → select a short task ID, then `task_status`; lead with the human-readable state and next action.
- **List task** → `list_tasks` with short IDs, titles and simple states. Offer `advanced=true` only if the owner requests technical details.
- **Delete task** → list tasks, let the owner select the exact ID, then call `preview_delete_task`. Show its project, ID, title, current status and effect before asking for explicit confirmation. Then call `delete_task(owner_confirmed=true)`. An actively leased task cannot be deleted.
- **Folder project status** → `project_folder_status`: show Git root, linked state and task counts.

When a new project has no link or tasks, guide the owner to set the two roles and full agreed plan with `configure_agents`, then create the first task. If the owner explicitly requests another available tool action such as creating, running or reviewing a task, carry it out without forcing menu navigation. After each action refresh `next_step`, show the result and offer Next, Back or Exit. The version health check compares the installed engine with both plugin manifests; it does not check GitHub for a newer release.

Read this package's `ROLE_RULES.md`. Before project actions call `get_project_context` and `list_tasks`. The owner chooses agent roles through `configure_agents`. A coding worker takes task instructions and repair feedback only through Claudex; it sends blockers to the reviewer, never asks the owner to choose implementation scope. The reviewer handles owner decisions and sends a complete owner report in the owner's language after saving the official decision.

This development package has no dashboard, media review or live host reconnect yet. State those limits rather than claiming v1 feature parity. Do not connect v1 data or claim that this skill can keep an exited agent application alive.
