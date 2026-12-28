"""Independent Claudex v2 queue. No v1 imports or data access."""

import json
import os
import secrets
import sqlite3
import subprocess
import time
import hashlib
import mimetypes
import shutil
from contextlib import contextmanager, closing
from pathlib import Path


VERSION = '2.0.0-dev.17'
ROOT = Path(__file__).resolve().parent
AGENTS = {'claude-code', 'codex', 'copilot-cli', 'cursor', 'opencode'}
STATUS_LABELS = {'READY': 'Ready for coding', 'IN_PROGRESS': 'Worker has claimed task',
                 'READY_FOR_REVIEW': 'Awaiting review', 'IN_REVIEW': 'Under review',
                 'PASSED': 'Completed', 'CANCELLED': 'Closed for plan change',
                 'NEEDS_HUMAN': 'Owner decision needed'}
DATA = Path(os.environ.get('CLAUDEX_V2_DATA') or
            Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.local' / 'share') / 'ClaudexMCP' / 'v2')
LEASE_SECONDS = 900
REPORT_FIELDS = ('summary', 'work_done', 'checks', 'evidence', 'decision_reason', 'next_step', 'owner_action')
REPORT_LABELS = {
    'ms': ('Ringkasan', 'Kerja siap', 'Semakan', 'Bukti', 'Sebab keputusan', 'Langkah seterusnya', 'Tindakan owner'),
    'id': ('Ringkasan', 'Pekerjaan selesai', 'Pemeriksaan', 'Bukti', 'Alasan keputusan', 'Langkah berikutnya', 'Tindakan pemilik'),
    'en': ('Summary', 'Work completed', 'Checks', 'Evidence', 'Decision reason', 'Next step', 'Owner action'),
}


class ClaudexError(ValueError):
    pass


def git_root(project_path):
    path = Path(project_path)
    if not path.is_absolute() or not path.is_dir():
        raise ClaudexError('Provide an existing absolute project directory')
    result = subprocess.run(['git', '-C', str(path), 'rev-parse', '--show-toplevel'],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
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
          task_id TEXT PRIMARY KEY, role TEXT NOT NULL, token TEXT NOT NULL,
          client_id TEXT, expires_at REAL, heartbeat_at REAL);
        CREATE TABLE IF NOT EXISTS plan_revisions (
          project TEXT NOT NULL, version INTEGER NOT NULL, plan TEXT NOT NULL,
          source TEXT NOT NULL, created_at REAL NOT NULL,
          PRIMARY KEY(project,version));
        CREATE TABLE IF NOT EXISTS plan_notes (
          id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
          note TEXT NOT NULL, source TEXT NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_attachments (
          id TEXT PRIMARY KEY, project TEXT NOT NULL, filename TEXT NOT NULL,
          source TEXT NOT NULL, mime_type TEXT NOT NULL, sha256 TEXT NOT NULL,
          size INTEGER NOT NULL, content BLOB NOT NULL, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS access_keys (
          digest TEXT PRIMARY KEY, project TEXT NOT NULL, role TEXT NOT NULL,
          agent TEXT, created_at REAL NOT NULL, revoked_at REAL);
        CREATE TABLE IF NOT EXISTS task_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
          task_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
          created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS review_fetches (
          task_id TEXT NOT NULL, lease_digest TEXT NOT NULL,
          media_id TEXT NOT NULL, fetched_at REAL NOT NULL,
          PRIMARY KEY(task_id,lease_digest,media_id));
        CREATE TABLE IF NOT EXISTS dashboard_sessions (
          digest TEXT PRIMARY KEY, expires_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS owner_decisions (
          task_id TEXT PRIMARY KEY, question TEXT NOT NULL, options TEXT NOT NULL,
          consequences TEXT NOT NULL, answer TEXT, asked_at REAL NOT NULL,
          answered_at REAL);
    ''')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(leases)')}
    for name, kind in [('client_id', 'TEXT'), ('expires_at', 'REAL'), ('heartbeat_at', 'REAL')]:
        if name not in columns:
            try:
                db.execute(f'ALTER TABLE leases ADD COLUMN {name} {kind}')
            except sqlite3.OperationalError as exc:
                if 'duplicate column name' not in str(exc):
                    raise
    db.execute("INSERT OR IGNORE INTO plan_revisions(project,version,plan,source,created_at) "
               "SELECT path,plan_version,plan,'migrated v2 plan',0 FROM projects")
    db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def dashboard_database():
    """Read a committed dashboard snapshot without running schema writes on each poll."""
    path = DATA / 'queue.sqlite3'
    if not path.is_file():
        raise ClaudexError('Claudex database has not been initialized')
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    try:
        yield db
    finally:
        db.close()


def backup_database(destination):
    """Make a consistent SQLite backup, including committed WAL changes."""
    target = Path(destination).expanduser()
    source = DATA / 'queue.sqlite3'
    if not target.is_absolute() or target.exists() or not source.is_file():
        raise ClaudexError('Choose a new absolute backup path after initializing Claudex')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.' + secrets.token_hex(4) + '.tmp')
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original:
            with closing(sqlite3.connect(temporary)) as backup:
                original.backup(backup)
                if backup.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ClaudexError('Backup integrity check failed')
        if os.name != 'nt':
            temporary.chmod(0o600)
        if target.exists():
            raise ClaudexError('Backup path already exists')
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return {'backup_path': str(target), 'contains_credentials': True}


def restore_database(backup_path, new_data_directory):
    """Restore into a new directory; never overwrite a running data store."""
    source = Path(backup_path).expanduser()
    target_dir = Path(new_data_directory).expanduser()
    if not source.is_absolute() or not source.is_file() or not target_dir.is_absolute() or target_dir.exists():
        raise ClaudexError('Provide an existing absolute backup and a new absolute data directory')
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as backup:
        if backup.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ClaudexError('Backup integrity check failed')
        tables = {row[0] for row in backup.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'projects', 'tasks', 'access_keys', 'plan_revisions'}.issubset(tables):
            raise ClaudexError('File is not a Claudex backup')
    target_dir.mkdir(parents=True)
    target = target_dir / 'queue.sqlite3'
    try:
        shutil.copyfile(source, target)
        with closing(sqlite3.connect(target)) as restored:
            if restored.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ClaudexError('Restored database integrity check failed')
        if os.name != 'nt':
            target.chmod(0o600)
    except Exception:
        target.unlink(missing_ok=True)
        target_dir.rmdir()
        raise
    return {'data_directory': str(target_dir), 'restored': True}


def _row(row):
    return dict(row) if row else None


def _digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def bootstrap_owner():
    """Print-once local setup credential; never expose it through an MCP tool."""
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM access_keys WHERE role='owner' AND revoked_at IS NULL").fetchone():
            raise ClaudexError('Owner credential already exists')
        token = secrets.token_urlsafe(32)
        db.execute('INSERT INTO access_keys VALUES(?,?,?,?,?,NULL)',
                   (_digest(token), '*', 'owner', None, time.time()))
    return token


def rotate_owner():
    """Local recovery command; revokes prior owner credentials and dashboard sessions."""
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM access_keys WHERE role='owner' AND revoked_at IS NULL").fetchone():
            raise ClaudexError('Owner credential does not exist; run bootstrap-owner')
        db.execute("UPDATE access_keys SET revoked_at=? WHERE role='owner' AND revoked_at IS NULL", (time.time(),))
        db.execute('DELETE FROM dashboard_sessions')
        token = secrets.token_urlsafe(32)
        db.execute('INSERT INTO access_keys VALUES(?,?,?,?,?,NULL)',
                   (_digest(token), '*', 'owner', None, time.time()))
    return token


def authenticate(project_path, token, allowed_roles):
    if not token:
        raise ClaudexError('Claudex client credential required')
    project = git_root(project_path)
    with database() as db:
        row = db.execute('SELECT project,role,agent FROM access_keys WHERE digest=? AND revoked_at IS NULL',
                         (_digest(token),)).fetchone()
        if not row or row['role'] not in allowed_roles or row['project'] not in (project, '*'):
            raise ClaudexError('Client is not authorized for this project action')
        if row['role'] != 'owner':
            binding = db.execute('SELECT reviewer,worker FROM projects WHERE path=?', (project,)).fetchone()
            if not binding or row['agent'] != binding[row['role']]:
                raise ClaudexError('Client role binding is no longer active')
    return {'role': row['role'], 'agent': row['agent'], 'client_id': _digest(token)}


def authenticate_owner_token(token):
    if not token:
        raise ClaudexError('Owner credential required')
    with database() as db:
        found = db.execute("SELECT 1 FROM access_keys WHERE digest=? AND role='owner' AND revoked_at IS NULL",
                           (_digest(token),)).fetchone()
    if not found:
        raise ClaudexError('Owner credential is invalid')


def save_client_token(file_path, project_path, role, token):
    """Pair a local plugin instance without writing credentials into the plugin package."""
    path = Path(file_path).expanduser().resolve()
    if role == 'owner':
        authenticate_owner_token(token)
        project = '*'
    elif role in ('reviewer', 'worker'):
        project = git_root(project_path)
        authenticate(project, token, (role,))
    else:
        raise ClaudexError('Choose owner, reviewer or worker')
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        content = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'projects': {}}
    except (OSError, ValueError):
        raise ClaudexError('Client credential file is unreadable') from None
    if content.get('role') not in (None, role):
        raise ClaudexError('One plugin instance may hold only one agent role')
    content['role'] = role
    if role == 'owner':
        content['owner'] = token
    else:
        content.setdefault('projects', {}).setdefault(project, {})[role] = token
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(content, indent=2), encoding='utf-8')
    if os.name != 'nt':
        temporary.chmod(0o600)
    os.replace(temporary, path)
    return {'credential_file': str(path), 'project_path': project, 'role': role, 'paired': True}


def keyring_tokens(file_path, project_path, allowed_roles):
    if not file_path or not Path(file_path).is_file():
        return []
    try:
        content = json.loads(Path(file_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise ClaudexError('Client credential file is unreadable') from None
    values = []
    for role in allowed_roles:
        if role != content.get('role'):
            continue
        token = content.get('owner') if role == 'owner' else content.get('projects', {}).get(project_path, {}).get(role)
        if isinstance(token, str) and token:
            values.append(token)
    return values


def create_dashboard_session(owner_token):
    authenticate_owner_token(owner_token)
    token = secrets.token_urlsafe(32)
    with database() as db:
        db.execute('INSERT INTO dashboard_sessions VALUES(?,?)', (_digest(token), time.time() + 30 * 86400))
    return token


def authenticate_dashboard_session(token):
    if not token:
        raise ClaudexError('Dashboard sign-in required')
    with dashboard_database() as db:
        found = db.execute('SELECT 1 FROM dashboard_sessions WHERE digest=? AND expires_at>?',
                           (_digest(token), time.time())).fetchone()
    if not found:
        raise ClaudexError('Dashboard session expired')


def revoke_dashboard_session(token):
    if token:
        with database() as db:
            db.execute('DELETE FROM dashboard_sessions WHERE digest=?', (_digest(token),))


def issue_role_token(project_path, role):
    project = git_root(project_path)
    if role not in ('reviewer', 'worker'):
        raise ClaudexError('Choose reviewer or worker')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        binding = db.execute('SELECT reviewer,worker FROM projects WHERE path=?', (project,)).fetchone()
        if not binding:
            raise ClaudexError('Configure project roles first')
        db.execute('UPDATE access_keys SET revoked_at=? WHERE project=? AND role=? AND revoked_at IS NULL',
                   (time.time(), project, role))
        db.execute('UPDATE leases SET expires_at=0 WHERE role=? AND task_id IN '
                   '(SELECT id FROM tasks WHERE project=?)', (role, project))
        token = secrets.token_urlsafe(32)
        db.execute('INSERT INTO access_keys VALUES(?,?,?,?,?,NULL)',
                   (_digest(token), project, role, binding[role], time.time()))
    return {'project_path': project, 'role': role, 'agent': binding[role], 'client_token': token}


def configure_agents(project_path, reviewer, worker, agreed_plan):
    project = git_root(project_path)
    if reviewer not in AGENTS or worker not in AGENTS:
        raise ClaudexError('Unsupported agent ID')
    if reviewer == worker:
        raise ClaudexError('Reviewer and worker must be different agents')
    if not agreed_plan.strip():
        raise ClaudexError('Agreed owner plan is required')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        old = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if old:
            if (old['reviewer'], old['worker'], old['plan']) != (reviewer, worker, agreed_plan):
                raise ClaudexError('Project is linked; use change_role or revise_plan after resolving active work')
            version = old['plan_version']
        else:
            prior = db.execute('SELECT MAX(version) FROM plan_revisions WHERE project=?', (project,)).fetchone()[0]
            version = (prior or 0) + 1
            db.execute('INSERT INTO projects VALUES(?,?,?,?,?)',
                       (project, reviewer, worker, agreed_plan, version))
            db.execute('INSERT INTO plan_revisions VALUES(?,?,?,?,?)',
                       (project, version, agreed_plan, 'owner-approved initial plan', time.time()))
    return {'project_path': project, 'reviewer': reviewer, 'worker': worker,
            'plan_version': version, 'server_version': VERSION,
            'powered_by': f'Powered by ClaudexMcp Version {VERSION}'}


def record_plan_note(project_path, note, source):
    project = git_root(project_path)
    if not note.strip() or not source.strip():
        raise ClaudexError('Plan note and its source are required')
    with database() as db:
        if not db.execute('SELECT 1 FROM projects WHERE path=?', (project,)).fetchone():
            raise ClaudexError('Project is not linked')
        cursor = db.execute('INSERT INTO plan_notes(project,note,source,created_at) VALUES(?,?,?,?)',
                            (project, note.strip(), source.strip(), time.time()))
    return {'note_id': cursor.lastrowid, 'recorded': True}


def record_plan_attachment(project_path, file_path, source):
    """Archive a bounded owner source in SQLite so database backup includes it."""
    project = git_root(project_path)
    path = Path(file_path)
    if not path.is_absolute() or not path.is_file() or not source.strip():
        raise ClaudexError('Provide an existing absolute attachment path and its source')
    with path.open('rb') as handle:
        content = handle.read(16 * 1024 * 1024 + 1)
    if len(content) > 16 * 1024 * 1024:
        raise ClaudexError('Plan attachment exceeds 16 MiB; provide a smaller source file')
    attachment_id = secrets.token_hex(8)
    mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
    digest = hashlib.sha256(content).hexdigest()
    with database() as db:
        if not db.execute('SELECT 1 FROM projects WHERE path=?', (project,)).fetchone():
            raise ClaudexError('Project is not linked')
        db.execute('INSERT INTO plan_attachments VALUES(?,?,?,?,?,?,?,?,?)',
                   (attachment_id, project, path.name, source.strip(), mime, digest,
                    len(content), content, time.time()))
    return {'attachment_id': attachment_id, 'filename': path.name, 'sha256': digest,
            'size': len(content), 'archived': True}


def list_plan_attachments(project_path):
    project = git_root(project_path)
    with database() as db:
        return [dict(row) for row in db.execute(
            'SELECT id AS attachment_id,filename,source,mime_type,sha256,size,created_at '
            'FROM plan_attachments WHERE project=? ORDER BY created_at,id', (project,))]


def export_plan_attachment(project_path, attachment_id, destination):
    """Export one archived source to a new file within the bound Git project."""
    project = git_root(project_path)
    path = Path(destination)
    if not path.is_absolute() or not path.resolve().is_relative_to(Path(project)) or not path.parent.is_dir():
        raise ClaudexError('Choose a new destination file within this Git project')
    with database() as db:
        row = db.execute('SELECT filename,sha256,content FROM plan_attachments WHERE project=? AND id=?',
                         (project, attachment_id)).fetchone()
        if not row:
            raise ClaudexError('Plan attachment not found in this project')
        content = row['content']
    if hashlib.sha256(content).hexdigest() != row['sha256']:
        raise ClaudexError('Archived attachment hash does not match')
    try:
        with path.open('xb') as handle:
            handle.write(content)
    except FileExistsError:
        raise ClaudexError('Choose a new destination file; existing files are not overwritten') from None
    return {'attachment_id': attachment_id, 'exported_path': str(path), 'sha256': row['sha256']}


def revise_plan(project_path, agreed_plan, source):
    project = git_root(project_path)
    if not agreed_plan.strip() or not source.strip():
        raise ClaudexError('Agreed plan and source are required')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        old = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not old:
            raise ClaudexError('Project is not linked')
        active = db.execute("SELECT 1 FROM tasks WHERE project=? AND status NOT IN ('PASSED','CANCELLED')", (project,)).fetchone()
        if active:
            raise ClaudexError('Resolve the active task before changing the approved plan; record new input as a plan note')
        version = old['plan_version'] + 1
        db.execute('UPDATE projects SET plan=?,plan_version=? WHERE path=?',
                   (agreed_plan.strip(), version, project))
        db.execute('INSERT INTO plan_revisions VALUES(?,?,?,?,?)',
                   (project, version, agreed_plan.strip(), source.strip(), time.time()))
    return {'project_path': project, 'plan_version': version}


def get_project_context(project_path):
    project = git_root(project_path)
    with database() as db:
        binding = _row(db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone())
        if not binding:
            return {}
        binding['plan_revisions'] = [_row(row) for row in db.execute(
            'SELECT version,plan,source,created_at FROM plan_revisions WHERE project=? ORDER BY version', (project,))]
        binding['plan_notes'] = [_row(row) for row in db.execute(
            'SELECT id,note,source,created_at FROM plan_notes WHERE project=? ORDER BY id', (project,))]
        return binding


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
    if len({item.strip() for item in criteria}) != len(criteria):
        raise ClaudexError('Acceptance criteria must be unique')
    if int(phase) < 1:
        raise ClaudexError('Phase must be positive')
    code = ''.join(c if c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' else '-'
                   for c in (project_code or Path(project).name).upper()).strip('-')[:8]
    if not code:
        raise ClaudexError('Project code needs letters or numbers')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        binding = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not binding:
            raise ClaudexError('Configure roles and agreed plan first')
        active = db.execute("SELECT 1 FROM tasks WHERE project=? AND status NOT IN ('PASSED','CANCELLED')", (project,)).fetchone()
        if active:
            raise ClaudexError('Finish the active task before creating another')
        for _ in range(32):
            task_id = f'{code}-PHASE-{phase}-{secrets.token_hex(2).upper()}'
            if not db.execute('SELECT 1 FROM tasks WHERE id=?', (task_id,)).fetchone():
                break
        else:
            raise ClaudexError('Cannot allocate a short task ID; retry later')
        now = time.time()
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (task_id, project, title.strip(), json.dumps(criteria), binding['plan_version'],
                    'READY', None, None, now, now))
        _event(db, project, task_id, 'CREATED', {'plan_version': binding['plan_version']})
    return {'task_id': task_id, 'status': 'READY', 'plan_version': binding['plan_version']}


def _task(db, project, task_id):
    row = db.execute('SELECT * FROM tasks WHERE project=? AND id=?', (project, task_id)).fetchone()
    if not row:
        raise ClaudexError('Task not found in this project')
    return row


def _event(db, project, task_id, kind, payload):
    db.execute('INSERT INTO task_events(project,task_id,kind,payload,created_at) VALUES(?,?,?,?,?)',
               (project, task_id, kind, json.dumps(payload), time.time()))


def claim_task(project_path, task_id, role, agent, client_id=None):
    project = git_root(project_path)
    client_id = client_id or agent
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        binding = db.execute('SELECT * FROM projects WHERE path=?', (project,)).fetchone()
        if not binding or role not in ('worker', 'reviewer') or agent != binding[role]:
            raise ClaudexError('Agent is not assigned to this role')
        task = _task(db, project, task_id)
        expected = 'READY' if role == 'worker' else 'READY_FOR_REVIEW'
        target = 'IN_PROGRESS' if role == 'worker' else 'IN_REVIEW'
        now = time.time()
        if task['status'] == target:
            lease = db.execute('SELECT * FROM leases WHERE task_id=?', (task_id,)).fetchone()
            if lease and lease['role'] == role and lease['client_id'] == client_id and lease['expires_at'] and lease['expires_at'] > now:
                return _claim_result(task, lease['token'], target)
            if lease and lease['expires_at'] and lease['expires_at'] > now:
                raise ClaudexError('Task has an active lease held by another session')
            _event(db, project, task_id, 'LEASE_RECOVERED', {'role': role})
        elif task['status'] != expected:
            raise ClaudexError(f'Task is {task["status"]}, expected {expected}')
        token = secrets.token_urlsafe(24)
        db.execute('UPDATE tasks SET status=?, updated_at=? WHERE id=?', (target, now, task_id))
        db.execute('INSERT OR REPLACE INTO leases(task_id,role,token,client_id,expires_at,heartbeat_at) VALUES(?,?,?,?,?,?)',
                   (task_id, role, token, client_id, now + LEASE_SECONDS, now))
        _event(db, project, task_id, 'CLAIMED', {'role': role})
        return _claim_result(task, token, target)


def _claim_result(task, token, status):
    prior_review = json.loads(task['review']) if task['review'] else None
    return {'task_id': task['id'], 'lease_token': token, 'status': status,
            'title': task['title'], 'criteria': json.loads(task['criteria']),
            'plan_version': task['plan_version'],
            'repair_instruction': prior_review.get('repair_instruction') if prior_review and prior_review['verdict'] == 'FAIL' else None}


def _lease(db, task_id, role, token):
    row = db.execute('SELECT * FROM leases WHERE task_id=?', (task_id,)).fetchone()
    if not row or row['role'] != role or not secrets.compare_digest(row['token'], token) or not row['expires_at'] or row['expires_at'] <= time.time():
        raise ClaudexError('Valid role lease required')


def heartbeat_task(project_path, task_id, role, lease_token):
    project = git_root(project_path)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        if task['status'] != ('IN_PROGRESS' if role == 'worker' else 'IN_REVIEW'):
            raise ClaudexError('Task is not active for this role')
        _lease(db, task_id, role, lease_token)
        now = time.time()
        db.execute('UPDATE leases SET heartbeat_at=?,expires_at=? WHERE task_id=?',
                   (now, now + LEASE_SECONDS, task_id))
    return {'task_id': task_id, 'lease_expires_at': now + LEASE_SECONDS}


def _media_manifest(project, paths):
    manifest = []
    root = Path(project)
    for value in paths:
        path = Path(value)
        resolved = (root / path).resolve() if not path.is_absolute() else path.resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise ClaudexError('Report media must be an existing file inside the project')
        mime = mimetypes.guess_type(resolved.name)[0]
        if mime not in ('image/png', 'image/jpeg', 'image/webp', 'video/mp4', 'video/webm'):
            raise ClaudexError('Supported report media: PNG, JPEG, WebP, MP4 or WebM')
        if resolved.stat().st_size > (16 if mime.startswith('image/') else 256) * 1024 * 1024:
            raise ClaudexError('Report media exceeds the size limit')
        digest = _file_digest(resolved)
        manifest.append({'media_id': digest[:12], 'path': str(resolved.relative_to(root)),
                         'mime': mime, 'sha256': digest})
    return manifest


def _file_digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(chunk)
    return hasher.hexdigest()


def submit_report(project_path, task_id, lease_token, summary, checks, blocker='', media_paths=None):
    project = git_root(project_path)
    if not summary.strip():
        raise ClaudexError('Worker summary required')
    media = _media_manifest(project, media_paths or [])
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        _lease(db, task_id, 'worker', lease_token)
        if task['status'] != 'IN_PROGRESS':
            raise ClaudexError('Worker task is not in progress')
        report = {'summary': summary, 'checks': checks, 'blocker': blocker, 'media': media}
        db.execute('UPDATE tasks SET status=?,worker_report=?,updated_at=? WHERE id=?',
                   ('READY_FOR_REVIEW', json.dumps(report), time.time(), task_id))
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
        _event(db, project, task_id, 'WORKER_REPORTED', report)
    return {'task_id': task_id, 'status': 'READY_FOR_REVIEW', 'blocker': bool(blocker)}


def report_preflight(project_path, task_id, lease_token):
    project = git_root(project_path)
    with database() as db:
        task = _task(db, project, task_id)
        _lease(db, task_id, 'reviewer', lease_token)
        if task['status'] != 'IN_REVIEW':
            raise ClaudexError('Task is not in review')
        media = json.loads(task['worker_report']).get('media', [])
        lease_digest = _digest(lease_token)
        fetched = {row['media_id'] for row in db.execute(
            'SELECT media_id FROM review_fetches WHERE task_id=? AND lease_digest=?', (task_id, lease_digest))}
    return {'task_id': task_id, 'media': [dict(item, fetched=item['media_id'] in fetched) for item in media],
            'ready_for_pass': all(item['media_id'] in fetched for item in media if item['mime'].startswith('image/'))}


def get_report_image(project_path, task_id, lease_token, media_id):
    project = git_root(project_path)
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        _lease(db, task_id, 'reviewer', lease_token)
        if task['status'] != 'IN_REVIEW':
            raise ClaudexError('Task is not in review')
        media = next((item for item in json.loads(task['worker_report']).get('media', [])
                      if item['media_id'] == media_id), None)
        if not media or not media['mime'].startswith('image/'):
            raise ClaudexError('Report image not found')
        path = (Path(project) / media['path']).resolve()
        if not path.is_relative_to(Path(project)) or not path.is_file():
            raise ClaudexError('Report image is missing')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != media['sha256']:
            raise ClaudexError('Report image changed after submission')
        db.execute('INSERT OR IGNORE INTO review_fetches VALUES(?,?,?,?)',
                   (task_id, _digest(lease_token), media_id, time.time()))
    return data, media['mime']


def _render_owner_report(project, task, verdict, report, media):
    if not isinstance(report, dict) or not isinstance(report.get('language'), str) or not report['language'].strip():
        raise ClaudexError('Owner report language is required')
    if any(not isinstance(report.get(key), str) or not report[key].strip() for key in REPORT_FIELDS):
        raise ClaudexError('Complete owner report fields are required')
    labels = REPORT_LABELS.get(report['language'].lower())
    if labels is None:
        custom = report.get('labels')
        if not isinstance(custom, dict) or any(not isinstance(custom.get(key), str) or not custom[key].strip() for key in REPORT_FIELDS):
            raise ClaudexError('Report labels in the owner language are required')
        labels = [custom[key] for key in REPORT_FIELDS]
    lines = [f"# {Path(project).name} — {task['title']}", '', f"**{task['id']} · {verdict}**", '']
    for key, label in zip(REPORT_FIELDS, labels):
        lines.extend([f'## {label}', '', report[key].strip(), ''])
    if media:
        media_labels = {'ms': ('Imej dan video', 'Buka folder bukti'),
                        'id': ('Gambar dan video', 'Buka folder bukti'),
                        'en': ('Images and video', 'Open evidence folder')}
        heading, folder_label = media_labels.get(report['language'].lower(),
                                                 (report.get('media_label'), report.get('folder_label')))
        if not heading or not folder_label:
            raise ClaudexError('Media and folder labels in the owner language are required')
        lines.extend([f'## {heading}', ''])
        for item in media:
            path = (Path(project) / item['path']).as_posix()
            label = item['path'].replace('[', '\\[').replace(']', '\\]')
            if item['mime'].startswith('image/'):
                lines.append(f'![{label}](<{path}>)')
            else:
                lines.append(f'- [{label}](<{path}>)')
        lines.extend(['', f'[{folder_label}](<{Path(project).as_posix()}>)'])
        lines.append('')
    lines.append(f'Powered by ClaudexMcp Version {VERSION}')
    return '\n'.join(lines)


def submit_review(project_path, task_id, lease_token, verdict, evidence, repair_instruction='', owner_report=None,
                  video_inspection=None):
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
        if verdict == 'PASS':
            media = worker_report.get('media', [])
            videos = {item['media_id'] for item in media if item['mime'].startswith('video/')}
            video_inspection = video_inspection or {}
            if videos != set(video_inspection) or any(not isinstance(value, str) or not value.strip()
                                                       for value in video_inspection.values()):
                raise ClaudexError('PASS requires inspection notes for every report video')
            fetched = {row['media_id'] for row in db.execute(
                'SELECT media_id FROM review_fetches WHERE task_id=? AND lease_digest=?',
                (task_id, _digest(lease_token)))}
            if any(item['media_id'] not in fetched for item in media if item['mime'].startswith('image/')):
                raise ClaudexError('Fetch required report images before PASS')
            for item in media:
                path = (Path(project) / item['path']).resolve()
                if not path.is_relative_to(Path(project)) or not path.is_file():
                    raise ClaudexError('Report media is missing before PASS')
                if _file_digest(path) != item['sha256']:
                    raise ClaudexError('Report media changed after submission')
        owner_text = _render_owner_report(project, task, verdict, owner_report, worker_report.get('media', []))
        review = {'verdict': verdict, 'evidence': evidence, 'video_inspection': video_inspection or {},
                  'repair_instruction': repair_instruction,
                  'owner_report': owner_report, 'owner_report_text': owner_text}
        status = 'PASSED' if verdict == 'PASS' else 'READY'
        db.execute('UPDATE tasks SET status=?,review=?,updated_at=? WHERE id=?',
                   (status, json.dumps(review), time.time(), task_id))
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
        db.execute('DELETE FROM review_fetches WHERE task_id=?', (task_id,))
        _event(db, project, task_id, 'REVIEWED', review)
    return {'task_id': task_id, 'status': status, 'verdict': verdict, 'owner_report_text': owner_text}


def request_owner_decision(project_path, task_id, lease_token, question, options, consequences):
    project = git_root(project_path)
    if not question.strip() or len(options) < 2 or not all(isinstance(x, str) and x.strip() for x in options) or not consequences.strip():
        raise ClaudexError('Owner question needs two options and their consequences')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        _lease(db, task_id, 'reviewer', lease_token)
        if task['status'] != 'IN_REVIEW':
            raise ClaudexError('Reviewer must claim the task first')
        now = time.time()
        db.execute('INSERT OR REPLACE INTO owner_decisions VALUES(?,?,?,?,?,?,?)',
                   (task_id, question.strip(), json.dumps(options), consequences.strip(), None, now, None))
        db.execute('UPDATE tasks SET status=?,updated_at=? WHERE id=?', ('NEEDS_HUMAN', now, task_id))
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
        _event(db, project, task_id, 'OWNER_QUESTION', {'question': question.strip(), 'options': options,
                                                         'consequences': consequences.strip()})
    return {'task_id': task_id, 'status': 'NEEDS_HUMAN', 'question': question.strip(),
            'options': options, 'consequences': consequences.strip()}


def answer_owner_decision(project_path, task_id, answer):
    project = git_root(project_path)
    if not answer.strip():
        raise ClaudexError('Owner answer is required')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        if task['status'] != 'NEEDS_HUMAN':
            raise ClaudexError('Task is not waiting for an owner decision')
        db.execute('UPDATE owner_decisions SET answer=?,answered_at=? WHERE task_id=?',
                   (answer.strip(), time.time(), task_id))
        db.execute('UPDATE tasks SET status=?,updated_at=? WHERE id=?',
                   ('READY_FOR_REVIEW', time.time(), task_id))
        _event(db, project, task_id, 'OWNER_ANSWER', {'answer': answer.strip()})
    return {'task_id': task_id, 'status': 'READY_FOR_REVIEW', 'answer': answer.strip(),
            'next_step': 'Reviewer should assess the owner answer against frozen criteria'}


def get_owner_report(project_path, task_id):
    project = git_root(project_path)
    with database() as db:
        task = _task(db, project, task_id)
        decision = db.execute('SELECT question,options,consequences,answer FROM owner_decisions WHERE task_id=?',
                              (task_id,)).fetchone()
        return {'task_id': task_id, 'project': Path(project).name, 'title': task['title'],
                'status': task['status'], 'plan_version': task['plan_version'],
                'criteria': json.loads(task['criteria']),
                'worker_report': json.loads(task['worker_report']) if task['worker_report'] else None,
                'review': json.loads(task['review']) if task['review'] else None,
                'owner_decision': dict(decision, options=json.loads(decision['options'])) if decision else None,
                 'server_version': VERSION,
                 'powered_by': f'Powered by ClaudexMcp Version {VERSION}'}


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
                'server_version': VERSION,
                'powered_by': f'Powered by ClaudexMcp Version {VERSION}'}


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
        opposite = 'worker' if role == 'reviewer' else 'reviewer'
        if agent == binding[opposite]:
            raise ClaudexError('Reviewer and worker must be different agents')
        busy = db.execute("SELECT 1 FROM tasks WHERE project=? AND status IN ('IN_PROGRESS','IN_REVIEW','READY_FOR_REVIEW')",
                          (project,)).fetchone()
        if busy:
            raise ClaudexError('Finish the active worker or review stage before changing roles')
        db.execute(f'UPDATE projects SET {role}=? WHERE path=?', (agent, project))
        db.execute('UPDATE access_keys SET revoked_at=? WHERE project=? AND role=? AND revoked_at IS NULL',
                   (time.time(), project, role))
    return account_status(project)


def remove_linking(project_path, owner_confirmed=False):
    project = git_root(project_path)
    if not owner_confirmed:
        raise ClaudexError('Owner confirmation required to remove linking')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        busy = db.execute("SELECT 1 FROM tasks WHERE project=? AND status NOT IN ('PASSED','CANCELLED')",
                          (project,)).fetchone()
        if busy:
            raise ClaudexError('Finish or delete active tasks before removing linking')
        removed = db.execute('DELETE FROM projects WHERE path=?', (project,)).rowcount
        db.execute('UPDATE access_keys SET revoked_at=? WHERE project=? AND revoked_at IS NULL',
                   (time.time(), project))
    return {'project_path': project, 'removed': bool(removed), 'tasks_preserved': True}


def task_status(project_path, task_id):
    report = get_owner_report(project_path, task_id)
    if report['status'] in ('IN_PROGRESS', 'IN_REVIEW'):
        with database() as db:
            lease = db.execute('SELECT expires_at FROM leases WHERE task_id=?', (task_id,)).fetchone()
        report['lease_expired'] = not lease or not lease['expires_at'] or lease['expires_at'] <= time.time()
    return dict(report, status_label=STATUS_LABELS.get(report['status'], report['status']),
                next_step='Assigned agent should resume this task' if report.get('lease_expired') else next_step_for_status(report['status']))


def next_step_for_status(status):
    return {'READY': 'Coding worker can claim this task',
            'IN_PROGRESS': 'Wait for the worker report',
            'READY_FOR_REVIEW': 'Planner/reviewer should inspect the report',
            'IN_REVIEW': 'Wait for the reviewer decision',
            'NEEDS_HUMAN': 'Owner should answer the reviewer question',
            'PASSED': 'Create the next task or stand by',
            'CANCELLED': 'Revise the plan and create a new phase'}.get(status, 'Inspect task state')


def next_step(project_path):
    project = git_root(project_path)
    account = account_status(project)
    if not account['linked']:
        return {'action': 'configure_agents', 'reason': 'Project is not linked'}
    tasks = list_tasks(project)
    for task in reversed(tasks):
        if task['status'] not in ('PASSED', 'CANCELLED'):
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


def cancel_task(project_path, task_id, reason, owner_confirmed=False):
    """Close an obsolete frozen task while preserving its report and review history."""
    project = git_root(project_path)
    if not owner_confirmed or not reason.strip():
        raise ClaudexError('Owner confirmation and a plan-change reason are required')
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        task = _task(db, project, task_id)
        if task['status'] in ('PASSED', 'CANCELLED'):
            raise ClaudexError('Task is already resolved')
        db.execute('DELETE FROM leases WHERE task_id=?', (task_id,))
        db.execute('DELETE FROM review_fetches WHERE task_id=?', (task_id,))
        db.execute('UPDATE tasks SET status=?,updated_at=? WHERE id=?',
                   ('CANCELLED', time.time(), task_id))
        _event(db, project, task_id, 'CANCELLED', {'reason': reason.strip()})
    return {'task_id': task_id, 'status': 'CANCELLED', 'reason': reason.strip(),
            'history_preserved': True}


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
        db.execute('DELETE FROM review_fetches WHERE task_id=?', (task_id,))
        db.execute('DELETE FROM task_events WHERE project=? AND task_id=?', (project, task_id))
        db.execute('DELETE FROM owner_decisions WHERE task_id=?', (task_id,))
        db.execute('DELETE FROM tasks WHERE id=? AND project=?', (task_id, project))
        _event(db, project, task_id, 'DELETED', {})
    return {'task_id': task_id, 'deleted': True, 'project_files_preserved': True}


def project_folder_status(project_path):
    project = git_root(project_path)
    with database() as db:
        rows = db.execute('SELECT status,COUNT(*) AS count FROM tasks WHERE project=? GROUP BY status',
                          (project,)).fetchall()
    return {'project_path': project, 'git_root': True, 'linked': account_status(project)['linked'],
            'task_counts': {row['status']: row['count'] for row in rows}, 'server_version': VERSION}


def dashboard_snapshot():
    """Owner-facing summary; do not infer that an agent process is alive from a task state."""
    now = time.time()
    with dashboard_database() as db:
        projects = [_row(row) for row in db.execute(
            'SELECT path,reviewer,worker,plan_version FROM projects ORDER BY path')]
        task_rows = [_row(row) for row in db.execute(
            'SELECT t.id,t.project,t.title,t.status,t.plan_version,t.updated_at,l.expires_at,l.heartbeat_at '
            'FROM tasks t JOIN projects p ON p.path=t.project '
            'LEFT JOIN leases l ON l.task_id=t.id ORDER BY t.created_at DESC,t.rowid DESC')]
    totals = {'projects': len(projects), 'coding': 0, 'review': 0, 'completed': 0}
    by_project = {}
    for task in task_rows:
        by_project.setdefault(task['project'], []).append(task)
    items = []
    for project in projects:
        tasks = by_project.get(project['path'], [])
        plan_tasks = [task for task in tasks if task['plan_version'] == project['plan_version']]
        current = next((task for task in plan_tasks if task['status'] not in ('PASSED', 'CANCELLED')),
                       plan_tasks[0] if plan_tasks else None)
        lease_expired = bool(current and current['status'] in ('IN_PROGRESS', 'IN_REVIEW')
                             and (not current['expires_at'] or current['expires_at'] <= now))
        if current and current['status'] == 'IN_PROGRESS' and not lease_expired:
            totals['coding'] += 1
        elif current and current['status'] in ('READY_FOR_REVIEW', 'IN_REVIEW'):
            totals['review'] += 1
        elif current and current['status'] == 'PASSED':
            totals['completed'] += 1
        items.append({'name': Path(project['path']).name, 'path': project['path'],
                      'reviewer': project['reviewer'], 'worker': project['worker'],
                      'plan_version': project['plan_version'], 'folder_exists': Path(project['path']).is_dir(),
                      'task_count': len(tasks), 'task': current['id'] if current else None,
                      'title': current['title'] if current else None,
                      'status': current['status'] if current else 'STANDBY',
                      'status_label': STATUS_LABELS.get(current['status'], current['status']) if current else 'Standby',
                      'next_step': 'Assigned agent should resume this task' if lease_expired else
                                   next_step_for_status(current['status']) if current else 'Ready for a new task',
                      'lease_expired': lease_expired,
                      'last_seen': current['heartbeat_at'] if current else None,
                      'updated_at': current['updated_at'] if current else None})
    return {'version': VERSION, 'updated_at': now, 'totals': totals, 'projects': items,
            'source': {'database': str(DATA / 'queue.sqlite3'), 'linked_projects': len(projects)}}
