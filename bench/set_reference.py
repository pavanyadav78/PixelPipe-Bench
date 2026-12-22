# PixelPipe Bench - make the reference from the median of several runs, not from one run.
# blender -b --factory-startup -P bench/set_reference.py -- results\a.json results\b.json ...
import sys, os, json, statistics
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
files = sys.argv[sys.argv.index('--') + 1:]
runs = [json.load(open(f)) for f in files]
raw = {}
for i, t in enumerate(runs[0]['tests']):
    v = [r['tests'][i]['value'] for r in runs if r['tests'][i]['value']]
    raw[t['key']] = statistics.median(v) if v else None
json.dump({'raw': raw, 'system': runs[0]['system'], 'from_runs': [os.path.basename(f) for f in files]}, open(os.path.join(ROOT, 'reference', 'ref_results.json'), 'w'), indent=1)
print('[PixelPipe] Reference set from the median of', len(runs), 'runs:', raw)
