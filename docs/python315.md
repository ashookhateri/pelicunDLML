# Python 3.15

Status for 0.1.0rc1: **works when two dependencies are built from source; not
officially supported** until pandas and numexpr publish cp315 wheels.

## What is missing
| Package | Version resolved | cp315 wheel | Needs |
|---|---|---|---|
| numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1 | | yes | -- |
| pandas | 2.3.3 (we cap `pandas<3`) | **no** | C/C++ compiler, `ar`, meson, Cython 3.3 |
| numexpr | 2.14.2 | **no** | C++ compiler |

## Recipe that worked (linux-aarch64, 2026-11-30)
No system compiler was available, so `ziglang` (clang 22 via `zig cc`) was used
through small wrapper scripts named `cc`, `c++`, `ar`, `ranlib`:

    export CC=cc CXX=c++ AR=ar CFLAGS="-g0 -mcpu=generic" CXXFLAGS="-g0 -mcpu=generic"
    uv venv -p 3.15 py315
    uv pip install --python py315/bin/python -C compile-args=-j1 "scipy==1.18.1" "pelicunDLML[test]"

Build time about 6 min (pandas dominates). Result: full suite
**1019 passed, 1 skipped** (same as 3.12-3.14 with SciPy 1.18.1).

## Pitfalls met on the way (each reproduced, each fixed only in the build env)
1. `ERROR: Unknown linker(s): ar` -- meson needs an archiver; provide `ar`.
2. numexpr link: `unsupported linker arg: --fix-cortex-a53-843419` and
   `--exclude-libs` -- CPython's aarch64 LDFLAGS are GNU-ld specific; the zig
   wrapper drops these two flags. With GCC/binutils this does not occur.
3. pandas: compiler killed (exit 137, out of memory) with parallel jobs at -O3 -g
   on an 8 GB machine -- use `-j1` and `-g0`.
4. `import pandas` -> **Illegal instruction**: `zig cc` targets the *native* CPU by
   default and enabled an instruction the virtual CPU does not expose. Fixed with
   `-mcpu=generic`. With GCC the default target is generic and this does not occur.

## What would make it official
- pandas and numexpr wheels for cp315 (or `pandas>=3` support in pelicun upstream,
  which pelicunDLML does not change on its own).
- A 3.15 CI cell is then a one-line addition in `.github/workflows/ci.yml`.
