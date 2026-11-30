#!/usr/bin/env python
"""Reproducible port of the upstream pelicun and DLML sources into pelicundlml.

Run from the repository root:

    python tools/port_upstream.py --pelicun ../upstream/pelicun --dlml ../upstream/DamageAndLossModelLibrary

What it does (and only this; every rule is listed in PORTING.md):

* copies ``pelicun/`` -> ``pelicundlml/`` and ``src/dlml/`` -> ``pelicundlml/dlml/``,
  DLML tests -> ``tests/dlml/``;
* rewrites *import statements and dotted module strings* that name the
  upstream packages so they name pelicundlml instead;
* rewrites the one private SciPy import (``scipy.stats._mvn``) so it comes
  from ``pelicundlml.compat`` -- the only place that knows about SciPy versions;
* records the exact upstream commits in ``UPSTREAM.json``.

No algorithm, constant or numerical statement is edited. Every changed
line is written to ``port_report.txt`` so the diff can be audited.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORE = shutil.ignore_patterns(
    '__pycache__', '*.pyc', '*.egg-info', '.pytest_cache', '0_tmp'
)

# (pattern, replacement, scope) -- scope: 'all' or 'tests'
RULES: list[tuple[str, str]] = [
    # --- imports of the two upstream packages ---------------------------------
    (r'^(\s*)from pelicun(\.|\s)', r'\1from pelicundlml\2'),
    (r'^(\s*)import pelicun\.', r'\1import pelicundlml.'),
    (r"(['\"])-m\1, (['\"])pelicun\2", r"\1-m\1, \2pelicundlml\2"),
    (r'^(\s*)import pelicun$', r'\1import pelicundlml as pelicun'),
    (r'^(\s*)from dlml(\.|\s)', r'\1from pelicundlml.dlml\2'),
    (r'^(\s*)import dlml$', r'\1from pelicundlml import dlml'),
    # --- dotted module names inside strings (mock.patch targets, importlib) ---
    (r"(['\"])pelicun\.(?=[a-z_])", r'\1pelicundlml.'),
    (r"(['\"])dlml\.(?=[a-z_])", r'\1pelicundlml.dlml.'),
    # --- repository-relative paths used by the upstream tests ----------------
    (r"(['\"])pelicun/(tests|examples|settings|resources)/", r'\1pelicundlml/\2/'),
    (r"(['\"])pelicun/(\w+\.py)\1", r'\1pelicundlml/\2\1'),
    # --- the one test that asserts the package directory name ----------------
    (r"^(\s*assert Path\(base\.pelicun_path\)\.name == )'pelicun'$", r"\1'pelicundlml'"),
    # --- package-data lookups -------------------------------------------------
    (r"resources\.files\('dlml'\)", "resources.files('pelicundlml.dlml')"),
    # --- the private SciPy API, served by the compatibility layer ------------
    (r'^from scipy\.stats\._mvn import \(', 'from pelicundlml.compat.mvn import ('),
    (r'^from scipy\.stats\._mvn import ', 'from pelicundlml.compat.mvn import '),
    # --- versions: the vendored DLML has no distribution of its own ----------
    (r"metadata\.version\('simcenter-dlml'\)", "_upstream_dlml_version()"),
]
COMPILED = [(re.compile(p, re.M), r) for p, r in RULES]

# lines that must stay byte-identical even though they match a rule
KEEP = (
    "name = 'pelicun'",
)


# Test adjustments that follow only from the merge (package and path names).
# Each must match exactly once; nothing about what a test checks is relaxed
# except where noted in PORTING.md.
TEST_PATCHES: dict[str, list[tuple[str, str]]] = {
    'tests/dlml/test_data_scripts.py': [
        ("_ALWAYS_ALLOWED = frozenset({'pelicun', ",
         "_ALWAYS_ALLOWED = frozenset({'pelicundlml', "),
    ],
    'tests/dlml/test_pelicun_equivalence.py': [
        ("if importlib.util.find_spec('pelicun') is None:",
         "if importlib.util.find_spec('pelicundlml') is None:"),
    ],
    'tests/dlml/test_cli.py': [  # tests/ moved one level down, to tests/dlml/
        ("    repo_root = Path(__file__).resolve().parents[1]", "    repo_root = Path(__file__).resolve().parents[2]"),
    ],
    'tests/dlml/test_wheel.py': [
        ("_REPO_ROOT = Path(__file__).resolve().parent.parent", "_REPO_ROOT = Path(__file__).resolve().parents[2]"),
        ("_DATA_PREFIX = 'dlml/data/'", "_DATA_PREFIX = 'pelicundlml/dlml/data/'"),
        ("        'dlml/__init__.py',\n        'dlml/api.py',\n        'dlml/vocabulary.py',\n"
         "        'dlml/_catalog.py',\n        'dlml/_tabular.py',\n        'dlml/web/__init__.py',\n"
         "        'dlml/web/app.py',\n",
         "        'pelicundlml/dlml/__init__.py',\n        'pelicundlml/dlml/api.py',\n"
         "        'pelicundlml/dlml/vocabulary.py',\n        'pelicundlml/dlml/_catalog.py',\n"
         "        'pelicundlml/dlml/_tabular.py',\n        'pelicundlml/dlml/web/__init__.py',\n"
         "        'pelicundlml/dlml/web/app.py',\n        'pelicundlml/uq.py',\n"
         "        'pelicundlml/compat/mvn.py',\n"),
        ("        if name.startswith('dlml/web/'):", "        if name.startswith('pelicundlml/dlml/web/'):"),
        ("        if name.startswith('dlml/'):\n            assert name.endswith('.py'), f'non-code file in package: {name!r}'\n",
         "        if name.startswith('pelicundlml/dlml/'):\n            assert name.endswith('.py'), f'non-code file in package: {name!r}'\n"
         "        elif name.startswith('pelicundlml/'):\n"
         "            continue  # the pelicun part (code, settings, test data): pelicun's own tests\n"),
        ("        lowered = name.lower()\n",
         "        # pelicun's resources/dlml_resource_paths.json contains the token 'source_'\n"
         "        lowered = name.lower().replace('dlml_resource_paths.json', '')\n"),
        ("_MAX_WHEEL_MB = 25", "_MAX_WHEEL_MB = 25  # pelicun adds < 1 MB"),
    ],
}


def apply_test_patches(report: list[str]) -> None:
    for rel, patches in TEST_PATCHES.items():
        path = ROOT / rel
        text = path.read_text(encoding='utf-8')
        for old, new in patches:
            n = text.count(old)
            if n != 1:
                msg = f'{rel}: expected one match, found {n}: {old[:60]!r}'
                raise SystemExit(msg)
            text = text.replace(old, new)
            report.append(f'{rel} [test patch]\n  - {old.strip()}\n  + {new.strip()}')
        path.write_text(text, encoding='utf-8')


def git_head(repo: Path) -> dict:
    def g(*a: str) -> str:
        return subprocess.check_output(['git', '-C', str(repo), *a], text=True).strip()

    return {
        'url': g('config', '--get', 'remote.origin.url'),
        'commit': g('rev-parse', 'HEAD'),
        'date': g('log', '-1', '--format=%cI'),
        'describe': g('describe', '--tags', '--always'),
    }


def rewrite(path: Path, report: list[str]) -> None:
    text = path.read_text(encoding='utf-8')
    out_lines = []
    for n, line in enumerate(text.splitlines(keepends=True), 1):
        new = line
        if not any(k in line for k in KEEP):
            for rx, rep in COMPILED:
                new = rx.sub(rep, new)
        if new != line:
            report.append(f'{path.relative_to(ROOT)}:{n}\n  - {line.rstrip()}\n  + {new.rstrip()}')
        out_lines.append(new)
    path.write_text(''.join(out_lines), encoding='utf-8')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--pelicun', type=Path, required=True)
    ap.add_argument('--dlml', type=Path, required=True)
    a = ap.parse_args()

    pkg = ROOT / 'pelicundlml'
    keep = {'compat', '__init__.py', '_version.py', 'api'}      # pelicundlml-owned
    for p in list(pkg.iterdir()) if pkg.exists() else []:
        if p.name not in keep:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    pkg.mkdir(exist_ok=True)

    # pelicun -> pelicundlml (its __init__ is replaced by pelicundlml's own)
    for src in (a.pelicun / 'pelicun').iterdir():
        if src.name in ('__init__.py', '__pycache__'):
            continue
        dst = pkg / src.name
        shutil.copytree(src, dst, ignore=IGNORE) if src.is_dir() else shutil.copy2(src, dst)
    shutil.copy2(a.pelicun / 'pelicun' / '__init__.py', pkg / '_pelicun_init_upstream.py')

    # dlml -> pelicundlml.dlml (library, data and optional web app)
    shutil.copytree(a.dlml / 'src' / 'dlml', pkg / 'dlml', ignore=IGNORE)
    tests = ROOT / 'tests' / 'dlml'
    shutil.rmtree(tests, ignore_errors=True)
    shutil.copytree(a.dlml / 'tests', tests, ignore=IGNORE)

    init = pkg / 'dlml' / '__init__.py'
    init.write_text(init.read_text(encoding='utf-8').replace(
        'from importlib import metadata\n',
        'from importlib import metadata\n\nfrom pelicundlml._version import DLML_UPSTREAM\n\n\n'
        'def _upstream_dlml_version() -> str:\n'
        '    """DLML release the vendored data and code come from."""\n'
        '    return DLML_UPSTREAM\n', 1), encoding='utf-8')

    report: list[str] = []
    for f in sorted([*pkg.rglob('*.py'), *tests.rglob('*.py')]):
        if f.is_relative_to(pkg / 'compat') or f in (pkg / '__init__.py', pkg / '_version.py'):
            continue
        rewrite(f, report)

    apply_test_patches(report)
    # the Streamlit theme file the DLML CLI test compares against
    shutil.copytree(a.dlml / '.streamlit', ROOT / '.streamlit', dirs_exist_ok=True)

    (ROOT / 'UPSTREAM.json').write_text(
        json.dumps({'pelicun': git_head(a.pelicun), 'simcenter-dlml': git_head(a.dlml)}, indent=2) + '\n'
    )
    (ROOT / 'port_report.txt').write_text('\n'.join(report) + '\n', encoding='utf-8')
    print(f'ported; {len(report)} lines rewritten (see port_report.txt)')


if __name__ == '__main__':
    main()
