"""Run example e7 with a fixed seed: compare_e7_run.py <pelicun|pelicundlml> <outdir> <seed> <realizations>."""
import sys, shutil, os, tempfile, json, warnings
pkg = sys.argv[1]; out = sys.argv[2]
src = os.environ.get('E7_DIR', 'pelicundlml/tests/dl_calculation/e7')  # inputs of example e7
os.makedirs(out, exist_ok=True)
for f in ('1-AIM.json','response.csv'): shutil.copy(f'{src}/{f}', out)
os.chdir(out)
base = __import__(f'{pkg}.base', fromlist=['Options'])
_i = base.Options.__init__
def _init(self, *a, **k):
    _i(self, *a, **k); self.seed = int(sys.argv[3])
base.Options.__init__ = _init
mod = __import__(f'{pkg}.tools.DL_calculation', fromlist=['run_pelicun'])
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter('always')
    mod.run_pelicun(demand_file='response.csv', config_path='1-AIM.json', output_path=None, coupled_edp=True,
        realizations=int(sys.argv[4]), auto_script_path='', detailed_results=False, output_format=None, custom_model_dir=None)
json.dump([str(x.message).strip() for x in w], open('warnings.json','w'), indent=1)
