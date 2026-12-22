"""Offline workspace inventory. Signals are not approval or evidence of passing CI."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess


SKIP = {'.git', '.factory', '.venv', 'venv', 'node_modules', 'vendor', 'target',
        '.next', 'dist', 'coverage', '__pycache__', '.cache', '.tox', '.turbo'}
MANIFESTS = {'package.json', 'pyproject.toml', 'requirements.txt', 'setup.py',
             'go.mod', 'Cargo.toml', 'Gemfile', 'pom.xml', 'build.gradle',
             'build.gradle.kts', 'composer.json', 'Makefile'}
LOCKS = {'package-lock.json': 'npm', 'npm-shrinkwrap.json': 'npm', 'yarn.lock': 'yarn',
         'pnpm-lock.yaml': 'pnpm', 'bun.lock': 'bun', 'bun.lockb': 'bun',
         'uv.lock': 'uv', 'poetry.lock': 'poetry', 'Cargo.lock': 'cargo',
         'go.sum': 'go', 'composer.lock': 'composer', 'Gemfile.lock': 'bundler'}
FRAMEWORKS = {'next', 'react', 'vue', 'svelte', 'nuxt', 'express', 'convex', 'better-auth',
              '@angular/core', 'typescript', 'vite', 'tailwindcss', 'vitest', 'jest',
              'cypress', '@playwright/test', 'eslint', 'prettier'}
PIPELINES = {'.gitlab-ci.yml': 'GitLab CI', 'Jenkinsfile': 'Jenkins',
             '.circleci/config.yml': 'CircleCI', 'azure-pipelines.yml': 'Azure Pipelines',
             'bitbucket-pipelines.yml': 'Bitbucket Pipelines'}
SIGNALS = {
    'restore': r'\b(?:npm ci|(?:npm|yarn|pnpm|bun|pip) install|uv sync)\b',
    'test': r'\b(?:vitest|jest|pytest|unittest|(?:npm|pnpm|yarn|go|cargo|bun) (?:run )?test)\b',
    'typecheck': r'\b(?:tsc|type-?check|mypy|pyright)\b',
    'lint': r'\b(?:lint|eslint|ruff)\b',
    'build': r'\b(?:run build|(?:next|pnpm|yarn|go|cargo|vite) build)\b',
}


def git_state(path):
    # A caller running from a Git hook may be pointing at another repository.
    env = {k: v for k, v in os.environ.items() if k not in
           {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY'}}

    def query(*args):
        try:
            result = subprocess.run(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false',
                                     *args], cwd=path, env=env, capture_output=True, timeout=10)
            if result.returncode == 0:
                return result.stdout.decode('utf-8', 'replace').rstrip('\n')
        except (OSError, subprocess.TimeoutExpired):
            pass
        return None

    if query('rev-parse', '--show-prefix') != '':
        return {'available': False}
    status = query('status', '--porcelain=v1', '-z', '--no-renames')
    remotes = query('remote')
    return {'available': True, 'branch': query('symbolic-ref', '--short', 'HEAD'),
            'head': query('rev-parse', '--verify', 'HEAD'),
            'origin_head': query('symbolic-ref', '--short', 'refs/remotes/origin/HEAD'),
            'remotes': sorted(remotes.splitlines()) if remotes is not None else None,
            'dirty': bool(status) if status is not None else None,
            'changes': sorted(filter(None, status.split('\0'))) if status is not None else None}


def project(path, files, warnings):
    locks = sorted(files & LOCKS.keys())
    scripts, dependencies = set(), set()
    if 'package.json' in files:
        try:
            manifest = json.loads((path / 'package.json').read_text(encoding='utf8'))
            for key in ('scripts', 'dependencies', 'devDependencies', 'peerDependencies'):
                section = manifest.get(key, {})
                if not isinstance(section, dict):
                    raise ValueError
                (scripts if key == 'scripts' else dependencies).update(section)
        except (OSError, ValueError, AttributeError):
            warnings.append('Unreadable or invalid package.json')
    return {'manifests': sorted(files & MANIFESTS), 'lockfiles': locks,
            'package_managers': sorted({LOCKS[f] for f in locks}),
            'scripts': sorted(scripts), 'tooling': sorted(dependencies & FRAMEWORKS)}


def assess_ci(repo, pipelines, warnings):
    # Only look for literal signals; do not interpret workflow YAML or execute scripts.
    signals = {name: [] for name in SIGNALS}
    for path in sorted(pipelines):
        try:
            lines = path.read_text(encoding='utf8').splitlines()
        except (OSError, UnicodeError):
            warnings.append('Unreadable workflow: ' + path.relative_to(repo).as_posix())
            continue
        for name, pattern in SIGNALS.items():
            if any(re.search(pattern, line.split('#', 1)[0]) for line in lines):
                signals[name].append(path.relative_to(repo).as_posix())
    return {'providers': sorted(set(pipelines.values())),
            'workflows': sorted(p.relative_to(repo).as_posix() for p in pipelines),
            'literal_signals': {key: paths for key, paths in signals.items() if paths},
            'missing_signals': sorted(key for key, paths in signals.items() if not paths),
            'execution': 'unknown', 'protections': 'unknown'}


def discover(root: Path):
    """Inventory repositories and loose projects relative to root; never follow directory links."""
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    reports, pipelines, owners = {}, {}, {}
    instructions = {'AGENTS.md', 'CLAUDE.md', 'CONTEXT.md', 'copilot-instructions.md'}
    deployment = {'vercel.json', 'netlify.toml', 'fly.toml'}
    markers = MANIFESTS | LOCKS.keys() | instructions | deployment | {Path(p).name for p in PIPELINES}
    warnings = []

    def unreadable(error):
        warnings.append('Cannot scan: ' + Path(error.filename).relative_to(root).as_posix())

    for directory, dirs, names in os.walk(root, onerror=unreadable):
        path = Path(directory)
        boundary = '.git' in dirs or '.git' in names
        dirs[:] = sorted(name for name in dirs if name not in SKIP and not (path / name).is_symlink())
        if boundary or path == root:
            reports[path] = {'path': path.relative_to(root).as_posix(),
                             'git': git_state(path) if boundary else None,
                             'projects': [], 'instructions': [], 'deployment': [], 'warnings': []}
            pipelines[path] = {}
        repo = path if path in reports else owners[path.parent]
        owners[path] = repo
        report = reports[repo]
        relative = path.relative_to(repo)
        files = set(names)
        if relative.as_posix() != '.github/workflows':
            files.intersection_update(markers)
        files = {name for name in files if not (path / name).is_symlink() and (path / name).is_file()}
        if files & (MANIFESTS | LOCKS.keys()):
            issues = []
            details = project(path, files, issues)
            report['projects'].append({'path': relative.as_posix(), **details})
            report['warnings'].extend(f'{relative}: {issue}' for issue in issues)
        for name in sorted(files & instructions):
            report['instructions'].append((relative / name).as_posix())
        for name in sorted(files & deployment):
            report['deployment'].append((relative / name).as_posix())
        for name in files:
            filename = (relative / name).as_posix()
            if filename in PIPELINES:
                pipelines[repo][path / name] = PIPELINES[filename]
            elif relative.as_posix() == '.github/workflows' and name.endswith(('.yml', '.yaml')):
                pipelines[repo][path / name] = 'GitHub Actions'

    for repo, report in reports.items():
        report['ci'] = assess_ci(repo, pipelines[repo], report['warnings'])
    workspace = reports.pop(root) if root in reports and reports[root]['git'] is None else None
    return {'repositories': [reports[p] for p in sorted(reports)], 'workspace': workspace,
            'tools': {tool: bool(shutil.which(tool)) for tool in ('git', 'gh', 'node', 'npm', 'python3')},
            'warnings': sorted(warnings)}
