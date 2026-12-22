# Changelog

## 1.2 preview (2026-12-22)
- First public preview.
- Reference = median of 5 runs, not a single run (`bench/set_reference.py`).
- 2-minute idle wait before testing; Windows power mode recorded and checked.
- Scene build, Cycles CPU and Cycles GPU run 5 times; EEVEE 4K renders 24 frames; timeline test runs 3 passes.
- Sustained test uses Cycles on the GPU and exact frame times.
- Report shows which GPU each test used; `--gpu <name>` picks one GPU for Cycles.
- Memory use now read correctly on Windows.

Known limits: the preview reference comes from a 1.1 series in Balanced power mode; GPU temperature, clock and power are read on NVIDIA only; picture checks have been verified on NVIDIA only.

## 1.1 (2026-12-22)
- Sustained test on GPU ray tracing; open/save repeated 10 times.

## 1.0 (2026-12-22)
- First internal version.
