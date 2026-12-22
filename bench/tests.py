# PixelPipe Bench - single tests. Run by run.py inside Blender:  blender -b [file.blend] --factory-startup -P tests.py -- <test> <out.json> <params-json>
import bpy, sys, os, json, time, math, random, runpy, statistics, subprocess, threading, platform

ARGS = sys.argv[sys.argv.index('--') + 1:]
TEST, OUT, P = ARGS[0], ARGS[1], json.loads(ARGS[2])
TINY = os.environ.get('BB_TINY') == '1'
WIN = platform.system() == 'Windows'
NOWIN = 0x08000000 if WIN else 0
R = {'test': TEST, 'ok': True}

def save():
    with open(OUT, 'w') as f: json.dump(R, f, indent=1)

def now(): return time.perf_counter()

def res(w, h):
    if TINY: return w // 8 // 2 * 2, h // 8 // 2 * 2
    return w, h

def gpu_setup():
    """Pick the best GPU backend this PC has: OptiX, CUDA, HIP, oneAPI. Returns (backend, [device names])."""
    pr = bpy.context.preferences.addons['cycles'].preferences
    for b in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
        try:
            pr.compute_device_type = b
        except Exception:
            continue
        pr.get_devices()
        devs = [d for d in pr.devices if d.type == b and (not P.get('gpu') or P['gpu'].lower() in d.name.lower())]
        if P.get('gpu') and len(devs) > 1: devs = devs[:1]
        if devs:
            for d in pr.devices: d.use = d in devs
            return b, [d.name for d in devs]
    pr.compute_device_type = 'NONE'
    return 'NONE', []

def peak_mem_mb():
    try:
        if WIN:
            import ctypes
            from ctypes import wintypes
            class PMC(ctypes.Structure):
                _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD), ('PeakWorkingSetSize', ctypes.c_size_t),
                            ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                            ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]
            c = PMC(); c.cb = ctypes.sizeof(PMC); k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = wintypes.HANDLE
            f = ctypes.windll.psapi.GetProcessMemoryInfo; f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
            f(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
            return round(c.PeakWorkingSetSize / 2**20)
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except Exception:
        return None

def save_render(path):
    img = bpy.data.images['Render Result']
    s = bpy.context.scene.render.image_settings
    s.media_type = 'IMAGE'; s.file_format = 'PNG'; s.color_depth = '8'; s.compression = 15
    img.save_render(path)

def eevee_gpu():
    try:
        import gpu
        try: gpu.init()   # background mode: Python's GPU module starts uninitialised
        except Exception: pass
        return f'{gpu.platform.renderer_get()} ({gpu.platform.backend_type_get()})'
    except Exception: return None

def eevee_setup(w, h, samples=8):
    s = bpy.context.scene; r = s.render
    r.engine = 'BLENDER_EEVEE'; s.eevee.taa_render_samples = samples
    s.eevee.use_raytracing = True; s.eevee.ray_tracing_method = 'SCREEN'; s.eevee.ray_tracing_options.resolution_scale = '2'
    r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = 100; r.use_persistent_data = True; r.use_compositing = True
    if 'Overlay' in bpy.data.scenes:
        o = bpy.data.scenes['Overlay'].render; o.resolution_x, o.resolution_y = w, h

def frame(f):
    s = bpy.context.scene; s.frame_set(f)
    if 'Overlay' in bpy.data.scenes: bpy.data.scenes['Overlay'].frame_set(f)

class Telemetry:
    """Samples GPU temperature, clock, power and load once a second (NVIDIA only in v1)."""
    def __init__(self):
        self.rows = []; self.on = True
        self.cmd = ['nvidia-smi', '--query-gpu=temperature.gpu,clocks.gr,power.draw,utilization.gpu', '--format=csv,noheader,nounits']
        threading.Thread(target=self.loop, daemon=True).start()
    def loop(self):
        t0 = now()
        while self.on:
            try:
                o = subprocess.run(self.cmd, capture_output=True, text=True, creationflags=NOWIN, timeout=3).stdout.strip().splitlines()[0]
                self.rows.append([round(now() - t0, 1)] + [float(x) for x in o.split(',')])
            except Exception:
                self.on = False; return
            time.sleep(1)

# ------------------------------------------------------------------ tests
def t_build():
    """CPU: build the whole film scene from scripts (Python, mesh and animation work)."""
    work = P['work']; times = {}
    t = now(); runpy.run_path(os.path.join(work, 'build_post.py'), run_name='__main__'); times['scene'] = now() - t
    t = now(); runpy.run_path(os.path.join(work, 'real.py'), run_name='__main__'); times['look'] = now() - t
    R['build_s'] = round(times['scene'] + times['look'], 3); R['parts'] = {k: round(v, 3) for k, v in times.items()}
    R['objects'] = len(bpy.data.objects); R['peak_mem_mb'] = peak_mem_mb()

def t_cycles():
    """CPU or GPU: Cycles path tracing of one fixed frame, same samples and seed everywhere."""
    s = bpy.context.scene; r = s.render; cy = s.cycles; dev = P['device']
    if dev == 'GPU':
        b, names = gpu_setup(); R['backend'] = b; R['devices'] = names
        if b == 'NONE': R['ok'] = False; R['error'] = 'no supported GPU for Cycles'; return
        cy.device = 'GPU'
    else:
        R['backend'] = 'CPU'; cy.device = 'CPU'
    r.engine = 'CYCLES'; w, h = res(*P['res']); r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = 100
    cy.samples = P['spp'] if not TINY else 4; cy.use_adaptive_sampling = False; cy.seed = 0; cy.use_animated_seed = False
    cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
    try: cy.denoising_use_gpu = dev == 'GPU'
    except Exception: pass
    r.use_compositing = False; r.use_persistent_data = False; frame(P['frame'])
    # warm-up at low resolution: loads kernels and fills caches, not timed
    r.resolution_percentage = 25; bpy.ops.render.render(); r.resolution_percentage = 100
    ts = []
    for i in range(P['runs']):
        t = now(); bpy.ops.render.render(); ts.append(now() - t)
    R['runs_s'] = [round(x, 3) for x in ts]; R['time_s'] = round(statistics.median(ts), 3)
    save_render(P['png']); R['peak_mem_mb'] = peak_mem_mb()

def t_eevee():
    """GPU: real-time engine frames with ray-traced reflections, glow and text overlay, as used in the film."""
    w, h = res(*P['res']); eevee_setup(w, h); ft = []; first = []; saved = {}
    for start, n in P['segments']:
        frame(start); t = now(); bpy.ops.render.render(); first.append(now() - t)  # warm-up: shader compile, not scored
        if not R.get('eevee_gpu'): R['eevee_gpu'] = eevee_gpu()   # known only once the GPU has rendered
        for f in range(start + 1, start + 1 + n):
            frame(f); t = now(); bpy.ops.render.render(); ft.append(now() - t)
            if P.get('save_dir'): save_render(os.path.join(P['save_dir'], f'f{len(ft):04d}.png'))
            if f in P.get('validate', []): save_render(os.path.join(P['png_dir'], f'eevee_{w}_{f}.png')); saved[f] = 1
    R['frame_s'] = round(sum(ft) / len(ft), 4); R['frames'] = len(ft); R['fps'] = round(len(ft) / sum(ft), 3)
    R['frame_s_max'] = round(max(ft), 4); R['warmup_s'] = round(sum(first), 2); R['peak_mem_mb'] = peak_mem_mb()

def t_encode():
    """CPU: export a 1080p H.264 video from frames, as at the end of every project."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene; r = s.render; fr = sorted(f for f in os.listdir(P['frames']) if f.endswith('.png'))
    w, h = res(1920, 1080); r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = 100; r.fps = 30
    se = s.sequence_editor_create(); col = se.strips if hasattr(se, 'strips') else se.sequences; n = len(fr); pos = 1
    for rep in range(P['reps']):
        st = col.new_image(name=f'r{rep}', filepath=os.path.join(P['frames'], fr[0]), channel=1, frame_start=pos)
        for f in fr[1:]: st.elements.append(f)
        pos += n
    s.frame_start = 1; s.frame_end = pos - 1
    r.image_settings.media_type = 'VIDEO'; f = r.ffmpeg; f.format = 'MPEG4'; f.codec = 'H264'; f.constant_rate_factor = 'HIGH'; f.ffmpeg_preset = 'GOOD'; f.audio_codec = 'NONE'
    r.filepath = os.path.join(P['work'], 'encode_test.mp4')
    t = now(); bpy.ops.render.render(animation=True); R['encode_s'] = round(now() - t, 3); R['frames'] = pos - 1
    R['fps'] = round((pos - 1) / R['encode_s'], 2)

def t_app():
    """Blender itself: open and save the project, scrub the timeline (scene updates), memory."""
    path = P['blend']; tmp = os.path.join(P['work'], 'save_test.blend'); op, sv = [], []
    bpy.ops.wm.open_mainfile(filepath=path)  # warm-up: file now in the disk cache
    for i in range(P['runs']):
        t = now(); bpy.ops.wm.open_mainfile(filepath=path); op.append(now() - t)
        t = now(); bpy.ops.wm.save_as_mainfile(filepath=tmp, copy=True, compress=True); sv.append(now() - t)
    s = bpy.context.scene; a, b = s.frame_start, s.frame_end; n = P['frames'] if not TINY else 30
    sq, jp = [], []; random.seed(3); jumps = [random.randint(a, b) for _ in range(n // 3)]
    for p_ in range(3):
        t = now()
        for f in range(a, a + n): s.frame_set(f)
        sq.append((now() - t) / n)
        t = now()
        for f in jumps: s.frame_set(f)
        jp.append((now() - t) / len(jumps))
    seq = statistics.median(sq); jmp = statistics.median(jp)
    R['open_s'] = round(sum(op), 3); R['save_s'] = round(sum(sv), 3); R['open_runs_s'] = [round(x, 3) for x in op]; R['save_runs_s'] = [round(x, 3) for x in sv]
    R['frame_ms'] = round((seq + jmp) / 2 * 1000, 2); R['frame_seq_ms'] = round(seq * 1000, 2); R['frame_jump_ms'] = round(jmp * 1000, 2)
    R['peak_mem_mb'] = peak_mem_mb()

def t_sustained():
    """Laptops: keep rendering for a few minutes and compare the last minute with the first."""
    s = bpy.context.scene; r = s.render; cy = s.cycles; b, names = gpu_setup(); R['backend'] = b
    if b == 'NONE': R['ok'] = False; R['error'] = 'no supported GPU for Cycles'; return
    r.engine = 'CYCLES'; cy.device = 'GPU'; w, h = res(*P['res']); r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = 100
    cy.samples = P['spp'] if not TINY else 4; cy.use_adaptive_sampling = False; cy.seed = 0; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
    try: cy.denoising_use_gpu = True
    except Exception: pass
    r.use_compositing = False; r.use_persistent_data = True; dur = P['seconds'] if not TINY else 20; win = 30 if not TINY else 5
    tel = Telemetry(); a = P['start']; f = a; t0 = now(); marks = []
    frame(a); bpy.ops.render.render()  # warm-up
    t0 = now()
    while now() - t0 < dur:
        frame(f); bpy.ops.render.render(); marks.append(now() - t0); f = a + (f - a + 1) % P['loop']
    tel.on = False
    wins = []
    for i in range(int(dur // win)):
        k = [m for m in marks if i * win <= m < (i + 1) * win]; wins.append(round(len(k) / win, 3))
    def rate(lo, hi):
        k = [m for m in marks if lo <= m < hi]
        return (len(k) - 1) / (k[-1] - k[0]) if len(k) > 1 else 0
    f1 = rate(0, 60); fl = rate(dur - 60, dur + 99) if dur >= 60 else rate(0, dur + 99)
    R['fps_first_min'] = round(f1, 3); R['fps_last_min'] = round(fl, 3); R['fps_windows'] = wins
    R['throttle_pct'] = round(max(0, (1 - fl / f1) * 100), 1) if f1 else None; R['fps'] = round(fl, 3); R['fpm'] = round(fl * 60, 2)
    if tel.rows:
        col = list(zip(*tel.rows)); R['gpu_temp_max'] = max(col[1]); R['gpu_clock_avg'] = round(sum(col[2]) / len(col[2]))
        R['gpu_clock_last_min'] = round(statistics.mean([r[2] for r in tel.rows if r[0] >= dur - 60] or col[2]))
        R['gpu_power_avg'] = round(sum(col[3]) / len(col[3]), 1); R['telemetry'] = tel.rows[::5]

T = dict(build=t_build, cycles=t_cycles, eevee=t_eevee, encode=t_encode, app=t_app, sustained=t_sustained)
try:
    T[TEST]()
except Exception as e:
    import traceback; R['ok'] = False; R['error'] = repr(e); R['trace'] = traceback.format_exc()[-1500:]
save()
