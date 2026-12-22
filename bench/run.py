# PixelPipe Bench - runs every test, checks the pictures, scores the PC and writes a report.
# Start it with run.bat, or:  blender -b --factory-startup -P bench/run.py -- [--make-reference] [--no-sustained]
import bpy, sys, os, json, time, shutil, subprocess, tempfile, platform, math, datetime, html

VERSION = '1.2-preview'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.environ.get('BB_BLENDER') or bpy.app.binary_path
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
MAKE_REF = '--make-reference' in ARGS
NO_SUST = '--no-sustained' in ARGS
GPU = ARGS[ARGS.index('--gpu') + 1] if '--gpu' in ARGS else ''   # part of a GPU name, e.g. --gpu 4060
TINY = os.environ.get('BB_TINY') == '1'
WIN = platform.system() == 'Windows'
NOWIN = 0x08000000 if WIN else 0
COOL = 0 if TINY else 15          # seconds of rest between tests, the same on every PC
WORK = os.path.join(tempfile.gettempdir(), 'PixelPipeBench_work')
PNG = os.path.join(WORK, 'check'); FRAMES = os.path.join(WORK, 'frames')
REF = os.path.join(ROOT, 'reference')
REUSE = os.environ.get('BB_REUSE') == '1'   # developers: rebuild the report from the last run's results
SEG = [[2200, 10], [4300, 10], [8000, 10]]

def say(m): print('[PixelPipe] ' + m, flush=True)

def ps(cmd):
    try: return subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True, creationflags=NOWIN, timeout=60).stdout.strip()
    except Exception: return ''

MODES = {'ded574b5-45a0-4f42-8737-46345c09c238': 'Best performance', '961cc777-2547-4f9d-8174-7d86181b8a7a': 'Best power efficiency', '00000000-0000-0000-0000-000000000000': 'Balanced'}
IDLE = 0 if TINY else 120   # quiet wait at the start so Windows background work settles

def sysinfo():
    i = {'benchmark': VERSION, 'blender': bpy.app.version_string, 'date': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'os': platform.platform(), 'tiny': TINY}
    if WIN:
        j = ps("$c=Get-CimInstance Win32_Processor|select -first 1; $g=Get-CimInstance Win32_VideoController|select Name,DriverVersion; "
               "$m=(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory; $b=Get-CimInstance Win32_Battery|select -first 1; "
               "@{cpu=$c.Name.Trim();cores=$c.NumberOfCores;threads=$c.NumberOfLogicalProcessors;gpus=@($g);ram_gb=[math]::Round($m/1GB,1);"
               "battery=$b.BatteryStatus;power_plan=(powercfg /getactivescheme);"
               "mode=(Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Power\\User\\PowerSchemes' -ErrorAction SilentlyContinue).ActiveOverlayAcPowerScheme}|ConvertTo-Json -Depth 3")
        try:
            d = json.loads(j); i.update(cpu=d['cpu'], cores=d['cores'], threads=d['threads'], ram_gb=d['ram_gb'],
                                        gpus=[f"{g['Name']} (driver {g['DriverVersion']})" for g in d['gpus']],
                                        on_battery=d.get('battery') not in (None, 2), power_plan=(d.get('power_plan') or '').split('(')[-1].rstrip(')'),
                                        power_mode=MODES.get((d.get('mode') or '').lower(), 'Balanced' if not d.get('mode') else d.get('mode')))
        except Exception: pass
    else:
        i.update(cpu=platform.processor(), threads=os.cpu_count())
    return i

def run_test(name, test, params, blend=None, label=''):
    out = os.path.join(WORK, f'res_{name}.json')
    if REUSE and os.path.exists(out): return json.load(open(out))
    if os.path.exists(out): os.remove(out)
    params = dict(params, gpu=GPU)
    cmd = [B, '-b'] + ([blend] if blend else []) + ['--factory-startup', '-P', os.path.join(ROOT, 'bench', 'tests.py'), '--', test, out, json.dumps(params)]
    say(f'{label} ...'); t = time.time()
    with open(os.path.join(WORK, f'log_{name}.txt'), 'w') as lg:
        subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT, creationflags=NOWIN, cwd=WORK)
    try: r = json.load(open(out))
    except Exception: r = {'ok': False, 'error': 'test crashed, see ' + os.path.join(WORK, f'log_{name}.txt')}
    say(f"{label}: {'done' if r.get('ok') else 'FAILED - ' + str(r.get('error'))[:200]} ({time.time() - t:.0f}s)")
    if COOL: time.sleep(COOL)
    return r

# metric key, group, label, where to read it, higher is better, unit
METRICS = [
    ('build', 'CPU', 'Build the scene from scripts', ('build', 'build_s'), False, 's'),
    ('cycles_cpu', 'CPU', 'Cycles render on CPU', ('cycles_cpu', 'time_s'), False, 's'),
    ('encode', 'CPU', 'Export 1080p H.264 video', ('encode', 'encode_s'), False, 's'),
    ('cycles_gpu', 'GPU', 'Cycles render on GPU', ('cycles_gpu', 'time_s'), False, 's'),
    ('eevee_1080', 'GPU', 'EEVEE frame, 1080p', ('eevee_1080', 'frame_s'), False, 's'),
    ('eevee_4k', 'GPU', 'EEVEE frame, 4K', ('eevee_4k', 'frame_s'), False, 's'),
    ('open', 'App', 'Open the project 10 times', ('app', 'open_s'), False, 's'),
    ('save', 'App', 'Save the project 10 times', ('app', 'save_s'), False, 's'),
    ('scrub', 'App', 'Timeline frame update', ('app', 'frame_ms'), False, 'ms'),
    ('sustained', 'Sustained', 'Cycles GPU frames, last minute', ('sustained', 'fpm'), True, 'frames/min'),
]
GROUPS = ['CPU', 'GPU', 'App', 'Sustained']

def geomean(v): v = [x for x in v if x]; return math.exp(sum(math.log(x) for x in v) / len(v)) if v else None

def psnr(a_path, b_path):
    try:
        import numpy as np
        A = bpy.data.images.load(a_path); Bm = bpy.data.images.load(b_path)
        if tuple(A.size) != tuple(Bm.size): return None
        a = np.empty(len(A.pixels), 'f4'); b = np.empty(len(Bm.pixels), 'f4'); A.pixels.foreach_get(a); Bm.pixels.foreach_get(b)
        a = a.reshape(-1, 4)[:, :3]; b = b.reshape(-1, 4)[:, :3]; mse = float(((a - b) ** 2).mean())
        bpy.data.images.remove(A); bpy.data.images.remove(Bm)
        return 99.0 if mse == 0 else round(10 * math.log10(1 / mse), 2)
    except Exception:
        return None

def bar(v, mx, col):
    w = 0 if not v or not mx else max(2, min(100, 100 * v / mx))
    return f'<div class="bar"><span style="width:{w:.0f}%;background:{col}"></span></div>'

def report(info, res, rows, groups, overall, checks, path):
    e = html.escape; c = {'CPU': '#3b82f6', 'GPU': '#22c55e', 'App': '#a855f7', 'Sustained': '#f59e0b'}
    cards = ''.join(f'<div class="card"><div class="k">{g}</div><div class="v" style="color:{c[g]}">{round(groups[g]) if groups.get(g) else "-"}</div></div>' for g in GROUPS)
    tr = ''.join(f"<tr><td>{e(r['group'])}</td><td>{e(r['label'])}</td><td>{r['value'] if r['value'] is not None else 'failed'} {r['unit']}</td>"
                 f"<td>{r['ref'] if r['ref'] else '-'}</td><td><b>{round(r['score']) if r['score'] else '-'}</b>{bar(r['score'], 1600, c[r['group']])}</td></tr>" for r in rows)
    ck = ''.join(f"<tr><td>{e(k)}</td><td>{v if v is not None else '-'} dB</td><td class='{s.lower()}'>{s}</td></tr>" for k, (v, s) in checks.items()) or '<tr><td colspan=3>No reference pictures yet</td></tr>'
    su = res.get('sustained', {}); w = su.get('fps_windows') or []; mx = max(w) if w else 1
    svg = ''.join(f'<rect x="{i * 42 + 4}" y="{120 - 110 * v / mx:.1f}" width="34" height="{110 * v / mx:.1f}" fill="#f59e0b"/><text x="{i * 42 + 21}" y="135" font-size="10" text-anchor="middle">{i * 30 + 30}s</text>' for i, v in enumerate(w))
    used = [f"Cycles: {res.get('cycles_gpu', {}).get('backend', '-')} on {', '.join(res.get('cycles_gpu', {}).get('devices', []) or ['-'])}", f"EEVEE: {res.get('eevee_1080', {}).get('eevee_gpu') or '-'}"]
    info = dict(info, gpu_used=used)
    sinfo = ''.join(f'<tr><td>{e(str(k))}</td><td>{e(", ".join(v) if isinstance(v, list) else str(v))}</td></tr>' for k, v in info.items())
    warn = ''
    if info.get('on_battery'): warn += '<p class="warn">The laptop was on battery. Plug it in for a fair score.</p>'
    if info.get('power_mode') not in (None, 'Best performance'): warn += f"<p class='warn'>Windows power mode was {e(info['power_mode'])}. Official scores use Best performance.</p>"
    if any(s == 'FAIL' for v, s in checks.values()): warn += '<p class="warn">A picture check failed: this PC rendered something different from the reference. Scores are not valid.</p>'
    doc = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>PixelPipe Bench {VERSION} result</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#0b1220;color:#e5e7eb;max-width:980px;margin:30px auto;padding:0 20px}}
h1{{margin:0}} .sub{{color:#94a3b8}} .big{{font-size:64px;font-weight:700;margin:10px 0}} .cards{{display:flex;gap:12px;flex-wrap:wrap}}
.card{{background:#111a2e;border-radius:12px;padding:14px 22px;min-width:150px}} .k{{color:#94a3b8;font-size:14px}} .v{{font-size:34px;font-weight:700}}
table{{width:100%;border-collapse:collapse;margin:10px 0 24px}} td,th{{padding:7px 8px;border-bottom:1px solid #1f2a44;text-align:left;font-size:14px}}
.bar{{height:6px;background:#1f2a44;border-radius:3px;margin-top:4px}} .bar span{{display:block;height:6px;border-radius:3px}}
.pass{{color:#22c55e}} .warn{{color:#f59e0b}} .fail{{color:#ef4444}} p.warn{{background:#2a1d08;padding:10px;border-radius:8px}}
svg text{{fill:#94a3b8}}</style></head><body>
<h1>PixelPipe Bench {VERSION}</h1><div class="sub">{e(info.get('cpu', ''))} &middot; {e(', '.join(info.get('gpus', [])))} &middot; Blender {e(info['blender'])} &middot; {e(info['date'])}</div>
{warn}<div class="big">{round(overall) if overall else '-'}</div><div class="sub">Overall score. The reference PC scores 1000 in every group; higher is faster.</div><br>
<div class="cards">{cards}</div>
<h2>Tests</h2><table><tr><th>Group</th><th>Test</th><th>This PC</th><th>Reference</th><th>Score</th></tr>{tr}</table>
<h2>Sustained performance</h2><p>Cycles GPU frames per second in each 30-second window. Throttling: <b>{su.get('throttle_pct', '-')}%</b>
&middot; GPU max temperature: <b>{su.get('gpu_temp_max', '-')}&deg;C</b> &middot; GPU clock, last minute: <b>{su.get('gpu_clock_last_min', '-')} MHz</b> &middot; GPU power: <b>{su.get('gpu_power_avg', '-')} W</b></p>
<svg width="{max(200, len(w) * 42 + 8)}" height="140">{svg}</svg>
<h2>Picture checks</h2><p class="sub">Each picture is compared with the reference. PSNR above 30 dB passes.</p><table><tr><th>Picture</th><th>PSNR</th><th>Result</th></tr>{ck}</table>
<h2>System</h2><table>{sinfo}</table></body></html>'''
    open(path, 'w', encoding='utf-8').write(doc)

def main():
    t_all = time.time()
    if not REUSE:
        if os.path.exists(WORK): shutil.rmtree(WORK, ignore_errors=True)
        shutil.copytree(os.path.join(ROOT, 'assets'), WORK); os.makedirs(PNG); os.makedirs(FRAMES)
    info = sysinfo(); say(f"PixelPipe Bench {VERSION} on {info.get('cpu', '?')} | {', '.join(info.get('gpus', []))}")
    if info.get('on_battery'): say('WARNING: running on battery. Plug in for a fair score.')
    if info.get('power_mode') and info['power_mode'] != 'Best performance': say(f"NOTE: Windows power mode is {info['power_mode']}. Official scores use Best performance.")
    if IDLE: say(f'Waiting {IDLE // 60} minutes for Windows to settle. Please leave the PC alone.'); time.sleep(IDLE)
    blend = os.path.join(WORK, 'POST_Real.blend'); res = {}
    builds = [run_test(f'build{i}', 'build', {'work': WORK}, label=f'1/8 CPU: build the scene ({i + 1}/5)') for i in range(1 if TINY else 5)]
    ok = [b for b in builds if b.get('ok')]
    res['build'] = dict(ok[0], build_s=sorted(b['build_s'] for b in ok)[len(ok) // 2], runs_s=[b['build_s'] for b in ok]) if ok else builds[0]
    if not os.path.exists(blend): say('Scene build failed, cannot continue.'); return
    res['app'] = run_test('app', 'app', {'blend': blend, 'work': WORK, 'runs': 10, 'frames': 300}, label='2/8 Blender: open, save, timeline')
    res['cycles_cpu'] = run_test('cycles_cpu', 'cycles', {'device': 'CPU', 'res': [960, 540], 'spp': 16, 'runs': 5, 'frame': 2205, 'png': os.path.join(PNG, 'cycles_cpu.png')}, blend, '3/8 CPU: Cycles render')
    res['cycles_gpu'] = run_test('cycles_gpu', 'cycles', {'device': 'GPU', 'res': [1920, 1080], 'spp': 64, 'runs': 5, 'frame': 2205, 'png': os.path.join(PNG, 'cycles_gpu.png')}, blend, '4/8 GPU: Cycles render')
    res['eevee_1080'] = run_test('eevee_1080', 'eevee', {'res': [1920, 1080], 'segments': SEG, 'save_dir': FRAMES, 'png_dir': PNG, 'validate': [2205, 4305, 8005]}, blend, '5/8 GPU: EEVEE 1080p frames')
    res['eevee_4k'] = run_test('eevee_4k', 'eevee', {'res': [3840, 2160], 'segments': [[a, 8] for a, n in SEG], 'png_dir': PNG, 'validate': [2203]}, blend, '6/8 GPU: EEVEE 4K frames')
    res['encode'] = run_test('encode', 'encode', {'frames': FRAMES, 'work': WORK, 'reps': 4}, label='7/8 CPU: export video')
    if not NO_SUST:
        res['sustained'] = run_test('sustained', 'sustained', {'start': 2200, 'loop': 300, 'seconds': 180, 'res': [1280, 720], 'spp': 32}, blend, '8/8 Sustained: 3 minutes of GPU ray tracing')

    # picture checks against the reference
    checks = {}; rimg = os.path.join(REF, 'images')
    for f in sorted(os.listdir(PNG)):
        if os.path.exists(os.path.join(rimg, f)) and not MAKE_REF:
            v = psnr(os.path.join(PNG, f), os.path.join(rimg, f)); checks[f] = (v, 'PASS' if v and v >= 30 else 'WARN' if v and v >= 25 else 'FAIL')
    # scores
    raw = {}
    for k, g, lab, (t, key), hi, unit in METRICS:
        r = res.get(t) or {}; raw[k] = r.get(key) if r.get('ok') else None
    refp = os.path.join(REF, 'ref_results.json')
    if MAKE_REF:
        os.makedirs(rimg, exist_ok=True)
        for f in os.listdir(PNG): shutil.copy2(os.path.join(PNG, f), os.path.join(rimg, f))
        json.dump({'raw': raw, 'system': info}, open(refp, 'w'), indent=1); say('Saved this PC as the reference (1000 points).')
    ref = json.load(open(refp))['raw'] if os.path.exists(refp) else {}
    rows = []
    for k, g, lab, (t, key), hi, unit in METRICS:
        v, rv = raw.get(k), ref.get(k); s = (1000 * (v / rv if hi else rv / v)) if v and rv else None
        rows.append(dict(key=k, group=g, label=lab, value=v, ref=rv, score=s, unit=unit))
    groups = {g: geomean([r['score'] for r in rows if r['group'] == g]) for g in GROUPS}
    overall = geomean([groups[g] for g in GROUPS if groups.get(g)]) if all(groups.get(g) for g in GROUPS if not (g == 'Sustained' and NO_SUST)) else None
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M'); os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    base = os.path.join(ROOT, 'results', f'PixelPipe_{stamp}')
    json.dump(dict(system=info, scores=dict(overall=overall, **groups), tests=rows, checks=checks, details=res, minutes=round((time.time() - t_all) / 60, 1)), open(base + '.json', 'w'), indent=1)
    report(info, res, rows, groups, overall, checks, base + '.html')
    say('-' * 50); say(f"OVERALL {round(overall) if overall else '-'}   " + '   '.join(f"{g} {round(groups[g]) if groups.get(g) else '-'}" for g in GROUPS))
    say(f'Took {(time.time() - t_all) / 60:.1f} min. Report: {base}.html')
    if WIN and not TINY and '--no-open' not in ARGS:
        try: os.startfile(base + '.html')
        except Exception: pass

main()
