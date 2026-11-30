"""Validate built distributions OUTSIDE the repository, in fresh virtual environments.

    python tools/check_dist.py dist/

For the wheel and for the sdist separately: create a venv in a temporary
directory, `pip install` the file (plus pytest), and from a directory that is
not the repository
  * import every public module and check versions / entry points,
  * check the DLML data files are inside the installed package,
  * check the repository is NOT on sys.path (the installed copy is tested),
  * run the installed pelicun and DLML test suites.
Also checks the sdist contains tests, licences and docs, and the wheel contains
no tests/numerical, build or cache files.
"""
from __future__ import annotations

import shutil, subprocess, sys, tarfile, tempfile, zipfile, venv, os
from pathlib import Path

PUBLIC = ['pelicundlml', 'pelicundlml.base', 'pelicundlml.uq', 'pelicundlml.file_io',
          'pelicundlml.assessment', 'pelicundlml.auto', 'pelicundlml.cli',
          'pelicundlml.model', 'pelicundlml.model.damage_model', 'pelicundlml.model.loss_model',
          'pelicundlml.model.demand_model', 'pelicundlml.model.asset_model',
          'pelicundlml.tools.DL_calculation', 'pelicundlml.compat', 'pelicundlml.compat.mvn',
          'pelicundlml.dlml', 'pelicundlml.dlml.api', 'pelicundlml.dlml.cli']

PROBE = r'''
import importlib, json, sys, os
from importlib import metadata, resources
mods = %r
for m in mods: importlib.import_module(m)
import pelicundlml, pelicundlml.compat as c
repo = %r
assert not any(os.path.realpath(p).startswith(repo) for p in sys.path if p), 'repository on sys.path'
assert not os.path.realpath(pelicundlml.__file__).startswith(repo), pelicundlml.__file__
eps = {e.name for e in metadata.entry_points(group='console_scripts') if e.value.startswith('pelicundlml')}
assert eps == {'pelicundlml', 'pelicundlml-dlml'}, eps
data = resources.files('pelicundlml.dlml') / 'data'
n = sum(1 for _ in __import__('pathlib').Path(str(data)).rglob('*.csv'))
assert n > 20, n
from pelicundlml.compat.mvn import mvndst
import numpy as np
err, val, inf = mvndst(np.array([-1., -1.]), np.array([1., 1.]), np.array([2, 2]), np.array([0.5]))
assert abs(val - 0.49846) < 1e-3, val
print(json.dumps({'version': pelicundlml.__version__, 'modules': len(mods), 'dlml_csv': n, **c.versions()}))
'''


def check_file(dist: Path, repo: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = Path(tmp) / 'venv'
        venv.create(env, with_pip=True)
        py = str(env / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'))
        run = lambda *a: subprocess.run(a, cwd=tmp, check=True)
        run(py, '-m', 'pip', 'install', '-q', str(dist), 'pytest', 'pytest-xdist', 'pytest-socket', 'glob2')
        run(py, '-c', PROBE % (PUBLIC, repo))
        run(py, '-m', 'pelicundlml', '--help')
        run(py, '-m', 'pelicundlml.dlml.cli', '--help')
        site = subprocess.run([py, '-c', 'import pelicundlml,os;print(os.path.dirname(pelicundlml.__file__))'],
                              cwd=tmp, check=True, capture_output=True, text=True).stdout.strip()
        # upstream tests use repository-relative paths ('pelicundlml/tests/...'),
        # so run them from the folder that holds the INSTALLED package
        subprocess.run([py, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-n', '4',
                        'pelicundlml/tests'], cwd=os.path.dirname(site), check=True)
        if dist.name.endswith('.tar.gz'):
            # numerical reference gates ship in the sdist only: run them against the installed copy
            with tarfile.open(dist) as tf:
                tf.extractall(Path(tmp) / 'src', filter='data')
            root = next((Path(tmp) / 'src').iterdir())
            shutil.copytree(root / 'tests' / 'numerical', Path(tmp) / 'gates' / 'numerical')
            subprocess.run([py, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-n', '4', 'numerical'],
                           cwd=Path(tmp) / 'gates', check=True)
        print(f'OK {dist.name}')


def main() -> int:
    d = Path(sys.argv[1]).resolve()
    repo = os.path.realpath(Path(__file__).resolve().parents[1])
    wheels, sdists = sorted(d.glob('*.whl')), sorted(d.glob('*.tar.gz'))
    assert len(wheels) == 1 and len(sdists) == 1, (wheels, sdists)
    names = zipfile.ZipFile(wheels[0]).namelist()
    bad = [n for n in names if '__pycache__' in n or n.startswith(('tests/', 'build/', 'tools/'))]
    assert not bad, bad[:5]
    assert any(n.endswith('LICENSES/pelicun-BSD-3-Clause.txt') for n in names), 'licences missing in wheel'
    members = tarfile.open(sdists[0]).getnames()
    for need in ('LICENSE', 'README.md', 'CHANGELOG.md', 'PORTING.md', 'UPSTREAM.json',
                 'LICENSES/pelicun-BSD-3-Clause.txt', 'LICENSES/simcenter-dlml-BSD-3-Clause.txt',
                 'tests/numerical', 'tests/dlml'):
        assert any(m.split('/', 1)[-1].startswith(need) for m in members), f'sdist lacks {need}'
    for f in (wheels[0], sdists[0]):
        check_file(f, repo)
    return 0


if __name__ == '__main__':
    sys.exit(main())
