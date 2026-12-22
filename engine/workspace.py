"""Find, create and version-check project workspaces. The installed package is read-only."""
import json
from pathlib import Path
import re

import delivery
from rules import load, require

PACKAGE = Path(__file__).resolve().parents[1]
FRAMEWORK = PACKAGE / 'framework'
VERSION = load(PACKAGE / 'package.json')['version']
CONFIG = Path('.factory/config.yaml')
IGNORED = ('/runtime/', '/work/')
PRESETS = {
    'supervised': {'mode': 'supervised'},
    'github': {'mode': 'autonomous'},
    'local': {'mode': 'autonomous', 'local_only': True},
}
OPERATORS = {'>=': lambda a, b: a >= b, '<=': lambda a, b: a <= b, '==': lambda a, b: a == b,
             '>': lambda a, b: a > b, '<': lambda a, b: a < b}


def common_dir(repo):
    return Path(delivery.output(repo, 'git', 'rev-parse', '--path-format=absolute', '--git-common-dir')).resolve()


def canonical_home(home):
    # A command run from a linked checkout must not create a second ledger.
    if (home.parent / '.git').is_file():
        primary = common_dir(home.parent).parent / '.factory'
        if (primary / 'config.yaml').is_file():
            return primary
    return home


def primary_root(start):
    """Primary checkout containing start, or None outside Git."""
    top = delivery.git(start, 'rev-parse', '--show-toplevel')
    if not top:
        return None
    if (Path(top) / '.git').is_file():
        common = common_dir(start)
        if common.name == '.git':
            return common.parent
    return Path(top)


def locate(start):
    """Return the nearest workspace's .factory directory, or None."""
    start = Path(start).resolve(strict=True)
    for folder in (start, *start.parents):
        if (folder / CONFIG).is_file():
            return canonical_home(folder / '.factory')
    # Worktrees may live outside the project, or ignore .factory entirely.
    root = primary_root(start)
    return root / '.factory' if root and (root / CONFIG).is_file() else None


def parse(version):
    return tuple(int(part) for part in version.split('.'))


def satisfies(spec, version):
    for clause in spec.split(','):
        match = re.fullmatch(r'\s*(>=|<=|==|>|<)\s*(\d+\.\d+\.\d+)\s*', clause)
        require(match, f'invalid requires clause {clause!r}')
        if not OPERATORS[match[1]](parse(version), parse(match[2])):
            return False
    return True


def supported_range(version):
    # Before 1.0 a minor release may break the workspace; afterwards only a major release may.
    major, minor, _ = parse(version)
    return f'>={version},<{major + 1}.0.0' if major else f'>={version},<0.{minor + 1}.0'


def compatible(config):
    """Reject an unapproved engine before touching the workspace."""
    spec = config.get('requires')
    require(spec is None or (isinstance(spec, str) and satisfies(spec, VERSION)),
            f'this project requires factory {spec}, but {VERSION} is installed. Install a matching release, or '
            'have the owner review CHANGELOG.md and update "requires" in .factory/config.yaml')


def create(start, preset):
    """Add only missing files; return the new .factory directory."""
    require(preset in PRESETS, 'presets: ' + ', '.join(PRESETS))
    start = Path(start).resolve(strict=True)
    root = primary_root(start) or start
    home = root / '.factory'
    require(not (root / CONFIG).exists(), 'already initialized; the owner edits .factory/config.yaml')
    config = {'requires': supported_range(VERSION), **load(FRAMEWORK / 'workspace/config.yaml')}
    choice = PRESETS[preset]
    config['mode'] = choice['mode']
    if choice.get('local_only'):
        branch = delivery.git(root, 'symbolic-ref', '--short', 'HEAD')
        require(branch, 'the local preset needs a Git checkout on its base branch')
        config['delivery'].update(local_only=True, base_branch=branch)
    for source in sorted((FRAMEWORK / 'workspace').rglob('*.md')):
        target = home / source.relative_to(FRAMEWORK / 'workspace')
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text(source.read_text(encoding='utf-8'), encoding='utf-8')
    ignore = home / '.gitignore'
    current = ignore.read_text(encoding='utf-8') if ignore.exists() else ''
    missing = [line for line in IGNORED if line not in current.splitlines()]
    if missing:
        ignore.write_text(current + ('\n' if current and not current.endswith('\n') else '')
                          + '\n'.join(missing) + '\n', encoding='utf-8')
    # Written last: this file marks the workspace as initialized.
    (root / CONFIG).write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    return home


def guides(home=None):
    """Map guide names to files. Project agents and skills are listed under project/."""
    def collect(base, patterns):
        found = {}
        for pattern in patterns:
            for path in base.glob(pattern):
                name = path.relative_to(base)
                name = name.parent if name.name == 'SKILL.md' else name.with_name(name.name.split('.')[0])
                found[name.as_posix()] = path
        return found

    documents = collect(FRAMEWORK, ('*.md', 'agents/**/*.md', 'governance/*.md', 'skills/*/SKILL.md', 'templates/*.md'))
    documents.update(collect(PACKAGE / 'engine', ('schemas/*.json',)))
    if home:
        # The prefix keeps an update that adds a guide from colliding with a project's own.
        local = collect(home, ('agents/**/*.md', 'skills/*/SKILL.md'))
        documents.update({'project/' + name: path for name, path in local.items()})
    return documents


def guide(home, name):
    documents = guides(home)
    key = re.sub(r'(/SKILL)?(\.schema\.json|\.md)$', '', name)
    require(key in documents, f'unknown guide {name!r}; run: factory guide --list')
    return documents[key].read_text(encoding='utf-8')
