import asyncio
import base64
import json
import os
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
import httpx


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
                        self.assertEqual(json.loads(result.content[0].text)['version'], engine.VERSION)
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

    def owner_report(self, language='ms'):
        return {'language': language, 'summary': 'Kerja selesai', 'work_done': 'Skop dilaksanakan',
                'checks': 'Ujian lulus', 'evidence': 'Bukti disemak',
                'decision_reason': 'Memenuhi kriteria', 'next_step': 'Teruskan fasa berikut',
                'owner_action': 'Tiada'}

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
                             'PASS', {'Screen works': 'Inspected'}, owner_report=self.owner_report())
        report = engine.get_owner_report(str(self.project), task['task_id'])
        self.assertEqual(report['status'], 'PASSED')
        self.assertEqual(report['server_version'], engine.VERSION)

    def test_duplicate_frozen_criteria_are_rejected(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        with self.assertRaisesRegex(engine.ClaudexError, 'unique'):
            engine.create_task(str(self.project), 'Ambiguous', ['Same check', ' Same check '], 1)

    def test_plan_attachment_survives_source_removal_and_database_restore(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        source = Path(self.tmp.name) / 'owner-brief.txt'
        source.write_bytes(b'Approved owner brief\n')
        saved = engine.record_plan_attachment(str(self.project), str(source), 'owner discussion')
        source.unlink()
        listed = engine.list_plan_attachments(str(self.project))
        self.assertEqual(listed[0]['attachment_id'], saved['attachment_id'])
        self.assertNotIn('content', listed[0])
        backup = Path(self.tmp.name) / 'attachment-backup.sqlite3'
        engine.backup_database(str(backup))
        restored = Path(self.tmp.name) / 'attachment-restored'
        engine.restore_database(str(backup), str(restored))
        with patch.object(engine, 'DATA', restored):
            export = self.project / 'exported-brief.txt'
            with self.assertRaisesRegex(engine.ClaudexError, 'within this Git project'):
                engine.export_plan_attachment(str(self.project), saved['attachment_id'],
                                              str(Path(self.tmp.name) / 'outside.txt'))
            engine.export_plan_attachment(str(self.project), saved['attachment_id'], str(export))
            self.assertEqual(export.read_bytes(), b'Approved owner brief\n')
            with self.assertRaisesRegex(engine.ClaudexError, 'new destination'):
                engine.export_plan_attachment(str(self.project), saved['attachment_id'], str(export))

    def test_reviewer_and_worker_must_be_distinct(self):
        with self.assertRaisesRegex(engine.ClaudexError, 'different agents'):
            engine.configure_agents(str(self.project), 'codex', 'codex', 'Owner plan')
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        with self.assertRaisesRegex(engine.ClaudexError, 'different agents'):
            engine.change_role(str(self.project), 'worker', 'codex')

    def test_worker_blocker_goes_to_reviewer(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Initial plan')
        task = engine.create_task(str(self.project), 'Auth', ['Manual auth'], 1)
        with self.assertRaisesRegex(engine.ClaudexError, 'Project is linked'):
            engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Google OAuth only')
        engine.record_plan_note(str(self.project), 'Owner proposed Google OAuth only', 'owner discussion')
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

    def test_role_credentials_and_recovered_lease(self):
        owner = engine.bootstrap_owner()
        self.assertEqual(engine.authenticate(str(self.project), owner, ('owner',))['role'], 'owner')
        with self.assertRaisesRegex(engine.ClaudexError, 'already exists'):
            engine.bootstrap_owner()
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        reviewer_key = engine.issue_role_token(str(self.project), 'reviewer')['client_token']
        worker_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        with self.assertRaisesRegex(engine.ClaudexError, 'not authorized'):
            engine.authenticate(str(self.project), worker_key, ('reviewer',))
        worker = engine.authenticate(str(self.project), worker_key, ('worker',))
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        first = engine.claim_task(str(self.project), task['task_id'], 'worker', worker['agent'], worker['client_id'])
        resumed = engine.claim_task(str(self.project), task['task_id'], 'worker', worker['agent'], worker['client_id'])
        self.assertEqual(first['lease_token'], resumed['lease_token'])
        with engine.database() as db:
            db.execute('UPDATE leases SET expires_at=0 WHERE task_id=?', (task['task_id'],))
        second = engine.claim_task(str(self.project), task['task_id'], 'worker', worker['agent'], worker['client_id'])
        self.assertNotEqual(first['lease_token'], second['lease_token'])
        with self.assertRaisesRegex(engine.ClaudexError, 'Valid role lease'):
            engine.submit_report(str(self.project), task['task_id'], first['lease_token'], 'stale', 'none')
        self.assertGreater(engine.heartbeat_task(str(self.project), task['task_id'], 'worker', second['lease_token'])['lease_expires_at'], 0)
        engine.submit_report(str(self.project), task['task_id'], second['lease_token'], 'done', 'pass')
        reviewer = engine.authenticate(str(self.project), reviewer_key, ('reviewer',))
        claim = engine.claim_task(str(self.project), task['task_id'], 'reviewer', reviewer['agent'], reviewer['client_id'])
        engine.submit_review(str(self.project), task['task_id'], claim['lease_token'], 'PASS',
                             {'Works': 'checked'}, owner_report=self.owner_report())

    def test_credential_rotation_releases_old_lease(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        old_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        old_actor = engine.authenticate(str(self.project), old_key, ('worker',))
        first = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code', old_actor['client_id'])
        new_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        with self.assertRaisesRegex(engine.ClaudexError, 'not authorized'):
            engine.authenticate(str(self.project), old_key, ('worker',))
        new_actor = engine.authenticate(str(self.project), new_key, ('worker',))
        second = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code', new_actor['client_id'])
        self.assertNotEqual(first['lease_token'], second['lease_token'])
        with self.assertRaisesRegex(engine.ClaudexError, 'Valid role lease'):
            engine.heartbeat_task(str(self.project), task['task_id'], 'worker', first['lease_token'])

    def test_owner_recovery_revokes_dashboard_sessions(self):
        first = engine.bootstrap_owner()
        session = engine.create_dashboard_session(first)
        engine.authenticate_dashboard_session(session)
        second = engine.rotate_owner()
        with self.assertRaisesRegex(engine.ClaudexError, 'invalid'):
            engine.authenticate_owner_token(first)
        with self.assertRaisesRegex(engine.ClaudexError, 'expired'):
            engine.authenticate_dashboard_session(session)
        engine.authenticate_owner_token(second)

    def test_audit_events_omit_raw_credentials(self):
        owner = engine.bootstrap_owner()
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        worker_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        task = engine.create_task(str(self.project), 'Audit', ['Works'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'Done', 'Checked')
        with engine.database() as db:
            events = [row['payload'] for row in db.execute(
                'SELECT payload FROM task_events WHERE task_id=? ORDER BY id', (task['task_id'],))]
        self.assertTrue(events)
        for secret in (owner, worker_key, worker['lease_token']):
            self.assertNotIn(secret, ''.join(events))

    def test_backup_restores_committed_queue_without_overwriting_live_data(self):
        owner = engine.bootstrap_owner()
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        backup = Path(self.tmp.name) / 'private-backup.sqlite3'
        result = engine.backup_database(str(backup))
        self.assertTrue(result['contains_credentials'])
        self.assertTrue(backup.is_file())
        with self.assertRaisesRegex(engine.ClaudexError, 'new absolute backup'):
            engine.backup_database(str(backup))
        restored_data = Path(self.tmp.name) / 'restored-v2-data'
        self.assertTrue(engine.restore_database(str(backup), str(restored_data))['restored'])
        with patch.object(engine, 'DATA', restored_data):
            engine.authenticate_owner_token(owner)
            self.assertEqual(engine.list_tasks(str(self.project))[0]['task_id'], task['task_id'])
            self.assertEqual(engine.get_project_context(str(self.project))['plan'], 'Owner plan')
        with self.assertRaisesRegex(engine.ClaudexError, 'new absolute data directory'):
            engine.restore_database(str(backup), str(restored_data))

    def test_restore_rejects_unrelated_sqlite_database(self):
        unrelated = Path(self.tmp.name) / 'unrelated.sqlite3'
        db = sqlite3.connect(unrelated)
        try:
            db.execute('CREATE TABLE unrelated (id INTEGER)')
            db.commit()
        finally:
            db.close()
        destination = Path(self.tmp.name) / 'invalid-restore'
        with self.assertRaisesRegex(engine.ClaudexError, 'Claudex backup'):
            engine.restore_database(str(unrelated), str(destination))
        self.assertFalse(destination.exists())

    def test_cancelled_review_deletion_removes_fetch_records(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        image = self.project / 'proof.png'
        image.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jS5sAAAAASUVORK5CYII='))
        task = engine.create_task(str(self.project), 'Proof', ['Image inspected'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'Done', 'Checked',
                             media_paths=['proof.png'])
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        media_id = engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])['media'][0]['media_id']
        engine.get_report_image(str(self.project), task['task_id'], reviewer['lease_token'], media_id)
        engine.cancel_task(str(self.project), task['task_id'], 'Owner changed plan', True)
        engine.delete_task(str(self.project), task['task_id'], True)
        with engine.database() as db:
            count = db.execute('SELECT COUNT(*) FROM review_fetches WHERE task_id=?', (task['task_id'],)).fetchone()[0]
        self.assertEqual(count, 0)

    def test_plugin_keyring_is_bound_to_one_role(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        reviewer_key = engine.issue_role_token(str(self.project), 'reviewer')['client_token']
        worker_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        reviewer_keyring = self.data / 'reviewer-plugin' / 'credentials.json'
        worker_keyring = self.data / 'worker-plugin' / 'credentials.json'
        engine.save_client_token(str(reviewer_keyring), str(self.project), 'reviewer', reviewer_key)
        with self.assertRaisesRegex(engine.ClaudexError, 'only one agent role'):
            engine.save_client_token(str(reviewer_keyring), str(self.project), 'worker', worker_key)
        engine.save_client_token(str(worker_keyring), str(self.project), 'worker', worker_key)

        async def inspect():
            env = dict(os.environ, CLAUDEX_V2_DATA=str(self.data), CLAUDEX_V2_KEYRING=str(reviewer_keyring))
            env.pop('CLAUDEX_V2_TOKEN', None)
            params = StdioServerParameters(command=sys.executable,
                args=['-X', 'utf8', str(ROOT / 'server.py')], env=env)
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                    await session.initialize()
                    version = await session.call_tool('get_server_version', {})
                    self.assertEqual(json.loads(version.content[0].text)['credential_file'], str(reviewer_keyring))
                    task = await session.call_tool('create_task',
                        {'project_path': str(self.project), 'title': 'Role test',
                         'criteria': ['Works'], 'phase': 1})
                    self.assertFalse(task.isError)
                    task_id = json.loads(task.content[0].text)['task_id']
                    denied = await session.call_tool('claim_task',
                        {'project_path': str(self.project), 'task_id': task_id})
                    self.assertTrue(denied.isError)
            params.env['CLAUDEX_V2_KEYRING'] = str(worker_keyring)
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                    await session.initialize()
                    claim = await session.call_tool('claim_task',
                        {'project_path': str(self.project), 'task_id': task_id})
                    self.assertFalse(claim.isError)
                    self.assertEqual(json.loads(claim.content[0].text)['status'], 'IN_PROGRESS')
        asyncio.run(inspect())

    def test_full_stdio_handoff_and_owner_report(self):
        owner_key = engine.bootstrap_owner()
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner approved plan')
        reviewer_key = engine.issue_role_token(str(self.project), 'reviewer')['client_token']
        worker_key = engine.issue_role_token(str(self.project), 'worker')['client_token']

        async def call(token, tool, args):
            params = StdioServerParameters(command=sys.executable,
                args=['-X', 'utf8', str(ROOT / 'server.py')],
                env=dict(os.environ, CLAUDEX_V2_DATA=str(self.data), CLAUDEX_V2_TOKEN=token))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, args)
                    self.assertFalse(result.isError, str(result.content))
                    return json.loads(result.content[0].text)

        async def journey():
            base = {'project_path': str(self.project)}
            task = await call(reviewer_key, 'create_task',
                              dict(base, title='Full handoff', criteria=['Visible result'], phase=1))
            task_id = task['task_id']
            worker = await call(worker_key, 'claim_task', dict(base, task_id=task_id))
            await call(worker_key, 'heartbeat_task',
                       dict(base, task_id=task_id, lease_token=worker['lease_token']))
            await call(worker_key, 'submit_report',
                       dict(base, task_id=task_id, lease_token=worker['lease_token'],
                            summary='Implemented', checks='Verified'))
            reviewer = await call(reviewer_key, 'claim_task', dict(base, task_id=task_id))
            decision = await call(reviewer_key, 'submit_review',
                                  dict(base, task_id=task_id, lease_token=reviewer['lease_token'],
                                       verdict='PASS', evidence={'Visible result': 'Inspected output'},
                                       owner_report=self.owner_report()))
            self.assertEqual(decision['status'], 'PASSED')
            self.assertTrue(decision['owner_report_text'].endswith(
                f'Powered by ClaudexMcp Version {engine.VERSION}'))
            saved = await call(owner_key, 'get_owner_report', dict(base, task_id=task_id))
            self.assertEqual(saved['review']['owner_report_text'], decision['owner_report_text'])
        asyncio.run(journey())

    def test_dashboard_tracks_active_lease_and_standby(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        self.assertEqual(engine.dashboard_snapshot()['projects'][0]['status'], 'STANDBY')
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        self.assertEqual(engine.dashboard_snapshot()['totals']['coding'], 1)
        with engine.database() as db:
            db.execute('UPDATE leases SET expires_at=0 WHERE task_id=?', (task['task_id'],))
        snapshot = engine.dashboard_snapshot()
        self.assertEqual(snapshot['totals']['coding'], 0)
        self.assertTrue(snapshot['projects'][0]['lease_expired'])
        self.assertEqual(snapshot['projects'][0]['status'], 'IN_PROGRESS')

    def test_dashboard_counts_current_linked_projects_not_old_tasks(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        for phase in (1, 2):
            task = engine.create_task(str(self.project), f'Phase {phase}', ['Works'], phase)
            worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
            engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'Done', 'Checked')
            reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Works': 'Inspected'}, owner_report=self.owner_report())
        snapshot = engine.dashboard_snapshot()
        self.assertEqual(snapshot['totals']['projects'], 1)
        self.assertEqual(snapshot['totals']['completed'], 1)
        self.assertEqual(snapshot['projects'][0]['task_count'], 2)
        self.assertEqual(snapshot['source']['database'], str(self.data / 'queue.sqlite3'))
        engine.remove_linking(str(self.project), True)
        unlinked = engine.dashboard_snapshot()
        self.assertEqual(unlinked['totals'], {'projects': 0, 'coding': 0, 'review': 0, 'completed': 0})
        self.assertEqual(unlinked['projects'], [])
        relink = engine.configure_agents(str(self.project), 'codex', 'claude-code', 'New owner plan')
        self.assertEqual(relink['plan_version'], 2)
        relinked = engine.dashboard_snapshot()
        self.assertEqual(relinked['totals']['projects'], 1)
        self.assertEqual(relinked['totals']['completed'], 0)
        self.assertEqual(relinked['projects'][0]['status'], 'STANDBY')
        self.assertEqual(relinked['projects'][0]['task_count'], 2)

    def test_dashboard_standby_after_plan_revision(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'First plan')
        task = engine.create_task(str(self.project), 'Old task', ['Works'], 1)
        engine.cancel_task(str(self.project), task['task_id'], 'Owner changed plan', True)
        engine.revise_plan(str(self.project), 'New plan', 'Owner decision')
        snapshot = engine.dashboard_snapshot()
        self.assertEqual(snapshot['projects'][0]['status'], 'STANDBY')
        self.assertEqual(snapshot['projects'][0]['task_count'], 1)
        self.assertEqual(snapshot['projects'][0]['plan_version'], 2)
        self.assertEqual(engine.next_step(str(self.project))['action'], 'create_task')

    def test_dashboard_poll_uses_read_only_connection(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        owner = engine.bootstrap_owner()
        session = engine.create_dashboard_session(owner)
        with patch.object(engine, 'database', side_effect=AssertionError('write path used')):
            engine.authenticate_dashboard_session(session)
            snapshot = engine.dashboard_snapshot()
        self.assertEqual(snapshot['totals']['projects'], 1)

    def test_plan_history_and_repair_instruction(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Plan one')
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        with self.assertRaisesRegex(engine.ClaudexError, 'Project is linked'):
            engine.configure_agents(str(self.project), 'opencode', 'cursor', 'Plan two')
        with self.assertRaisesRegex(engine.ClaudexError, 'active task'):
            engine.revise_plan(str(self.project), 'Plan two', 'owner')
        engine.record_plan_note(str(self.project), 'Owner discussed Plan two', 'owner discussion')
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'attempt', 'not passed')
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'], 'FAIL', {},
                             'Repair within frozen criteria', self.owner_report())
        retry = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        self.assertEqual(retry['repair_instruction'], 'Repair within frozen criteria')
        engine.submit_report(str(self.project), task['task_id'], retry['lease_token'], 'done', 'passed')
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'], 'PASS',
                             {'Works': 'checked'}, owner_report=self.owner_report())
        engine.revise_plan(str(self.project), 'Plan two', 'owner approved')
        context = engine.get_project_context(str(self.project))
        self.assertEqual([row['plan'] for row in context['plan_revisions']], ['Plan one', 'Plan two'])
        self.assertEqual(context['plan_notes'][0]['note'], 'Owner discussed Plan two')

    def test_owner_can_close_conflicting_task_without_erasing_history(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Manual auth plan')
        task = engine.create_task(str(self.project), 'Manual auth', ['Manual login'], 1, 'MEKO')
        self.assertRegex(task['task_id'], r'^MEKO-PHASE-1-[0-9A-F]{4}$')
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Old implementation', 'Partial', blocker='New owner plan conflicts')
        with self.assertRaisesRegex(engine.ClaudexError, 'confirmation'):
            engine.cancel_task(str(self.project), task['task_id'], 'New OAuth plan')
        closed = engine.cancel_task(str(self.project), task['task_id'], 'New OAuth plan', True)
        self.assertTrue(closed['history_preserved'])
        self.assertEqual(engine.get_owner_report(str(self.project), task['task_id'])['worker_report']['summary'],
                         'Old implementation')
        engine.revise_plan(str(self.project), 'Google OAuth plan', 'owner approved')
        new_task = engine.create_task(str(self.project), 'OAuth', ['Google sign-in'], 2, 'MEKO')
        self.assertEqual(engine.task_status(str(self.project), new_task['task_id'])['plan_version'], 2)

    def test_reviewer_owner_decision_returns_to_review(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        task = engine.create_task(str(self.project), 'Choose auth', ['Authentication decided'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Needs owner decision', 'Inspected', blocker='Plan ambiguous')
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        question = engine.request_owner_decision(str(self.project), task['task_id'], reviewer['lease_token'],
                                                  'Which auth?', ['Google', 'Email'], 'Changes sign-in scope')
        self.assertEqual(question['status'], 'NEEDS_HUMAN')
        self.assertEqual(engine.get_owner_report(str(self.project), task['task_id'])['owner_decision']['options'],
                         ['Google', 'Email'])
        with self.assertRaisesRegex(engine.ClaudexError, 'Valid role lease'):
            engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])
        answer = engine.answer_owner_decision(str(self.project), task['task_id'], 'Google')
        self.assertEqual(answer['status'], 'READY_FOR_REVIEW')
        self.assertEqual(engine.get_owner_report(str(self.project), task['task_id'])['owner_decision']['answer'],
                         'Google')
        self.assertEqual(engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')['status'], 'IN_REVIEW')

    def test_mcp_server_enforces_bound_role(self):
        owner_key = engine.bootstrap_owner()
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        task = engine.create_task(str(self.project), 'Work', ['Works'], 1)
        worker_key = engine.issue_role_token(str(self.project), 'worker')['client_token']
        source = Path(self.tmp.name) / 'owner-note.txt'
        source.write_text('Private source', encoding='utf-8')
        engine.record_plan_attachment(str(self.project), str(source), 'owner source')

        async def inspect():
            params = StdioServerParameters(command=sys.executable,
                args=['-X', 'utf8', str(ROOT / 'server.py')],
                env=dict(os.environ, CLAUDEX_V2_DATA=str(self.data), CLAUDEX_V2_TOKEN=worker_key))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                    await session.initialize()
                    denied = await session.call_tool('delete_task',
                        {'project_path': str(self.project), 'task_id': task['task_id'], 'owner_confirmed': True})
                    self.assertTrue(denied.isError)
                    private = await session.call_tool('list_plan_attachments',
                        {'project_path': str(self.project)})
                    self.assertTrue(private.isError)
                    claim = await session.call_tool('claim_task',
                        {'project_path': str(self.project), 'task_id': task['task_id']})
                    self.assertFalse(claim.isError)
                    self.assertEqual(json.loads(claim.content[0].text)['status'], 'IN_PROGRESS')
            params.env['CLAUDEX_V2_TOKEN'] = owner_key
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as session:
                    await session.initialize()
                    denied = await session.call_tool('submit_review',
                        {'project_path': str(self.project), 'task_id': task['task_id'],
                         'lease_token': 'fake', 'verdict': 'PASS', 'evidence': {}, 'owner_report': self.owner_report()})
                    self.assertTrue(denied.isError)
                    visible = await session.call_tool('list_plan_attachments',
                        {'project_path': str(self.project)})
                    self.assertFalse(visible.isError)
        asyncio.run(inspect())

    def test_http_daemon_accepts_owner_and_rejects_unpaired_client(self):
        owner_key = engine.bootstrap_owner()
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen([sys.executable, str(ROOT / 'server.py'), '--http'],
            env=dict(os.environ, CLAUDEX_V2_DATA=str(self.data), CLAUDEX_V2_PORT=str(port)),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: process.kill() if process.poll() is None else None)
        endpoint = f'http://127.0.0.1:{port}'
        for _ in range(60):
            try:
                with urllib.request.urlopen(endpoint + '/health', timeout=0.5) as reply:
                    self.assertEqual(json.load(reply)['version'], engine.VERSION)
                break
            except (OSError, TimeoutError):
                time.sleep(0.1)
        else:
            self.fail('HTTP daemon did not become healthy')

        with httpx.Client(base_url=endpoint) as browser:
            self.assertEqual(browser.get('/').status_code, 200)
            self.assertIn('Claudex Dashboard', browser.get('/').text)
            init = {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                    'params': {'protocolVersion': '2025-03-26', 'capabilities': {},
                               'clientInfo': {'name': 'origin-test', 'version': '1'}}}
            self.assertEqual(browser.post('/mcp', json=init, headers={
                'Origin': 'https://evil.example', 'Accept': 'application/json, text/event-stream'}).status_code, 403)
            self.assertEqual(browser.get('/api/dashboard').status_code, 401)
            self.assertEqual(browser.post('/login', json={'token': 'wrong'}).status_code, 401)
            self.assertEqual(browser.post('/login', json={'token': owner_key},
                                          headers={'Origin': 'https://example.com'}).status_code, 403)
            self.assertEqual(browser.post('/login', json={'token': owner_key}).status_code, 200)
            initial = browser.get('/api/dashboard').json()
            self.assertEqual(browser.get('/api/dashboard').headers['cache-control'], 'no-store')
            self.assertEqual(initial['version'], engine.VERSION)
            self.assertEqual(initial['totals']['projects'], 0)
            engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
            task = engine.create_task(str(self.project), 'Live task', ['Visible'], 1)
            updated = browser.get('/api/dashboard').json()
            self.assertEqual(updated['totals']['projects'], 1)
            self.assertEqual(updated['projects'][0]['task'], task['task_id'])
            self.assertEqual(updated['projects'][0]['status'], 'READY')
            worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
            self.assertEqual(browser.get('/api/dashboard').json()['totals']['coding'], 1)
            engine.submit_report(str(self.project), task['task_id'], worker['lease_token'], 'Done', 'Checked')
            self.assertEqual(browser.get('/api/dashboard').json()['totals']['review'], 1)
            reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Visible': 'Inspected'}, owner_report=self.owner_report())
            self.assertEqual(browser.get('/api/dashboard').json()['totals']['completed'], 1)
            engine.remove_linking(str(self.project), True)
            self.assertEqual(browser.get('/api/dashboard').json()['totals']['projects'], 0)
            self.assertEqual(browser.post('/logout').status_code, 200)
            self.assertEqual(browser.get('/api/dashboard').status_code, 401)

        async def inspect():
            async with httpx.AsyncClient(headers={'Authorization': f'Bearer {owner_key}'}) as http:
                async with streamable_http_client(endpoint + '/mcp', http_client=http) as (read, write, _):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as session:
                        await session.initialize()
                        result = await session.call_tool('configure_agents',
                            {'project_path': str(self.project), 'reviewer': 'codex',
                             'worker': 'claude-code', 'agreed_plan': 'Owner plan'})
                        self.assertFalse(result.isError)
            async with httpx.AsyncClient() as http:
                async with streamable_http_client(endpoint + '/mcp', http_client=http) as (read, write, _):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as session:
                        await session.initialize()
                        result = await session.call_tool('account_status', {'project_path': str(self.project)})
                        self.assertTrue(result.isError)
        asyncio.run(inspect())
        process.terminate()
        process.wait(timeout=5)

    def test_console_free_server_entry_starts_http_health(self):
        if os.name != 'nt':
            self.skipTest('Windows scheduled launcher')
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen([sys.executable, str(ROOT / 'scripts' / 'server-hidden.py'),
                                    '--http', '--port', str(port)],
            env=dict(os.environ, CLAUDEX_V2_DATA=str(self.data)),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=0.5) as reply:
                        self.assertEqual(json.load(reply)['version'], engine.VERSION)
                    break
                except (OSError, TimeoutError):
                    if process.poll() is not None:
                        self.fail('Console-free server entry exited before health became ready')
                    time.sleep(0.1)
            else:
                self.fail('Console-free server entry did not become healthy')
        finally:
            process.terminate()
            process.wait(timeout=5)

    def test_report_image_fetch_is_recorded_before_pass(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        image = self.project / 'shot.png'
        image.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jS5sAAAAASUVORK5CYII='))
        task = engine.create_task(str(self.project), 'Screen', ['Screenshot checked'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Screen ready', 'visual check', media_paths=['shot.png'])
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        media_id = engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])['media'][0]['media_id']
        with self.assertRaisesRegex(engine.ClaudexError, 'Fetch required report images'):
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Screenshot checked': 'looks correct'})
        data, mime = engine.get_report_image(str(self.project), task['task_id'], reviewer['lease_token'], media_id)
        self.assertEqual(data, image.read_bytes())
        self.assertEqual(mime, 'image/png')
        self.assertTrue(engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])['ready_for_pass'])
        result = engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                      'PASS', {'Screenshot checked': 'looks correct'}, owner_report=self.owner_report())
        self.assertEqual(result['status'], 'PASSED')
        self.assertIn('Powered by ClaudexMcp Version', result['owner_report_text'])
        self.assertIn('![shot.png]', result['owner_report_text'])
        self.assertIn('Buka folder bukti', result['owner_report_text'])

    def test_pass_rechecks_media_after_fetch(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        image = self.project / 'shot.png'
        image.write_bytes(base64.b64decode(
            'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jS5sAAAAASUVORK5CYII='))
        task = engine.create_task(str(self.project), 'Screen', ['Screenshot checked'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Screen ready', 'visual check', media_paths=['shot.png'])
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        media_id = engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])['media'][0]['media_id']
        engine.get_report_image(str(self.project), task['task_id'], reviewer['lease_token'], media_id)
        image.write_bytes(b'changed')
        with self.assertRaisesRegex(engine.ClaudexError, 'changed after submission'):
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Screenshot checked': 'Inspected'}, owner_report=self.owner_report())

    def test_video_requires_reviewer_inspection_note_before_pass(self):
        engine.configure_agents(str(self.project), 'codex', 'claude-code', 'Owner plan')
        video = self.project / 'journey.mp4'
        video.write_bytes(b'video fixture')
        task = engine.create_task(str(self.project), 'Journey', ['Video checked'], 1)
        worker = engine.claim_task(str(self.project), task['task_id'], 'worker', 'claude-code')
        engine.submit_report(str(self.project), task['task_id'], worker['lease_token'],
                             'Journey ready', 'manual inspection', media_paths=['journey.mp4'])
        reviewer = engine.claim_task(str(self.project), task['task_id'], 'reviewer', 'codex')
        video_id = engine.report_preflight(str(self.project), task['task_id'], reviewer['lease_token'])['media'][0]['media_id']
        with self.assertRaisesRegex(engine.ClaudexError, 'inspection notes'):
            engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                 'PASS', {'Video checked': 'Observed'}, owner_report=self.owner_report())
        saved = engine.submit_review(str(self.project), task['task_id'], reviewer['lease_token'],
                                     'PASS', {'Video checked': 'Observed'}, owner_report=self.owner_report(),
                                     video_inspection={video_id: 'Reviewed the full journey externally'})
        self.assertEqual(saved['status'], 'PASSED')


if __name__ == '__main__':
    unittest.main()
