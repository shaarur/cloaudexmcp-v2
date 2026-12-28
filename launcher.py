"""Prepare a v2-only runtime and start the bundled local MCP server."""

import hashlib
import os
import subprocess
import sys
import venv
from contextlib import contextmanager
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BASE = Path(os.environ.get('CLAUDEX_V2_DATA') or
            Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.local' / 'share') / 'ClaudexMCP' / 'v2')


@contextmanager
def install_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        if stream.seek(0, 2) == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def runtime():
    digest = hashlib.sha256((ROOT / 'requirements.txt').read_bytes()).hexdigest()[:12]
    folder = BASE / 'runtime' / f'py{sys.version_info.major}{sys.version_info.minor}-{digest}'
    exe = folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    return folder, exe


def main():
    if sys.version_info < (3, 10):
        raise RuntimeError('Python 3.10 or newer is required')
    folder, exe = runtime()
    if '--doctor' in sys.argv:
        from engine import VERSION
        ready = exe.is_file() and (folder / 'ready').is_file()
        print(f'plugin={ROOT} version={VERSION} data={BASE} runtime={folder} ready={ready}')
        if not ready:
            print('Prepare before connecting the MCP client: python launcher.py --prepare')
        return
    with install_lock(BASE / 'runtime' / 'install.lock'):
        if not (folder / 'ready').is_file():
            folder.mkdir(parents=True, exist_ok=True)
            venv.EnvBuilder(with_pip=True).create(folder)
            log_file = folder / 'install.log'
            with log_file.open('ab') as log:
                result = subprocess.run([str(exe), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')],
                                        stdout=log, stderr=log, timeout=300)
            if result.returncode:
                raise RuntimeError(f'Cannot install MCP dependency; see {log_file}')
            with log_file.open('ab') as log:
                probe = subprocess.run([str(exe), '-c', 'import mcp, starlette, uvicorn'],
                                       stdout=log, stderr=log, timeout=30)
            if probe.returncode:
                raise RuntimeError(f'MCP runtime import failed; see {log_file}')
            (folder / 'ready').write_text('ok', encoding='ascii')
    if '--prepare' in sys.argv:
        print(str(exe))
        return
    os.environ['CLAUDEX_V2_DATA'] = str(BASE)
    if '--port' in sys.argv:
        position = sys.argv.index('--port')
        os.environ['CLAUDEX_V2_PORT'] = str(int(sys.argv[position + 1]))
    mode = ['--http'] if '--http' in sys.argv else []
    command = [str(exe), '-X', 'utf8', str(ROOT / 'server.py'), *mode]
    if os.name == 'nt':
        raise SystemExit(subprocess.call(command, env=os.environ.copy()))
    os.execv(str(exe), command)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Claudex v2 startup failed: {exc}', file=sys.stderr)
        raise SystemExit(1)
