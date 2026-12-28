"""Start the HTTP server with usable logs and no Windows console."""

import os
import runpy
import sys
from pathlib import Path


def main():
    data = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'ClaudexMCP' / 'v2'
    data.mkdir(parents=True, exist_ok=True)
    with (data / 'server.log').open('a', encoding='utf-8', buffering=1) as log:
        sys.stdout = log
        sys.stderr = log
        server = Path(__file__).resolve().parents[1] / 'server.py'
        sys.path.insert(0, str(server.parent))
        sys.argv = [str(server), *sys.argv[1:]]
        runpy.run_path(str(server), run_name='__main__')


if __name__ == '__main__':
    main()
