"""Exercise four host role labels with MCP SDK clients; no host apps or owner data."""

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine


@asynccontextmanager
async def client(data, token):
    params = StdioServerParameters(
        command=sys.executable, args=['-X', 'utf8', str(ROOT / 'server.py')],
        env=dict(os.environ, CLAUDEX_V2_DATA=str(data), CLAUDEX_V2_TOKEN=token))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
            await session.initialize()
            yield session


async def call(session, name, **arguments):
    result = await session.call_tool(name, arguments)
    if result.isError:
        raise RuntimeError(f'{name}: {result.content[0].text}')
    return json.loads(result.content[0].text)


async def main():
    results = []
    with tempfile.TemporaryDirectory(prefix='claudex-demo-') as temp:
        data = Path(temp) / 'data'
        engine.DATA = data
        owner = engine.bootstrap_owner()
        for agent in ('claude-code', 'cursor', 'copilot-cli', 'opencode'):
            project = Path(temp) / agent
            project.mkdir()
            subprocess.run(['git', '-C', str(project), 'init', '-q'], check=True)
            path = str(project)
            async with client(data, owner) as admin:
                await call(admin, 'configure_agents', project_path=path,
                           reviewer='codex', worker=agent, agreed_plan='Demo only: verify MCP handoff')
                reviewer_token = (await call(admin, 'issue_role_token', project_path=path,
                                             role='reviewer'))['client_token']
                worker_token = (await call(admin, 'issue_role_token', project_path=path,
                                           role='worker'))['client_token']
            async with client(data, reviewer_token) as reviewer:
                task = await call(reviewer, 'create_task', project_path=path,
                                  title='Demo handoff', criteria=['MCP report received'], phase=1)
                task_id = task['task_id']
                async with client(data, worker_token) as worker:
                    denied = await worker.call_tool('create_task', {
                        'project_path': path, 'title': 'Unauthorized',
                        'criteria': ['Must fail'], 'phase': 2})
                    assert denied.isError, f'{agent}: worker created a task'
                    claim = await call(worker, 'claim_task', project_path=path, task_id=task_id)
                async with client(data, worker_token) as worker:
                    resumed = await call(worker, 'claim_task', project_path=path, task_id=task_id)
                    assert resumed['lease_token'] == claim['lease_token'], f'{agent}: lease changed after reconnect'
                    await call(worker, 'submit_report', project_path=path, task_id=task_id,
                               lease_token=resumed['lease_token'], summary='MCP demo complete',
                               checks='Role and queue calls succeeded')
                claim = await call(reviewer, 'claim_task', project_path=path, task_id=task_id)
                review = await call(reviewer, 'submit_review', project_path=path,
                                    task_id=task_id, lease_token=claim['lease_token'],
                                    verdict='PASS', evidence={'MCP report received': 'Inspected saved report'},
                                    owner_report={'language': 'ms', 'summary': 'Demo selesai',
                                                  'work_done': 'Aliran MCP diuji', 'checks': 'Ujian lulus',
                                                  'evidence': 'Report tersimpan', 'decision_reason': 'Kriteria dipenuhi',
                                                  'next_step': 'Standby', 'owner_action': 'Tiada'})
                assert review['status'] == 'PASSED'
            async with client(data, owner) as admin:
                saved = await call(admin, 'get_owner_report', project_path=path, task_id=task_id)
                assert saved['status'] == 'PASSED'
                assert saved['review']['owner_report_text'].endswith(
                    f'Powered by ClaudexMcp Version {engine.VERSION}')
                next_step = await call(admin, 'next_step', project_path=path)
                assert next_step['action'] == 'create_task'
            results.append({'worker_label': agent, 'transport': 'stdio',
                            'role_denial': 'PASS', 'reconnect': 'PASS',
                            'handoff': 'PASS', 'standby': 'PASS'})
    print(json.dumps({'version': engine.VERSION, 'mode': 'MCP SDK simulation, not host-app verification',
                      'results': results}, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
