"""Run the existing PowerShell watchdog without creating a console window."""

import argparse
import os
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    script = Path(__file__).with_name('watchdog.ps1')
    try:
        completed = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(script), '-Port', str(args.port)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=55)
        result, message = completed.returncode, completed.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        result, message = 1, str(exc)
    if result:
        data = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'ClaudexMCP' / 'v2'
        data.mkdir(parents=True, exist_ok=True)
        with (data / 'watchdog-errors.log').open('a', encoding='utf-8') as log:
            log.write(message[-4000:] + '\n')
    return result


if __name__ == '__main__':
    sys.exit(main())
