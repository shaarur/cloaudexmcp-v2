"""Independent Claudex v2 queue. No v1 imports or data access."""

import json
import os
import secrets
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


VERSION = '2.0.0-dev.1'
ROOT = Path(__file__).resolve().parent
AGENTS = {'claude-code', 'codex', 'copilot-cli', 'cursor', 'opencode'}
STATUS_LABELS = {'READY': 'Ready for coding', 'IN_PROGRESS': 'Coding in progress',
                 'READY_FOR_REVIEW': 'Awaiting review', 'IN_REVIEW': 'Under review',
                 'PASSED': 'Completed'}
DATA = Path(os.environ.get('CLAUDEX_V2_DATA') or
            Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.local' / 'share') / 'ClaudexMCP' / 'v2')


class ClaudexError(ValueError):
    pass


def git_root(project_path):
    path = Path(project_path)
    if not path.is_absolute() or not path.is_dir():
        raise ClaudexError('Provide an existing absolute project directory')
    result = subprocess.run(['git', '-C', str(path), 'rev-parse', '--show-toplevel'],
                            capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise ClaudexError('Project must be a Git repository')
    root = Path(result.stdout.strip()).resolve()
    if root != path.resolve():
        raise ClaudexError(f'Use the Git root: {root}')
    return str(root)


@contextmanager
def database():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATA / 'queue.sqlite3', timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    db.executescript('''
        CREATE TABLE IF NOT EXISTS projects (
          path TEXT PRIMARY KEY, reviewer TEXT NOT NULL, worker TEXT NOT NULL,
          plan TEXT NOT NULL, plan_version INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL,
          criteria TEXT NOT NULL, plan_version INTEGER NOT NULL,
          status TEXT NOT NULL, worker_report TEXT, review TEXT,
          created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS leases (
          task_id TEXT PRIMARY KEY, role TEXT NOT NULL, token TEXT NOT NULL);
    ''')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _row(row):
    return dict(row) if row else None


def configure_agents(project_path, reviewer, worker, agreed_plan):
    project = git_root(project_path)
    if reviewer not in AGENTS or worker not in AGENTS:
        raise ClaudexError('Unsupported agent ID')
    if not agreed_plan.strip():
        raise ClaudexError('Agreed owner plan is required')
    with database() as db:
        old = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        version = (old['plan_version'] + (old['plan'] != agreed_plan) if old else 1)
        db.execute('INSERT INTO projects VALUES(?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET '
                   'reviewer=excluded.reviewer,worker=excluded.worker,plan=excluded.plan,plan_version=excluded.plan_version',
                   (project, reviewer, worker, agreed_plan, version))
    return {'project_path': project, 'reviewer': reviewer, 'worker': worker,
            'plan_version': version, 'server_version': VERSION}


def get_project_context(project_path):
    project = git_root(project_path)
    with database() as db:
        return _row(db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()) or {}


def list_tasks(project_path, advanced=False):
    project = git_root(project_path)
    with database() as db:
        rows = [_row(row) for row in db.execute('SELECT id,title,status,plan_version,updated_at FROM tasks '
                                               'WHERE project=? ORDER BY created_at,id', (project,))]
    if advanced:
        return rows
    return [{'task_id': row['id'], 'title': row['title'], 'status': row['status'],
             'status_label': STATUS_LABELS.get(row['status'], row['status'])} for row in rows]


def create_task(project_path, title, criteria, phase, project_code=''):
    project = git_root(project_path)
    if not title.strip() or not criteria or not all(isinstance(x, str) and x.strip() for x in criteria):
        raise ClaudexError('Title and nonempty acceptance criteria are required')
    if int(phase) < 1:
        raise ClaudexError('Phase must be positive')
    code = ''.join(c if c.isalnum() else '-' for c in (project_code or Path(project).name).upper()).strip('-')[:16]
    if not code:
        raise ClaudexError('Project code needs letters or numbers')
    with database() as db:
        binding = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not binding:
            raise ClaudexError('Configure roles and agreed plan first')
        active = db.execute("SELECT 1 FROM tasks WHERE project=? AND status NOT IN ('PASSED','DELETED')", (project,)).fetchone()
        if active:
            raise ClaudexError('Finish the active task before creating another')
        task_id = f'{code}-PHASE-{phase}-{secrets.token_hex(2).upper()}'
        now = time.time()
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (task_id, project, title.strip(), json.dumps(criteria), binding['plan_version'],
                    'READY', None, None, now, now))
    return {'task_id': task_id, 'status': 'READY', 'plan_version': binding['plan_version']}


def _task(db, project, task_id):
    row = db.execute('SELECT * FROM tasks WHERE project=? AND id=?', (project, task_id)).fetchone()
    if not row:
        raise ClaudexError('Task not found in this project')
    return row


def claim_task(project_path, task_id, role, agent):
    project = git_root(project_path)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        binding = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not binding or role not in ('worker', 'reviewer') or agent != binding[role]:
            raise ClaudexError('Agent is not assigned to this role')
        task = _task(db, project, task_id)
        expected = 'READY' if role == 'worker' else 'READY_FOR_REVIEW'
        if task['status'] != expected:
            raise ClaudexError(f'Task is {task["status"]}, expected {expected}')
        token = secrets.token_urlsafe(24)
        target = 'IN_PROGRESS' if role == 'worker' else 'IN_REVIEW'
        db.execute('UPDATE tasks SET status=?, updated_at=? WHERE id=?', (target, time.time(), task_id))
        db.execute('INSERT OR REPLACE INTO leases VALUES(?,?,?)', (task_id, role, token))
        return {'task_id': task_id, 'lease_token': token, 'status': target,
                'title': task['title'], 'criteria': json.loads(task['criteria']),
                'plan_version': task['plan_version']}


def _lease(db, task_id, role, token):
    row = db.execute('SELECT * FROM leases WHERE task_id=?', (task_id,)).fetchone()
    if not row or row['role'] != role or not secrets.compare_digest(row['token'], token):
        raise ClaudexError('Valid role lease required')


def submit_report(project_path, task_id, lease_token, summary, checks, blocker=''):
    project = git_root(project_path)
    if not summary.strip():
        raise ClaudexError('Worker summary required')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        _lease(db, task_id, 'worker', lease_token)
        if task['status'] != 'IN_PROGRESS':
            raise ClaudexError('Worker task is not in progress')
        report = {'summary': summary, 'checks': checks, 'blocker': blocker}
        db.execute('UPDATE tasks SET status=?,worker_report=?,updated_at=? WHERE id=?',
                   ('READY_FOR_REVIEW', json.dumps(report), time.time(), task_id))
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
    return {'task_id': task_id, 'status': 'READY_FOR_REVIEW', 'blocker': bool(blocker)}


def submit_review(project_path, task_id, lease_token, verdict, evidence, repair_instruction=''):
    project = git_root(project_path)
    if verdict not in ('PASS', 'FAIL'):
        raise ClaudexError('Verdict must be PASS or FAIL')
    if verdict == 'FAIL' and not repair_instruction.strip():
        raise ClaudexError('FAIL requires a reviewer repair instruction')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        _lease(db, task_id, 'reviewer', lease_token)
        if task['status'] != 'IN_REVIEW':
            raise ClaudexError('Task is not in review')
        criteria = json.loads(task['criteria'])
        worker_report = json.loads(task['worker_report'])
        if verdict == 'PASS' and worker_report.get('blocker'):
            raise ClaudexError('Resolve the worker blocker before PASS')
        if verdict == 'PASS' and (set(evidence) != set(criteria) or not all(str(x).strip() for x in evidence.values())):
            raise ClaudexError('PASS requires evidence for every frozen criterion')
        review = {'verdict': verdict, 'evidence': evidence, 'repair_instruction': repair_instruction}
        status = 'PASSED' if verdict == 'PASS' else 'READY'
        db.execute('UPDATE tasks SET status=?,review=?,updated_at=? WHERE id=?',
                   (status, json.dumps(review), time.time(), task_id))
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
    return {'task_id': task_id, 'status': status, 'verdict': verdict}


def get_owner_report(project_path, task_id):
    project = git_root(project_path)
    with database() as db:
        task = _task(db, project, task_id)
        return {'task_id': task_id, 'project': Path(project).name, 'title': task['title'],
                'status': task['status'], 'plan_version': task['plan_version'],
                'criteria': json.loads(task['criteria']),
                'worker_report': json.loads(task['worker_report']) if task['worker_report'] else None,
                'review': json.loads(task['review']) if task['review'] else None,
                'server_version': VERSION}


def account_status(project_path):
    project = git_root(project_path)
    with database() as db:
        binding = db.execute('SELECT reviewer,worker,plan_version FROM projects WHERE path=?',
                             (project,)).fetchone()
        return {'project_path': project, 'linked': bool(binding),
                'mcp_connection': 'connected',
                'reviewer': binding['reviewer'] if binding else None,
                'worker': binding['worker'] if binding else None,
                'plan_version': binding['plan_version'] if binding else None,
                'server_version': VERSION}


def reconnect_project(project_path):
    """Recheck a saved link; the MCP host manages its own transport reconnect."""
    status = account_status(project_path)
    if not status['linked']:
        raise ClaudexError('Project has no saved link; configure roles and plan first')
    return dict(status, connection='ready')


def change_role(project_path, role, agent):
    project = git_root(project_path)
    if role not in ('reviewer', 'worker') or agent not in AGENTS:
        raise ClaudexError('Choose reviewer or worker and a supported agent')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        binding = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not binding:
            raise ClaudexError('Project is not linked')
        busy = db.execute("SELECT 1 FROM tasks WHERE project=? AND status IN ('IN_PROGRESS','IN_REVIEW','READY_FOR_REVIEW')",
                          (project,)).fetchone()
        if busy:
            raise ClaudexError('Finish the active worker or review stage before changing roles')
        db.execute(f'UPDATE projects SET {role}=? WHERE path=?', (agent, project))
    return account_status(project)


def remove_linking(project_path, owner_confirmed=False):
    project = git_root(project_path)
    if not owner_confirmed:
        raise ClaudexError('Owner confirmation required to remove linking')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        busy = db.execute("SELECT 1 FROM tasks WHERE project=? AND status NOT IN ('PASSED','DELETED')",
                          (project,)).fetchone()
        if busy:
            raise ClaudexError('Finish or delete active tasks before removing linking')
        removed = db.execute('DELETE FROM projects WHERE path=?', (project,)).rowcount
    return {'project_path': project, 'removed': bool(removed), 'tasks_preserved': True}


def task_status(project_path, task_id):
    report = get_owner_report(project_path, task_id)
    return dict(report, status_label=STATUS_LABELS.get(report['status'], report['status']),
                next_step=next_step_for_status(report['status']))


def next_step_for_status(status):
    return {'READY': 'Coding worker can claim this task',
            'IN_PROGRESS': 'Wait for the worker report',
            'READY_FOR_REVIEW': 'Planner/reviewer should inspect the report',
            'IN_REVIEW': 'Wait for the reviewer decision',
            'PASSED': 'Create the next task or stand by'}.get(status, 'Inspect task state')


def next_step(project_path):
    project = git_root(project_path)
    account = account_status(project)
    if not account['linked']:
        return {'action': 'configure_agents', 'reason': 'Project is not linked'}
    tasks = list_tasks(project)
    for task in reversed(tasks):
        if task['status'] != 'PASSED':
            return {'action': next_step_for_status(task['status']), 'task_id': task['task_id']}
    return {'action': 'create_task', 'reason': 'No active task'}


def version_health():
    versions = {'engine': VERSION}
    for label, file in [('codex_plugin', ROOT / 'plugin.json'),
                        ('claude_plugin', ROOT / '.claude-plugin' / 'plugin.json')]:
        try:
            versions[label] = json.loads(file.read_text(encoding='utf-8'))['version']
        except (OSError, ValueError, KeyError):
            versions[label] = None
    return {'versions': versions, 'matched': len(set(versions.values())) == 1,
            'mcp_connection': 'connected',
            'note': 'This call proves the current MCP process is reachable; it does not check GitHub for updates.'}


def preview_remove_linking(project_path):
    account = account_status(project_path)
    tasks = list_tasks(project_path)
    return {'project_path': account['project_path'], 'linked': account['linked'],
            'reviewer': account['reviewer'], 'worker': account['worker'],
            'task_count': len(tasks), 'effect': 'Remove this project link; completed task records and Git files stay.'}


def preview_delete_task(project_path, task_id):
    report = task_status(project_path, task_id)
    return {'project_path': git_root(project_path), 'task_id': task_id,
            'title': report['title'], 'status': report['status'],
            'deletable': report['status'] not in ('IN_PROGRESS', 'IN_REVIEW'),
            'effect': 'Delete this task queue record and its review history; Git files and commits stay.'}


def delete_task(project_path, task_id, owner_confirmed=False):
    project = git_root(project_path)
    if not owner_confirmed:
        raise ClaudexError('Owner confirmation required to delete a task')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        if task['status'] in ('IN_PROGRESS', 'IN_REVIEW'):
            raise ClaudexError('Cannot delete a task with an active lease')
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
        db.execute('DELETE FROM tasks WHERE id=? AND project=?', (task_id, project))
    return {'task_id': task_id, 'deleted': True, 'project_files_preserved': True}


def project_folder_status(project_path):
    project = git_root(project_path)
    with database() as db:
        rows = db.execute('SELECT status,COUNT(*) AS count FROM tasks WHERE project=? GROUP BY status',
                          (project,)).fetchall()
    return {'project_path': project, 'git_root': True, 'linked': account_status(project)['linked'],
            'task_counts': {row['status']: row['count'] for row in rows}, 'server_version': VERSION}
