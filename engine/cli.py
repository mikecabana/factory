import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
if sys.version_info < (3, 10):
    sys.exit('factory needs Python 3.10 or newer')
from engine import ARGS, execute  # noqa: E402  (needs jsonschema; bin/factory probes for it)
import workspace  # noqa: E402
from discovery import discover  # noqa: E402

USAGE = '''Usage: factory [--workspace PATH] COMMAND [ARGS]

  guide [NAME | --list]   print the operating contract, or a named guide
  version                 print the installed version
  init [PRESET]           set up this project: supervised (default), github or local
  dashboard [PORT]        serve a read-only progress page on this machine until stopped

Workspace commands: ''' + ' '.join(name for name in ARGS if name != 'init') + '''
Details: factory guide REFERENCE'''


def restore_environment():
    # When uv supplies the interpreter, project checks must still see the caller's environment.
    path = os.environ.pop('FACTORY_CALLER_PATH', None)
    venv = os.environ.pop('FACTORY_CALLER_VENV', None)
    if path is not None:
        os.environ['PATH'] = path
        os.environ.pop('VIRTUAL_ENV', None)
        if venv:
            os.environ['VIRTUAL_ENV'] = venv


def find(explicit):
    if explicit is None:
        return workspace.locate(Path.cwd())
    root = Path(explicit).resolve(strict=True)
    return workspace.canonical_home(root / '.factory') if (root / workspace.CONFIG).is_file() else None


def main(argv):
    explicit = None
    if argv[:1] == ['--workspace']:
        workspace.require(len(argv) > 1, '--workspace needs a path')
        explicit, argv = argv[1], argv[2:]
    command, *args = argv or ['help']
    if command in ('help', '--help', '-h'):
        print(USAGE)
        return 0
    if command in ('version', '--version'):
        print(workspace.VERSION)
        return 0
    home = find(explicit)
    start = Path(explicit) if explicit else Path.cwd()
    if command == 'guide':
        workspace.require(len(args) <= 1, 'use guide [NAME | --list]')
        name = args[0] if args else 'FACTORY'
        print('\n'.join(sorted(workspace.guides(home))) if name == '--list' else workspace.guide(home, name).rstrip('\n'))
        return 0
    if command == 'init' and (args or not home):
        workspace.require(len(args) <= 1, 'use init [PRESET]')
        workspace.require(not home, f'already initialized at {home}; the owner edits config.yaml')
        home, args = workspace.create(start, args[0] if args else 'supervised'), []
    if command == 'dashboard':
        workspace.require(home, 'no factory workspace here; run: factory init')
        workspace.require(len(args) <= 1 and all(x.isdecimal() and int(x) < 65536 for x in args), 'use dashboard [PORT]')
        import dashboard
        dashboard.serve(home, int(args[0]) if args else 0)
        return 0
    if command == 'discover' and not home:
        workspace.require(not args, 'discover takes no arguments')
        result = discover(workspace.primary_root(start.resolve(strict=True)) or start)
    else:
        workspace.require(command in ARGS, 'unknown command; run: factory help')
        workspace.require(home, 'no factory workspace here; run: factory init')
        result = execute(home, command, *args)
    print(json.dumps(result, sort_keys=True))
    if command == 'check' and result['exit']:
        return 1
    if command == 'gates' and any(v != 'passed' for group in result.values()
                                  if group.get('status') != 'not_applicable' for v in group.values()):
        return 1
    return 0


if __name__ == '__main__':
    restore_environment()
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        sys.exit(2)
