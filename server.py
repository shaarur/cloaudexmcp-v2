"""Claudex v2 local MCP entry point."""

import os
import sys

if len(sys.argv) == 4 and sys.argv[1:3] == ['--http', '--port']:
    os.environ['CLAUDEX_V2_PORT'] = str(int(sys.argv[3]))

from mcp.server.fastmcp import FastMCP, Image

import engine


mcp = FastMCP('Claudex MCP v2', host='127.0.0.1',
              port=int(os.environ.get('CLAUDEX_V2_PORT', '8765')),
              stateless_http=True, json_response=True, log_level='ERROR', instructions=(
    'Check get_server_version and project context first. The owner selects a planner/reviewer '
    'and coding worker. Workers report blockers to the reviewer; only the reviewer decides '
    'whether the owner must answer a scope question.'))


def _identity(project_path, roles):
    if '--http' in sys.argv[1:]:
        context = mcp.get_context().request_context
        request = context.request if context else None
        if request is None:
            raise engine.ClaudexError('HTTP request context required')
        value = request.headers.get('authorization', '')
        token = value[7:] if value.startswith('Bearer ') else ''
    else:
        token = os.environ.get('CLAUDEX_V2_TOKEN', '')
        if not token:
            project = engine.git_root(project_path)
            keyring = os.environ.get('CLAUDEX_V2_KEYRING', '')
            for candidate in engine.keyring_tokens(keyring, project, roles):
                try:
                    return engine.authenticate(project, candidate, roles)
                except engine.ClaudexError:
                    continue
    return engine.authenticate(project_path, token, roles)


@mcp.tool()
def get_server_version() -> dict:
    """Return the version of this independent local MCP engine."""
    return {'version': engine.VERSION, 'health': engine.version_health(),
            'credential_file': os.environ.get('CLAUDEX_V2_KEYRING') if '--http' not in sys.argv[1:] else None}


@mcp.tool()
def configure_agents(project_path: str, reviewer: str, worker: str, agreed_plan: str) -> dict:
    """Save the owner's selected roles and complete agreed plan for a Git project."""
    _identity(project_path, ('owner',))
    return engine.configure_agents(project_path, reviewer, worker, agreed_plan)


@mcp.tool()
def issue_role_token(project_path: str, role: str) -> dict:
    """Owner-only pairing credential for the selected reviewer or worker."""
    _identity(project_path, ('owner',))
    return engine.issue_role_token(project_path, role)


@mcp.tool()
def record_plan_note(project_path: str, note: str, source: str) -> dict:
    """Preserve an owner decision or discussion source without changing active task criteria."""
    _identity(project_path, ('owner', 'reviewer'))
    return engine.record_plan_note(project_path, note, source)


@mcp.tool()
def record_plan_attachment(project_path: str, file_path: str, source: str) -> dict:
    """Owner/reviewer-only: archive a source file up to 16 MiB with the plan ledger."""
    _identity(project_path, ('owner', 'reviewer'))
    return engine.record_plan_attachment(project_path, file_path, source)


@mcp.tool()
def list_plan_attachments(project_path: str) -> list[dict]:
    """Owner/reviewer-only: list archived plan source metadata."""
    _identity(project_path, ('owner', 'reviewer'))
    return engine.list_plan_attachments(project_path)


@mcp.tool()
def export_plan_attachment(project_path: str, attachment_id: str, destination: str) -> dict:
    """Owner/reviewer-only: recover a plan source into a new project file."""
    _identity(project_path, ('owner', 'reviewer'))
    return engine.export_plan_attachment(project_path, attachment_id, destination)


@mcp.tool()
def revise_plan(project_path: str, agreed_plan: str, source: str) -> dict:
    """Owner-only approved plan revision, available after active work is resolved."""
    _identity(project_path, ('owner',))
    return engine.revise_plan(project_path, agreed_plan, source)


@mcp.tool()
def get_project_context(project_path: str) -> dict:
    """Read the selected roles and agreed plan."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.get_project_context(project_path)


@mcp.tool()
def account_status(project_path: str) -> dict:
    """Check whether this Git project is linked and which agents have each role."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.account_status(project_path)


@mcp.tool()
def reconnect_project(project_path: str) -> dict:
    """Recheck the saved project link; reconnect the MCP transport in the host app separately."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.reconnect_project(project_path)


@mcp.tool()
def remove_linking(project_path: str, owner_confirmed: bool = False) -> dict:
    """Remove a project link after explicit owner confirmation, preserving completed task records."""
    _identity(project_path, ('owner',))
    return engine.remove_linking(project_path, owner_confirmed)


@mcp.tool()
def preview_remove_linking(project_path: str) -> dict:
    """Show the current project link and exact effect before asking the owner to remove it."""
    _identity(project_path, ('owner',))
    return engine.preview_remove_linking(project_path)


@mcp.tool()
def change_role(project_path: str, role: str, agent: str) -> dict:
    """Change one assigned agent only when no worker or review stage is active."""
    _identity(project_path, ('owner',))
    return engine.change_role(project_path, role, agent)


@mcp.tool()
def list_tasks(project_path: str, advanced: bool = False) -> list[dict]:
    """List tasks in owner-friendly form, or include timestamps and plan version in Advanced view."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.list_tasks(project_path, advanced)


@mcp.tool()
def task_status(project_path: str, task_id: str) -> dict:
    """Show one task's current state, report and official review."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.task_status(project_path, task_id)


@mcp.tool()
def delete_task(project_path: str, task_id: str, owner_confirmed: bool = False) -> dict:
    """Delete a selected task after owner confirmation; keep project files untouched."""
    _identity(project_path, ('owner',))
    return engine.delete_task(project_path, task_id, owner_confirmed)


@mcp.tool()
def cancel_task(project_path: str, task_id: str, reason: str, owner_confirmed: bool = False) -> dict:
    """Owner-approved closure for a frozen task superseded by a plan change; preserve history."""
    _identity(project_path, ('owner',))
    return engine.cancel_task(project_path, task_id, reason, owner_confirmed)


@mcp.tool()
def preview_delete_task(project_path: str, task_id: str) -> dict:
    """Show the exact selected task and deletion effect before owner confirmation."""
    _identity(project_path, ('owner',))
    return engine.preview_delete_task(project_path, task_id)


@mcp.tool()
def next_step(project_path: str) -> dict:
    """Suggest the next action from the saved project and task state."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.next_step(project_path)


@mcp.tool()
def project_folder_status(project_path: str) -> dict:
    """Check the project Git folder, link and task counts."""
    _identity(project_path, ('owner', 'reviewer', 'worker'))
    return engine.project_folder_status(project_path)


@mcp.tool()
def create_task(project_path: str, title: str, criteria: list[str], phase: int,
                project_code: str = '') -> dict:
    """Create one task with frozen acceptance criteria after roles and plan are saved."""
    _identity(project_path, ('reviewer',))
    return engine.create_task(project_path, title, criteria, phase, project_code)


@mcp.tool()
def claim_task(project_path: str, task_id: str) -> dict:
    """Claim a ready worker or reviewer stage for the configured agent."""
    state = engine.task_status(project_path, task_id)['status']
    if state not in ('READY', 'IN_PROGRESS', 'READY_FOR_REVIEW', 'IN_REVIEW'):
        raise engine.ClaudexError(f'Task is {state}; no claimable stage')
    role = 'worker' if state in ('READY', 'IN_PROGRESS') else 'reviewer'
    actor = _identity(project_path, (role,))
    return engine.claim_task(project_path, task_id, actor['role'], actor['agent'], actor['client_id'])


@mcp.tool()
def heartbeat_task(project_path: str, task_id: str, lease_token: str) -> dict:
    """Renew a worker or reviewer lease during long work."""
    actor = _identity(project_path, ('reviewer', 'worker'))
    return engine.heartbeat_task(project_path, task_id, actor['role'], lease_token)


@mcp.tool()
def submit_report(project_path: str, task_id: str, lease_token: str, summary: str,
                  checks: str, blocker: str = '', media_paths: list[str] | None = None) -> dict:
    """Worker report; place scope conflicts in blocker for the reviewer."""
    _identity(project_path, ('worker',))
    return engine.submit_report(project_path, task_id, lease_token, summary, checks, blocker, media_paths)


@mcp.tool()
def report_preflight(project_path: str, task_id: str, lease_token: str) -> dict:
    """Reviewer-only readiness and fetched-image state for this review lease."""
    _identity(project_path, ('reviewer',))
    return engine.report_preflight(project_path, task_id, lease_token)


@mcp.tool()
def get_report_image(project_path: str, task_id: str, lease_token: str, media_id: str) -> Image:
    """Fetch a submitted image and record it against this reviewer lease."""
    _identity(project_path, ('reviewer',))
    data, mime = engine.get_report_image(project_path, task_id, lease_token, media_id)
    return Image(data=data, format=mime.split('/')[1])


@mcp.tool()
def submit_review(project_path: str, task_id: str, lease_token: str, verdict: str,
                  evidence: dict[str, str], owner_report: dict, repair_instruction: str = '',
                  video_inspection: dict[str, str] | None = None) -> dict:
    """Reviewer decision. PASS needs evidence for each frozen criterion."""
    _identity(project_path, ('reviewer',))
    return engine.submit_review(project_path, task_id, lease_token, verdict, evidence,
                                repair_instruction, owner_report, video_inspection)


@mcp.tool()
def request_owner_decision(project_path: str, task_id: str, lease_token: str,
                           question: str, options: list[str], consequences: str) -> dict:
    """Reviewer escalates a genuine owner decision with options and consequences."""
    _identity(project_path, ('reviewer',))
    return engine.request_owner_decision(project_path, task_id, lease_token, question, options, consequences)


@mcp.tool()
def answer_owner_decision(project_path: str, task_id: str, answer: str) -> dict:
    """Record the owner's answer and return the task to its reviewer."""
    _identity(project_path, ('owner',))
    return engine.answer_owner_decision(project_path, task_id, answer)


@mcp.tool()
def get_owner_report(project_path: str, task_id: str) -> dict:
    """Read official task, worker and review state for an owner-language report."""
    _identity(project_path, ('owner', 'reviewer'))
    return engine.get_owner_report(project_path, task_id)


if __name__ == '__main__':
    if '--http' in sys.argv[1:]:
        import uvicorn
        from pathlib import Path
        from starlette.responses import JSONResponse, FileResponse

        app = mcp.streamable_http_app()
        app.add_route('/health', lambda request: JSONResponse({'status': 'ready', 'version': engine.VERSION}))
        async def dashboard(request):
            return FileResponse(Path(__file__).with_name('dashboard.html'))

        def allowed_origin(request):
            origin = request.headers.get('origin')
            port = os.environ.get('CLAUDEX_V2_PORT', '8765')
            return not origin or origin in (f'http://127.0.0.1:{port}', f'http://localhost:{port}')

        async def login(request):
            if not allowed_origin(request):
                return JSONResponse({'error': 'origin denied'}, status_code=403)
            try:
                body = await request.json()
                token = engine.create_dashboard_session(body.get('token', ''))
            except (engine.ClaudexError, ValueError, AttributeError):
                return JSONResponse({'error': 'invalid credential'}, status_code=401)
            response = JSONResponse({'ok': True})
            response.set_cookie('claudex_session', token, httponly=True, samesite='strict',
                                max_age=30 * 86400, path='/')
            return response

        async def dashboard_data(request):
            try:
                engine.authenticate_dashboard_session(request.cookies.get('claudex_session', ''))
            except engine.ClaudexError:
                return JSONResponse({'error': 'unauthorized'}, status_code=401)
            return JSONResponse(engine.dashboard_snapshot(), headers={'Cache-Control': 'no-store'})

        async def logout(request):
            if not allowed_origin(request):
                return JSONResponse({'error': 'origin denied'}, status_code=403)
            engine.revoke_dashboard_session(request.cookies.get('claudex_session', ''))
            response = JSONResponse({'ok': True})
            response.delete_cookie('claudex_session', path='/')
            return response

        app.add_route('/', dashboard)
        app.add_route('/login', login, methods=['POST'])
        app.add_route('/api/dashboard', dashboard_data)
        app.add_route('/logout', logout, methods=['POST'])
        uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('CLAUDEX_V2_PORT', '8765')),
                    log_level='warning')
    elif not sys.argv[1:]:
        mcp.run(transport='stdio')
    else:
        raise SystemExit('Usage: server.py [--http]')
