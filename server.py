"""Claudex v2 local MCP entry point."""

from mcp.server.fastmcp import FastMCP

import engine


mcp = FastMCP('Claudex MCP v2', log_level='ERROR', instructions=(
    'Check get_server_version and project context first. The owner selects a planner/reviewer '
    'and coding worker. Workers report blockers to the reviewer; only the reviewer decides '
    'whether the owner must answer a scope question.'))


@mcp.tool()
def get_server_version() -> dict:
    """Return the version of this independent local MCP engine."""
    return {'version': engine.VERSION, 'data_root': str(engine.DATA),
            'health': engine.version_health()}


@mcp.tool()
def configure_agents(project_path: str, reviewer: str, worker: str, agreed_plan: str) -> dict:
    """Save the owner's selected roles and complete agreed plan for a Git project."""
    return engine.configure_agents(project_path, reviewer, worker, agreed_plan)


@mcp.tool()
def get_project_context(project_path: str) -> dict:
    """Read the selected roles and agreed plan."""
    return engine.get_project_context(project_path)


@mcp.tool()
def account_status(project_path: str) -> dict:
    """Check whether this Git project is linked and which agents have each role."""
    return engine.account_status(project_path)


@mcp.tool()
def reconnect_project(project_path: str) -> dict:
    """Recheck the saved project link; reconnect the MCP transport in the host app separately."""
    return engine.reconnect_project(project_path)


@mcp.tool()
def remove_linking(project_path: str, owner_confirmed: bool = False) -> dict:
    """Remove a project link after explicit owner confirmation, preserving completed task records."""
    return engine.remove_linking(project_path, owner_confirmed)


@mcp.tool()
def preview_remove_linking(project_path: str) -> dict:
    """Show the current project link and exact effect before asking the owner to remove it."""
    return engine.preview_remove_linking(project_path)


@mcp.tool()
def change_role(project_path: str, role: str, agent: str) -> dict:
    """Change one assigned agent only when no worker or review stage is active."""
    return engine.change_role(project_path, role, agent)


@mcp.tool()
def list_tasks(project_path: str, advanced: bool = False) -> list[dict]:
    """List tasks in owner-friendly form, or include timestamps and plan version in Advanced view."""
    return engine.list_tasks(project_path, advanced)


@mcp.tool()
def task_status(project_path: str, task_id: str) -> dict:
    """Show one task's current state, report and official review."""
    return engine.task_status(project_path, task_id)


@mcp.tool()
def delete_task(project_path: str, task_id: str, owner_confirmed: bool = False) -> dict:
    """Delete a selected task after owner confirmation; keep project files untouched."""
    return engine.delete_task(project_path, task_id, owner_confirmed)


@mcp.tool()
def preview_delete_task(project_path: str, task_id: str) -> dict:
    """Show the exact selected task and deletion effect before owner confirmation."""
    return engine.preview_delete_task(project_path, task_id)


@mcp.tool()
def next_step(project_path: str) -> dict:
    """Suggest the next action from the saved project and task state."""
    return engine.next_step(project_path)


@mcp.tool()
def project_folder_status(project_path: str) -> dict:
    """Check the project Git folder, link and task counts."""
    return engine.project_folder_status(project_path)


@mcp.tool()
def create_task(project_path: str, title: str, criteria: list[str], phase: int,
                project_code: str = '') -> dict:
    """Create one task with frozen acceptance criteria after roles and plan are saved."""
    return engine.create_task(project_path, title, criteria, phase, project_code)


@mcp.tool()
def claim_task(project_path: str, task_id: str, role: str, agent: str) -> dict:
    """Claim a ready worker or reviewer stage for the configured agent."""
    return engine.claim_task(project_path, task_id, role, agent)


@mcp.tool()
def submit_report(project_path: str, task_id: str, lease_token: str, summary: str,
                  checks: str, blocker: str = '') -> dict:
    """Worker report; place scope conflicts in blocker for the reviewer."""
    return engine.submit_report(project_path, task_id, lease_token, summary, checks, blocker)


@mcp.tool()
def submit_review(project_path: str, task_id: str, lease_token: str, verdict: str,
                  evidence: dict[str, str], repair_instruction: str = '') -> dict:
    """Reviewer decision. PASS needs evidence for each frozen criterion."""
    return engine.submit_review(project_path, task_id, lease_token, verdict, evidence, repair_instruction)


@mcp.tool()
def get_owner_report(project_path: str, task_id: str) -> dict:
    """Read official task, worker and review state for an owner-language report."""
    return engine.get_owner_report(project_path, task_id)


if __name__ == '__main__':
    mcp.run(transport='stdio')
