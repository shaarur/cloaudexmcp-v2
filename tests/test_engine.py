import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class EngineTests(unittest.TestCase):
    def test_fresh_server_exposes_version_over_mcp(self):
        async def inspect():
            with tempfile.TemporaryDirectory() as tmp:
                params = StdioServerParameters(command=sys.executable,
                    args=['-X', 'utf8', str(ROOT / 'server.py')],
                    env=dict(os.environ, CLAUDEX_V2_DATA=tmp))
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                        await session.initialize()
                        names = [tool.name for tool in (await session.list_tools()).tools]
                        self.assertIn('get_server_version', names)
                        self.assertIn('submit_review', names)
                        self.assertTrue({'account_status', 'reconnect_project', 'remove_linking',
                                         'change_role', 'task_status', 'delete_task',
                                         'project_folder_status', 'next_step',
                                         'preview_delete_task', 'preview_remove_linking'} <= set(names))
                        result = await session.call_tool('get_server_version', {})
                        self.assertFalse(result.isError)
                        self.assertEqual(json.loads(result.content[0].text)['version'], '2.0.0-dev.1')
        asyncio.run(inspect())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name) / 'Meko'
        self.project.mkdir()
        subprocess.run(['git', '-C', str(self.project), 'init', '-q'], check=True)
        self.data = Path(self.tmp.name) / 'fresh-v2-data'
        self.patch = patch.object(engine, 'DATA', self.data)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_new_project_worker_review_and_owner_report(self):
        binding = engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        self.assertEqual(binding['plan_version'], 1)
        task = engine.create_task(str(self.project), 'Build screen', ['Screen works'], 1)
        with self.assertRaisesRegex(engine.ClaudexError, 'assigned'):
            engine.claim_task(str(self.project), task['task_id'], 'worker', 'codex')
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        with self.assertRaisesRegex(engine.ClaudexError, 'Valid role lease'):
            engine.submit_report(str(self.project), task['task_id'], 'wrong', 'Done', 'Tests passed')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'Done', 'Tests passed')
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        with self.assertRaisesRegex(engine.ClaudexError, 'every frozen criterion'):
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'], 'PASS', {})
        engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                             'PASS', {'Screen works': 'Inspected'})
        report = engine.get_owner_report(str(self.project), task['task_id'])
        self.assertEqual(report['status'], 'PASSED')
        self.assertEqual(report['server_version'], '2.0.0-dev.1')

    def test_worker_blocker_goes_to_reviewer(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Initial plan')
        task = engine.create_task(str(self.project), 'Auth', ['Manual auth'], 1)
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Google OAuth only')
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        self.assertEqual(worker['plan_version'], 1)
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Paused affected work', 'No implementation',
                             'New plan conflicts with frozen Manual auth criterion')
        report = engine.get_owner_report(str(self.project), task['task_id'])
        self.assertEqual(report['status'], 'READY_FOR_REVIEW')
        self.assertIn('conflicts', report['worker_report']['blocker'])
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        with self.assertRaisesRegex(engine.ClaudexError, 'Resolve the worker blocker'):
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Manual auth': 'Inspected'})

    def test_account_and_task_menus_have_real_operations(self):
        self.assertFalse(engine.account_status(str(self.project))['linked'])
        self.assertEqual(engine.next_step(str(self.project))['action'], 'configure_agents')
        self.assertTrue(engine.version_health()['matched'])
        with self.assertRaisesRegex(engine.ClaudexError, 'no saved link'):
            engine.reconnect_project(str(self.project))
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        self.assertEqual(engine.reconnect_project(str(self.project))['connection'], 'ready')
        task = engine.create_task(str(self.project), 'First task', ['Works'], 1)
        self.assertEqual(engine.next_step(str(self.project))['task_id'], task['task_id'])
        self.assertEqual(engine.list_tasks(str(self.project))[0]['status_label'], 'Ready for coding')
        self.assertIn('updated_at', engine.list_tasks(str(self.project), advanced=True)[0])
        self.assertEqual(engine.task_status(str(self.project), task['task_id'])['status'], 'READY')
        self.assertEqual(engine.project_folder_status(str(self.project))['task_counts']['READY'], 1)
        self.assertEqual(engine.preview_delete_task(str(self.project), task['task_id'])['title'], 'First task')
        self.assertEqual(engine.preview_remove_linking(str(self.project))['task_count'], 1)
        with self.assertRaisesRegex(engine.ClaudexError, 'confirmation'):
            engine.delete_task(str(self.project), task['task_id'])
        with self.assertRaisesRegex(engine.ClaudexError, 'active tasks'):
            engine.remove_linking(str(self.project), owner_confirmed=True)
        engine.change_role(str(self.project), 'worker', 'opencode')
        self.assertEqual(engine.account_status(str(self.project))['worker'], 'opencode')
        self.assertTrue(engine.delete_task(str(self.project), task['task_id'], True)['deleted'])
        self.assertEqual(engine.list_tasks(str(self.project)), [])
        self.assertTrue(engine.remove_linking(str(self.project), True)['removed'])
        self.assertFalse(engine.account_status(str(self.project))['linked'])
        self.assertEqual(engine.account_status(str(self.project))['mcp_connection'], 'connected')


if __name__ == '__main__':
    unittest.main()
