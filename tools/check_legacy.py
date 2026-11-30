"""Run the ORIGINAL, unmodified pelicun test suite against the legacy name ``pelicun``.

The upstream tests (commit in UPSTREAM.json) are copied into a scratch directory
laid out like the upstream repository, and run with pytest against the installed
``pelicundlml-legacy-pelicun`` shim.  No test is edited.

Expected divergence (by design, documented in docs/compat.md):
  test_base.py::test_run_input_specs -- asserts the install folder is named
  ``pelicun``; with the shim the code and data live in ``pelicundlml``.
Any other failure makes this script exit non-zero.

    python tools/check_legacy.py [--upstream PATH]   (default: clone UPSTREAM.json commit)
"""
from __future__ import annotations

import argparse, json, shutil, subprocess, sys, tempfile
from pathlib import Path

EXPECTED = {'pelicun/tests/basic/test_base.py::test_run_input_specs'}
ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--upstream', type=Path, help='pelicun checkout (default: git clone)')
    ap.add_argument('-n', default='4')
    a = ap.parse_args()
    import pelicun  # the legacy shim must be installed
    shim = Path(pelicun.__file__).parent
    assert 'pelicundlml-legacy' in (shim / '__init__.py').read_text(), 'pelicun is not the legacy shim'
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        up = a.upstream
        if up is None:
            info = json.loads((ROOT / 'UPSTREAM.json').read_text())['pelicun']
            up = tmp / 'src'
            subprocess.run(['git', 'clone', '-q', info['url'], str(up)], check=True)
            subprocess.run(['git', '-C', str(up), 'checkout', '-q', info['commit']], check=True)
        work = tmp / 'run'
        shutil.copytree(up / 'pelicun' / 'tests', work / 'pelicun' / 'tests')
        # tests read repository files such as 'pelicun/base.py'; give them the
        # shim's files (no __init__.py, so the installed shim stays the import target)
        for f in shim.glob('*.py'):
            if f.name != '__init__.py':
                shutil.copy(f, work / 'pelicun' / f.name)
        r = subprocess.run([sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider', '-q',
                            '-n', a.n, '-rfE', 'pelicun/tests'], cwd=work, capture_output=True, text=True)
        out = r.stdout + r.stderr
        print(out[-3000:])
        failed = {l.split()[1] for l in out.splitlines() if l.startswith(('FAILED ', 'ERROR '))}
        unexpected = failed - EXPECTED
        print('legacy check: failed =', sorted(failed), '| unexpected =', sorted(unexpected))
        return 1 if unexpected or 'passed' not in out else 0


if __name__ == '__main__':
    sys.exit(main())
