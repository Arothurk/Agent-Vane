"""Capture deterministic screenshots of the Token Dial HTML prototype.

Usage:
    python tools/capture_prototype.py

Requires Chrome/Edge. Writes PNGs to evidence/prototype/ (overwrites by URL).
No external network requests are made; the prototype runs from file://.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "prototype" / "index.html"
OUT = ROOT / "evidence" / "prototype"
OUT.mkdir(parents=True, exist_ok=True)

CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]
CHROME = next((c for c in CANDIDATES if c and Path(c).exists()), None)
if not CHROME:
    sys.exit("Chrome/Edge not found; set CHROME_PATH")

BASE = HTML.as_uri()
PROFILE = Path(r"C:\Windows\Temp\opencode\chrome-token-dial-capture")
PROFILE.mkdir(parents=True, exist_ok=True)

# name, query, window-size
CASES = [
    ("01_normal_main_zh.png", "state=normal&screen=main&lang=zh", "1440,900"),
    ("02_crit95_main_zh.png", "state=crit95&screen=main&lang=zh", "1440,900"),
    ("03_over_main_zh.png", "state=over&screen=main&lang=zh", "1440,900"),
    ("04_warn80_main_zh.png", "state=warn80&screen=main&lang=zh", "1440,900"),
    ("05_pace_main_en.png", "state=pace&screen=main&lang=en", "1440,900"),
    ("06_stale_main_zh.png", "state=stale&screen=main&lang=zh", "1440,900"),
    ("07_offline_main_en.png", "state=offline&screen=main&lang=en", "1440,900"),
    ("08_unpaired_main_zh.png", "state=unpaired&screen=main&lang=zh", "1440,900"),
    ("09_demo_main_en.png", "state=demo&screen=main&lang=en", "1440,900"),
    ("10_pulse_normal_zh.png", "state=normal&screen=pulse&lang=zh", "1440,900"),
    ("11_ledger_over_zh.png", "state=over&screen=ledger&lang=zh", "1440,900"),
    ("12_deck_normal_zh.png", "state=normal&screen=deck&lang=zh", "1440,900"),
    ("13_pair_unpaired_zh.png", "state=unpaired&screen=pair&lang=zh", "1440,900"),
    ("14_face_down_normal_zh.png", "state=normal&screen=main&lang=zh&face=down", "1440,900"),
    ("15_layout_1200x800_normal_zh.png", "state=normal&screen=main&lang=zh", "1200,800"),
    ("16_layout_1440x900_normal_zh.png", "state=normal&screen=main&lang=zh", "1440,900"),
]

# Remove only the screenshots previously produced by this script / old evidence pass.
for pattern in ("*.png",):
    for old in OUT.glob(pattern):
        old.unlink()

for name, query, size in CASES:
    url = f"{BASE}?{query}"
    dest = OUT / name
    args = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--no-first-run",
        "--disable-extensions",
        f"--window-size={size}",
        "--virtual-time-budget=1200",
        f"--user-data-dir={PROFILE}",
        "--allow-file-access-from-files",
        f"--screenshot={dest}",
        url,
    ]
    res = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if not dest.exists() or dest.stat().st_size < 10_000:
        sys.stderr.write(res.stderr.decode("utf-8", "replace")[-1200:])
        raise SystemExit(f"capture failed: {name}")
    print(f"{name:42s} {dest.stat().st_size:>8d} bytes")
print(f"Captured {len(CASES)} screenshots into {OUT}")
