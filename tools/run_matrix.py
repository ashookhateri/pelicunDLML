#!/usr/bin/env python
"""Run the complete test suite of pelicunDLML across Python and SciPy versions.

Each cell gets a fresh virtual environment (uv), installs pelicunDLML in it,
pins SciPy, and runs every test (ported pelicun 381, ported DLML 422, numerical
gates). Results go to results/matrix.json and results/matrix.md; nothing is
counted as passed unless pytest reported it.

    python tools/run_matrix.py                 # all cells
    python tools/run_matrix.py 3.14:1.18.1     # one cell
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENVS = ROOT.parent / 'envs' / 'matrix'
OUT = ROOT / 'results'

CELLS = [
    # (python, scipy pin, extra pip args, env vars, label)
    ('3.10', '1.15.3', [], {}, ''),
    ('3.11', '1.15.3', [], {}, ''),
    ('3.11', '1.17.1', [], {}, ''),
    ('3.12', '1.15.3', [], {'PELICUNDLML_MVN_BACKEND': 'legacy'}, 'legacy Fortran MVN'),
    ('3.12', '1.18.1', [], {}, ''),
    ('3.13', '1.15.3', [], {}, ''),
    ('3.13', '1.18.1', [], {}, ''),
    ('3.14', '1.18.1', [], {}, ''),
    # no cp315 wheels for pandas 2.3.3 / numexpr 2.14.2 yet: prebuilt env, see docs/python315.md
    ('3.15', '1.18.1', [], {}, 'deps built from source'),
]


def sh(cmd: list[str], env: dict | None = None, timeout: int = 1800) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env, timeout=timeout, check=False)
    return p.returncode, p.stdout + p.stderr


def run_cell(py: str, scipy: str, extra: list[str], envvars: dict, label: str) -> dict:
    name = f'py{py}-scipy{scipy}' + ('-' + re.sub(r'\W+', '_', label) if label else '')
    venv = ENVS / name
    res = {'python': py, 'scipy': scipy, 'label': label, 'cell': name}
    t0 = time.time()
    prebuilt = ROOT.parent / 'envs' / f'py{py.replace(".", "")}'
    if 'source' in label:
        if not (prebuilt / 'bin' / 'python').exists():
            return res | {'status': 'install failed', 'detail': 'build the env first (docs/python315.md)'}
        venv = prebuilt
        py_exe = str(venv / 'bin' / 'python')
        rc, out = sh(['uv', 'pip', 'install', '-q', '--python', py_exe, '--no-deps', '-e', '.'])
    else:
        rc, out = sh(['uv', 'venv', '-q', '--clear', '-p', py, str(venv)])
        if rc:
            return res | {'status': 'python unavailable', 'detail': out[-600:]}
        py_exe = str(venv / 'bin' / 'python')
        rc, out = sh(['uv', 'pip', 'install', '-q', '--python', py_exe, f'scipy=={scipy}', '-e', '.[test]', *extra])
    if rc:
        return res | {'status': 'install failed', 'detail': out[-1500:], 'seconds': round(time.time() - t0)}
    rc, out = sh([py_exe, '-c', 'import json,pelicundlml.compat as c;print(json.dumps(c.versions()))'])
    res['versions'] = json.loads(out.strip().splitlines()[-1]) if rc == 0 else out[-600:]
    env = os.environ | {'PYTHONDONTWRITEBYTECODE': '1'} | envvars
    rc, out = sh([py_exe, '-m', 'pytest', 'pelicundlml/tests', 'tests', '-q', '-p', 'no:cacheprovider',
                  '-n', '4', '-rfE', '--junitxml', str(OUT / f'{name}.xml')], env=env)
    summary = [l for l in out.splitlines() if re.search(r'\d+ (passed|failed|error)', l)]
    res['summary'] = summary[-1] if summary else out[-400:]
    res['failures'] = [l for l in out.splitlines() if l.startswith(('FAILED', 'ERROR'))]
    # per-suite counts from the junit file
    try:
        import xml.etree.ElementTree as ET
        counts: dict[str, dict[str, int]] = {}
        for tc in ET.parse(OUT / f'{name}.xml').getroot().iter('testcase'):
            cls = tc.get('classname', '')
            suite = ('pelicun' if cls.startswith('pelicundlml.tests') else
                     'dlml' if cls.startswith('tests.dlml') else
                     'numerical' if cls.startswith('tests.numerical') else cls)
            st = ('failed' if tc.find('failure') is not None else 'error' if tc.find('error') is not None
                  else 'skipped' if tc.find('skipped') is not None else 'passed')
            counts.setdefault(suite, {}).setdefault(st, 0)
            counts[suite][st] += 1
        res['suites'] = counts
    except Exception as e:  # noqa: BLE001
        res['suites'] = str(e)
    res['status'] = 'pass' if rc == 0 else 'fail'
    res['seconds'] = round(time.time() - t0)
    return res


def main() -> None:
    OUT.mkdir(exist_ok=True)
    ENVS.mkdir(parents=True, exist_ok=True)
    want = sys.argv[1:]
    cells = [c for c in CELLS if not want or f'{c[0]}:{c[1]}' in want]
    path = OUT / 'matrix.json'
    allres = json.loads(path.read_text()) if path.exists() else {}
    for c in cells:
        r = run_cell(*c)
        allres[r['cell']] = r
        path.write_text(json.dumps(allres, indent=1))
        print(r['cell'], r['status'], r.get('summary', ''), flush=True)


if __name__ == '__main__':
    main()
