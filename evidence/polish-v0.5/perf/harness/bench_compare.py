import json
import os
import subprocess
import sys

root = r"C:\Windows\Temp\opencode\a4_perf\build"

def collect(exe, n, tag, extra_args=()):
    vals = {}
    calls = {}
    for i in range(n):
        out = os.path.join(root, f"tmp_{tag}_{i}.json")
        raw = os.path.join(root, f"tmp_{tag}_{i}.bin")
        if tag.startswith("f"):
            cmd = [exe, tag, out, raw, *extra_args]
        else:
            cmd = [exe, out]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        data = json.load(open(out))
        if tag.startswith("f"):
            items = data["scenarios"]
            ms_key = "frame_ms"
        else:
            items = data["benchmarks"]
            ms_key = "ms"
        for k, v in items.items():
            vals.setdefault(k, []).append(v[ms_key])
            calls[k] = v.get("drawpixel_calls", 0)
    return {k: min(v) for k, v in vals.items()}, calls

mode = sys.argv[1] if len(sys.argv) > 1 else "micro"
n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
if mode == "micro":
    b, cb = collect(os.path.join(root, "microbench_baseline.exe"), n, "mb")
    o, co = collect(os.path.join(root, "microbench_opt.exe"), n, "mo")
else:
    b, cb = collect(os.path.join(root, "frame_harness_baseline.exe"), n, "fb")
    o, co = collect(os.path.join(root, "frame_harness_opt.exe"), n, "fo")

print(f"{'case':48s} {'base_ms':>9s} {'opt_ms':>9s} {'speedup':>8s} {'calls':>8s}")
for k in b:
    print(f"{k:48s} {b[k]:9.4f} {o[k]:9.4f} {b[k]/o[k]:7.2f}x {cb.get(k, 0):8d}")
json.dump({"baseline": b, "optimized": o, "calls": cb},
          open(os.path.join(root, f"{mode}_min.json"), "w"), indent=2)
