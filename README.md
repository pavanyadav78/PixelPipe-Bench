# PixelPipe Bench

**An open, hardware-independent creator benchmark for Blender.**

PixelPipe Bench measures how fast a Windows PC runs a complete 3D content-creation job in [Blender](https://www.blender.org): building a scene from scripts, rendering it with Cycles and EEVEE, compositing, exporting video, and keeping that speed up over several minutes. Every rendered picture is checked against a reference, so a fast result with wrong pixels does not count.

> **Status: 1.2 preview.** Scores work, but the reference is provisional and has only been verified on one PC. Results may shift when the official reference is set. See [CHANGELOG.md](CHANGELOG.md).

PixelPipe Bench is an independent project. It is not made or endorsed by the Blender Foundation. "Blender" is a trademark of the Blender Foundation. For the official Cycles-only benchmark, see [Blender Open Data](https://opendata.blender.org).

## What it tests

| Group | Test | What it shows |
|---|---|---|
| **CPU** | Build the scene from scripts | Python speed and scene updates |
| | Cycles render on the CPU | Raw CPU rendering power |
| | Export 120 frames of 1080p H.264 video | The final export step |
| **GPU** | Cycles render on the GPU | Ray-tracing power (OptiX, CUDA, HIP or oneAPI) |
| | EEVEE frames at 1080p and 4K | Real-time rendering with ray-traced reflections and compositing |
| **App** | Open and save the project, scrub the timeline | How smooth Blender feels to work in |
| **Sustained** | 3 minutes of Cycles on the GPU | Speed after heat builds up, throttling, temperature, clocks and power |

The scene (a motherboard with a CPU, memory, graphics card and more) is built entirely by code each time, so no 3D model files are downloaded and every PC renders exactly the same work.

## Scoring

- The reference PC scores **1000** in every test. A PC twice as fast scores 2000.
- Each group score is the geometric mean of its tests; the **overall score** is the geometric mean of CPU, GPU, App and Sustained.
- Each rendered picture is compared with the reference. PSNR of 30 dB or more passes. A failed check makes the scores invalid.

Reference PC (1.2 preview): AMD Ryzen 7 7840HS, NVIDIA GeForce RTX 4060 Laptop GPU, 16 GB RAM, Windows 11, Blender 5.3.1.

## Requirements

- Windows 10 or 11, 64-bit
- [Blender 5.3](https://www.blender.org/download/), installed in the default folder
- A GPU with Vulkan support for EEVEE; for the Cycles GPU test, an NVIDIA (CUDA/OptiX), AMD (HIP) or Intel Arc (oneAPI) GPU
- 16 GB RAM recommended, about 1 GB free disk space
- Nothing else: the benchmark uses only Blender and its built-in Python

## How to run it

1. Download this repository (**Code > Download ZIP**) and unzip it.
2. Plug in a laptop and set **Settings > System > Power & battery > Power mode** to **Best performance**.
3. Close other apps.
4. Double-click **`run.bat`**.
5. Don't use the PC for about 17 minutes. When it finishes, the report opens in your browser and is saved in `results\`.

### Options

Run from a Command Prompt in the folder:

| Command | What it does |
|---|---|
| `run.bat --gpu 4060` | Use only the GPU whose name contains "4060" for Cycles |
| `run.bat --no-sustained` | Skip the 3-minute sustained test. No overall score is given |
| `set BLENDER=D:\Apps\Blender\blender.exe` | Use Blender installed somewhere else |

EEVEE runs on the GPU Windows assigns to Blender. On PCs with two GPUs, choose it in **Settings > System > Display > Graphics**. The report shows which GPU each test used.

## Getting fair results

- Use the same Blender version as the reference. Scores from different Blender versions are not comparable.
- Plug laptops in and use Best performance mode. The report warns if you don't.
- Run it 3 times and use the middle score.
- Wait a few minutes after starting or waking the PC before running.

## Repository layout

```
run.bat                  one-click launcher
bench/run.py             runs the tests, checks pictures, scores, writes the report
bench/tests.py           the individual tests
bench/set_reference.py   makes a reference from the median of several runs
assets/                  scene-building scripts, timing data and fonts
reference/               reference scores and pictures
results/                 your reports (created when you run it)
```

## Making your own reference

To score against your own PC instead, run the benchmark 5 times, then:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup -P bench\set_reference.py -- results\PixelPipe_A.json results\PixelPipe_B.json ...
```

## Contributing

Results from other PCs are very welcome, especially AMD and Intel GPUs and desktop cards. Open an issue with your `results\PixelPipe_*.json` file.

## Licence

Code: [MIT](LICENSE). Fonts: Poppins, [SIL Open Font License 1.1](assets/OFL.txt).
