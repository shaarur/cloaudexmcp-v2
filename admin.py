"""Local first-run setup for the Claudex owner credential."""

import sys
from getpass import getpass

import engine


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'backup':
        try:
            result = engine.backup_database(sys.argv[2])
        except (engine.ClaudexError, OSError) as exc:
            raise SystemExit(str(exc)) from exc
        print(f"Backup saved: {result['backup_path']} (contains credentials; keep it private)")
        raise SystemExit(0)
    if len(sys.argv) == 4 and sys.argv[1] == 'restore':
        try:
            result = engine.restore_database(sys.argv[2], sys.argv[3])
        except (engine.ClaudexError, OSError) as exc:
            raise SystemExit(str(exc)) from exc
        print(f"Restored to new data directory: {result['data_directory']}")
        raise SystemExit(0)
    if len(sys.argv) == 5 and sys.argv[1] == 'pair-client':
        try:
            result = engine.save_client_token(sys.argv[2], sys.argv[3], sys.argv[4],
                                              getpass('Paste client credential: '))
        except engine.ClaudexError as exc:
            raise SystemExit(str(exc)) from exc
        print(f"Paired {result['role']} for {result['project_path']} in {result['credential_file']}")
        raise SystemExit(0)
    if sys.argv[1:] not in (['bootstrap-owner'], ['rotate-owner']):
        raise SystemExit('Usage: python admin.py bootstrap-owner|rotate-owner|backup <new-file>|'
                         'restore <backup-file> <new-data-dir> OR '
                         'python admin.py pair-client <credential-file> <project-path-or-*> <owner|reviewer|worker>')
    try:
        token = engine.bootstrap_owner() if sys.argv[1] == 'bootstrap-owner' else engine.rotate_owner()
    except engine.ClaudexError as exc:
        raise SystemExit(str(exc)) from exc
    print('Claudex owner credential (save it in your MCP client configuration):')
    print(token)
