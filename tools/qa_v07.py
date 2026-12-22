#!/usr/bin/env python3
"""Token Dial v0.7 QA harness (real OpenCode LIVE via resident push_service).

Python 3.12 standard library only.  Reuses ``qa_v03.py`` device/Gateway/PNG
helpers, ``qa_v04.py`` step runner and ``qa_v05.py``/``qa_v06.py`` pixel probes
and ABOUT/final flows.  v0.7 adds:

* Version gate: devices with ``app_version < 0.7`` are skipped as
  ``expected-unsupported`` (``--force-v07`` / ``--force`` overrides).
* Real OpenCode LIVE acceptance: starts
  ``python -m av_bridge.push_service --source opencode --interval 4
  --max-ticks N`` as our own subprocess, waits for the first successful tick,
  captures ``live_opencode_t0.png``, keeps the service heartbeating until
  ``t1 - t0 > 16 s`` (past the 15 s device freshness boundary), captures
  ``live_opencode_t1.png``, and verifies BOTH frames from pixels + snapshot
  data:
    - topbar ``LIVE`` signal green, no DEMO cyan;
    - provider label ``OPENCODE`` (measured width range between CODEX and
      CLAUDE CODE);
    - phase matches snapshot ``state``;
    - dial ring sweep matches snapshot hero window (``100 - used_pct``);
    - week bar segments match snapshot weekly window;
    - snapshot provenance: provider=opencode, not a local estimate; real runs
      require official source and reject sample snapshots unless
      ``--allow-sample`` was explicitly passed;
    - frame differs from the DEMO CLAUDE NORMAL baseline.
  If real collection fails (missing credentials / HTTP error / service
  missing) the run records an explicit FAIL/blocked reason with error codes
  (credentials are redacted) and never fabricates a PASS.  ``--allow-sample``
  runs a clearly-labelled sample flow (``sample=true``, ``real=false``).
* Stop fallback: stops only our own push_service PID tree, waits >15 s after
  the service is dead, captures ``after_stop_demo.png`` and verifies DEMO
  cyan topbar + DEMO NORMAL 64% + CLAUDE CODE + baseline match.
* ABOUT EN (optional ZH via ``--about-zh``) and final MAIN EN NORMAL DEMO
  regression via the fixed ``qa_v06`` steps; strict Gateway cleanup reuses
  ``qa_v03.GatewaySession.cleanup`` (release owned device -> kill only our
  Gateway client PID tree -> passive idle wait -> reconcile only if needed).
  No restart, flash or direct serial access is performed.

Outputs go under ``evidence/firmware/v0.7/<tag>/`` (or ``--out``):
``device_matrix.json``, ``analysis.json``, ``summary.md``, ``run.json``,
``environment.json``, ``run.log``, ``logs/`` plus screenshots
``main_normal_en.png``, ``live_opencode_t0.png``, ``live_opencode_t1.png``,
``after_stop_demo.png``, ``about.png`` (``about_zh.png``), ``final_main_en.png``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v03 as q3  # noqa: E402
import qa_v04 as q4  # noqa: E402
import qa_v05 as q5  # noqa: E402
import qa_v06 as q6  # noqa: E402

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
BRIDGE_DIR = TOKEN_DIAL_ROOT / "bridge"
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.7"
DEFAULT_PUSH_SERVICE_SCRIPT = BRIDGE_DIR / "av_bridge" / "push_service.py"
DEFAULT_OPENCODE_LIVE_SCRIPT = BRIDGE_DIR / "av_bridge" / "opencode_live.py"
DEFAULT_SNAPSHOT_CANDIDATES = (
    BRIDGE_DIR / "out" / "snapshot_opencode.json",
)
MOCK_OPENCODE_SNAPSHOT = TOKEN_DIAL_ROOT / "mock" / "snapshot_opencode_normal.json"
V06_QUICK_DEMO_REF = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.6" / "quick" / "main_normal_en.png"
V03_OPENCODE_REF = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.3" / "final" / "device_opencode_normal.png"
V07_FIXTURE_DIR = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.7" / "fixtures"
V07_DEMO_REF = V07_FIXTURE_DIR / "demo_main_en.png"
V07_LIVE_REF = V07_FIXTURE_DIR / "live_opencode_mock.png"
V07_CODEX_REF = V07_FIXTURE_DIR / "live_codex_mock.png"
VERSION = "1.0"

# Timing / acceptance constants.
MIN_VERSION = (0, 7)
FRESHNESS_SECONDS = 15.0
DEFAULT_LIVE_SECONDS = 22.0
DEFAULT_INTERVAL = 4.0
DEFAULT_LIVE_GAP_TARGET = 16.5
DEFAULT_LIVE_GAP_MIN = 16.0
DEFAULT_EXPIRY_WAIT = 16.5
DEFAULT_SERVICE_START_TIMEOUT = 15.0

# Pixel acceptance thresholds (calibrated on v0.3/v0.5/v0.6 device captures).
TOPBAR_ACCENT_MIN = q6.TOPBAR_ACCENT_MIN
TOPBAR_DOMINANCE = q6.TOPBAR_DOMINANCE
OPCODE_PROVIDER_BW_MIN, OPCODE_PROVIDER_BW_MAX = 130, 150  # OPENCODE ~139 px (CLAUDE 126, CODEX 105)
OPCODE_PROVIDER_INK_MIN = 200
OPCODE_PROVIDER_BH_MIN, OPCODE_PROVIDER_BH_MAX = 9, 15
RING_SWEEP_OFFSET = 1.7  # ring_sweep_probe_v07 reads left_pct + ~1.7
RING_SWEEP_TOLERANCE = 3.0
WEEK_SEGMENTS_TOTAL = 10
WEEK_SEGMENT_Y0, WEEK_SEGMENT_Y1 = 419, 430
WEEK_SEGMENT_BRIGHT_MIN = 120
WEEK_SEGMENT_TOLERANCE = 1
LIVE_DIFF_VS_NORMAL_MIN_PIXELS = q6.LIVE_DIFF_VS_NORMAL_MIN_PIXELS
LIVE_DIFF_VS_NORMAL_MIN_RATIO = q6.LIVE_DIFF_VS_NORMAL_MIN_RATIO
NORMAL_GREEN_CONTENT_MIN = 80
PACE_YELLOW_MIN, PACE_YELLOW_MAX = 600, 4000
PACE_GREEN_CONTENT_MAX = 700

# v0.7 sample-fidelity geometry probes (ring center y=230, R=150, W=20;
# white LIVE/DEMO text with a single colored dot; bilingual LEFT row).
RING_CY_V07 = 230.0
RING_RADII_V07 = range(142, 159, 2)
PROVIDER_BOX_V07 = (170, 310, 111, 127)


def ring_sweep_probe_v07(rgb: bytes, width: int = 480, height: int = 480) -> dict[str, Any]:
    if width != 480 or height != 480:
        return {"ok": False, "reason": f"unexpected size {width}x{height}"}
    cx = (width - 1) / 2.0
    present: list[int] = []
    for deg in range(0, 360):
        a = math.radians(deg)
        cnt = 0
        for rad in RING_RADII_V07:
            x = int(round(cx + rad * math.cos(a)))
            y = int(round(RING_CY_V07 + rad * math.sin(a)))
            if not (0 <= x < width and 0 <= y < height):
                continue
            o = (y * width + x) * 3
            r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
            mx = max(r, g, b)
            mn = min(r, g, b)
            if mx > 90 and not (abs(r - g) < 25 and abs(g - b) < 25 and mx < 130):
                cnt += 1
        if cnt >= 4:
            present.append(deg)
    sweep_coords = sorted(t for t in ((d - 120) % 360 for d in present) if t <= 302)
    degrees = len(sweep_coords)
    pct = round(degrees / 3.0, 1)
    gaps = 0
    if sweep_coords:
        if sweep_coords[0] > 4:
            gaps += 1
        for a, b in zip(sweep_coords, sweep_coords[1:]):
            if b - a > 6:
                gaps += 1
    return {
        "ok": bool(sweep_coords),
        "sweep_degrees": degrees,
        "sweep_pct": pct,
        "max_coord": sweep_coords[-1] if sweep_coords else None,
        "gaps": gaps,
    }


def provider_label_probe_v07(rgb: bytes, width: int = 480, height: int = 480) -> dict[str, Any]:
    if width != 480 or height != 480:
        return {"ok": False, "reason": f"unexpected size {width}x{height}"}
    x0, x1, y0, y1 = PROVIDER_BOX_V07
    ink = 0
    minx, maxx, miny, maxy = width, -1, height, -1
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            o = (row + x) * 3
            if max(rgb[o], rgb[o + 1], rgb[o + 2]) > 90:
                ink += 1
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if ink == 0:
        return {"ok": False, "ink": 0, "bw": 0, "bh": 0, "reason": "no provider ink"}
    return {
        "ok": True, "ink": ink, "bw": maxx - minx + 1, "bh": maxy - miny + 1,
        "x0": minx, "x1": maxx, "y0": miny, "y1": maxy,
    }


def classify_phase_v07(f: Mapping[str, Any]) -> str:
    g = int(f.get("green_pixels") or 0)
    y = int(f.get("yellow_pixels") or 0)
    o = int(f.get("orange_pixels") or 0)
    rd = int(f.get("red_pixels") or 0)
    if o >= 800:
        return "crit95"
    if rd >= 1500:
        return "over"
    if y >= 2500:
        return "warn80"
    if y >= 600 and g >= 80:
        return "pace"
    if g >= 120 and y < 600:
        return "normal"
    if g < 500 and y < 400 and o < 400 and rd < 400:
        return "neutral"
    return "other"


_ORIG_LANGUAGE_FROM_MAIN = q5.language_from_main


def language_from_main_v07(f: Mapping[str, Any]) -> dict[str, Any]:
    res = _ORIG_LANGUAGE_FROM_MAIN(dict(f))
    if isinstance(res, Mapping) and res.get("lang") != "unknown":
        return dict(res)
    ml = f.get("main_label") if isinstance(f.get("main_label"), Mapping) else {}
    ink = int(ml.get("ink") or 0)
    bw = int(ml.get("bw") or 0)
    bh = int(ml.get("bh") or 0)
    extra = {"main_label": dict(ml)}
    if ink >= 120 and bw >= 70 and bh >= 12:
        return {"lang": "en", "method": "v07_bilingual_left", **extra}
    if ink >= 30 and 10 <= bw < 70 and bh >= 8:
        return {"lang": "zh", "method": "v07_cjk_left", **extra}
    return dict(res) if isinstance(res, Mapping) else {"lang": "unknown", "method": "v07"}


def classify_screen_v07(features: Mapping[str, Any]) -> str:
    if not features.get("valid_square_480"):
        return "invalid"
    ratio = float(features.get("nonblack_ratio") or 0.0)
    lum = float(features.get("mean_luminance") or 0.0)
    if ratio < 0.004:
        return "sleep"
    if ratio < 0.09 and lum < 35.0:
        return "aod"
    if ratio < 0.06:
        return "dark_other"
    accent = int(features.get("topbar_accent") or (
        int(features.get("cyan_topbar") or 0) + int(features.get("topbar_green") or 0)
    ))
    if accent >= int(q6.TOPBAR_ACCENT_MIN):
        if float(features.get("tabstrip_ratio") or 0.0) >= 0.55:
            return "detail"
        if q6.is_about_geometry(dict(features)):
            return "about"
        clusters = features.get("bar_clusters") or []
        if len(clusters) == 6 and features.get("selected_row") is not None:
            return "hub"
        if (
            2 <= len(clusters) <= 4
            and q5._page_count_like(features.get("page_count") or {})
            and features.get("selected_row") is not None
        ):
            return "subpage"
        ring_ratio = float(features.get("ring_ratio") or 0.0)
        # qa_v05 ring_ratio samples the old ring geometry; with the v0.7 ring
        # shifted to cy=230 the OVER/crit frames read ~0.37, still clearly a
        # dial main screen (ABOUT/hub/subpage are matched by geometry above).
        if ring_ratio >= 0.30 and ratio < 0.34:
            return "main"
        if ratio < 0.30 and ring_ratio >= 0.25:
            return "main"
        if int((features.get("title") or {}).get("ink") or 0) >= 60:
            return "about"
        return "unknown_ui"
    return "dark_other"


# Route in-process QA helpers through the v0.7 visual probes.
q5.classify_phase = classify_phase_v07
q5.language_from_main = language_from_main_v07
# v0.7 main screen keeps only the ring-cap green glow (~360 px) instead of
# green percentage/pill text (~900+ px in v0.3-v0.6).
q5.NORMAL_GREEN_MIN = 120
q6.classify_screen_v06 = classify_screen_v07
q6.ring_sweep_probe = ring_sweep_probe_v07
q6.provider_label_probe = provider_label_probe_v07

VALID_STATES = ("normal", "pace", "warn80", "crit95", "over", "stale", "offline")
STATE_TO_PHASE_CLASS = {
    "normal": "normal",
    "pace": "pace",
    "warn80": "warn80",
    "crit95": "crit95",
    "over": "over",
    "stale": "neutral",
    "offline": "neutral",
}

REQUIRED_SCREENSHOTS_V07 = [
    "main_normal_en.png",
    "live_opencode_t0.png",
    "live_opencode_t1.png",
    "after_stop_demo.png",
    "about.png",
    "final_main_en.png",
]
REQUIRED_SCREENSHOTS_V07_SKIP_EXPIRY = [
    "main_normal_en.png",
    "live_opencode_t0.png",
    "live_opencode_t1.png",
    "about.png",
    "final_main_en.png",
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _first_present(rec: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in rec and rec[key] is not None:
            return rec[key]
    return None


def _first_number(rec: Mapping[str, Any], keys: tuple[str, ...]) -> float | None:
    value = _first_present(rec, keys)
    if _is_number(value):
        return float(value)
    return None


def _parse_iso_unix(value: Any) -> int | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


_SECRET_KEY_RE = re.compile(
    r"(?i)(authorization|set-cookie|cookie|token|api[_-]?key|secret|password|passwd|session[_-]?id)"
)
_SECRET_PAIR_RE = re.compile(
    r"(?i)\b(authorization|set-cookie|cookie|token|api[_-]?key|secret|password|passwd)"
    r"(\s*[:=]\s*)([^\s,;\"']+)"
)
_BEARER_RE = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-~+/=]+")
_LONG_TOKEN_RE = re.compile(r"\b[A-Za-z0-9_\-]{40,}\b")


def redact_text(text: Any, limit: int = 400) -> str:
    """Redact credential-like substrings and truncate log excerpts."""
    if text is None:
        return ""
    out = str(text)
    out = _BEARER_RE.sub(lambda m: f"{m.group(1)} <redacted>", out)
    out = _SECRET_PAIR_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}<redacted>", out)
    out = _LONG_TOKEN_RE.sub("<redacted>", out)
    out = " ".join(out.split())
    if len(out) > limit:
        out = out[: limit - 3] + "..."
    return out


def _is_secret_key(key: Any) -> bool:
    return bool(_SECRET_KEY_RE.search(str(key)))


# ---------------------------------------------------------------------------
# Snapshot summaries + provenance
# ---------------------------------------------------------------------------


def _window_left_pct(window: Mapping[str, Any] | None) -> int | None:
    if not isinstance(window, Mapping):
        return None
    raw_left = window.get("left_pct")
    if _is_number(raw_left):
        return max(0, min(100, int(round(float(raw_left)))))
    used = window.get("used_pct")
    if _is_number(used):
        return max(0, min(100, int(round(100.0 - float(used)))))
    return None


def summarize_snapshot(snapshot: Mapping[str, Any] | None) -> dict[str, Any]:
    """Extract a safe, credential-free summary of a schema-v2 snapshot."""
    if not isinstance(snapshot, Mapping):
        return {"complete": False}
    windows_raw = snapshot.get("windows")
    windows = [w for w in windows_raw if isinstance(w, Mapping)] if isinstance(windows_raw, list) else []
    master_id = snapshot.get("master_window_id")
    master: Mapping[str, Any] | None = None
    for w in windows:
        if isinstance(master_id, str) and w.get("id") == master_id:
            master = w
            break
    if master is None:
        for w in windows:
            if w.get("role") == "primary":
                master = w
                break
    if master is None and windows:
        master = windows[0]
    weekly: Mapping[str, Any] | None = None
    for w in windows:
        if w.get("role") == "weekly":
            weekly = w
            break
    if weekly is None:
        for w in windows:
            if w.get("id") == "seven_day":
                weekly = w
                break
    pace = snapshot.get("pace") if isinstance(snapshot.get("pace"), Mapping) else {}
    hero_left = _window_left_pct(master)
    weekly_left = _window_left_pct(weekly)
    observed_at = snapshot.get("observed_at")
    raw_source = snapshot.get("raw_source")
    raw_lower = str(raw_source or "").lower()
    summary: dict[str, Any] = {
        "provider": snapshot.get("provider"),
        "state": snapshot.get("state"),
        "agent_label": snapshot.get("agent_label"),
        "source": snapshot.get("source"),
        "raw_source": raw_source,
        "demo": snapshot.get("demo"),
        "sample": bool(
            snapshot.get("demo") is True
            or snapshot.get("source") == "demo"
            or "demo" in raw_lower
            or "fixture" in raw_lower
        ),
        "sequence": snapshot.get("sequence"),
        "snapshot_id": snapshot.get("snapshot_id"),
        "source_id": snapshot.get("source_id"),
        "observed_at": observed_at if isinstance(observed_at, str) else None,
        "observed_unix": _parse_iso_unix(observed_at),
        "expires_at": snapshot.get("expires_at"),
        "master_window_id": master_id if isinstance(master_id, str) else (master.get("id") if master else None),
        "hero_left_pct": hero_left,
        "hero_used_pct": (
            int(round(float(master["used_pct"]))) if master and _is_number(master.get("used_pct")) else None
        ),
        "hero_label": master.get("label") if master else None,
        "weekly_left_pct": weekly_left,
        "weekly_used_pct": (
            int(round(float(weekly["used_pct"]))) if weekly and _is_number(weekly.get("used_pct")) else None
        ),
        "weekly_label": weekly.get("label") if weekly else None,
        "eta_minutes": int(round(float(pace["eta_minutes"]))) if _is_number(pace.get("eta_minutes")) else None,
        "pace_status": pace.get("status"),
        "overage_pct": snapshot.get("overage_pct"),
        "windows": [
            {
                "id": w.get("id"),
                "role": w.get("role"),
                "label": w.get("label"),
                "used_pct": w.get("used_pct"),
                "left_pct": _window_left_pct(w),
                "resets_at": w.get("resets_at"),
                "source": w.get("source"),
            }
            for w in windows
        ],
    }
    summary["complete"] = bool(
        summary.get("provider") and summary.get("state") and summary.get("hero_left_pct") is not None
    )
    return summary


def load_snapshot_summary(path: Path) -> dict[str, Any] | None:
    if not isinstance(path, Path) or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, Mapping):
        return None
    return summarize_snapshot(data)


def _raw_source_is_local_estimate(summary: Mapping[str, Any]) -> bool:
    raw = str(summary.get("raw_source") or "").lower()
    return any(token in raw for token in ("local", "stats", "estimate"))


def snapshot_provenance_errors(
    summary: Mapping[str, Any] | None, *, allow_sample: bool = False,
) -> list[str]:
    """Fixed-code provenance checks for an OpenCode official snapshot summary."""
    errors: list[str] = []
    if not isinstance(summary, Mapping) or not summary:
        return ["snapshot_unavailable"]
    if summary.get("provider") != "opencode":
        errors.append("snapshot_provider_not_opencode")
    if summary.get("state") not in VALID_STATES:
        errors.append("snapshot_invalid_state")
    if not _is_number(summary.get("hero_left_pct")):
        errors.append("snapshot_missing_hero")
    if _raw_source_is_local_estimate(summary):
        errors.append("snapshot_local_estimate_forbidden")
    if allow_sample:
        if not summary.get("sample"):
            errors.append("snapshot_sample_not_flagged")
    else:
        source = summary.get("source")
        if source is not None and source != "official":
            errors.append("snapshot_source_not_official")
        if summary.get("demo") is True:
            errors.append("snapshot_marked_demo")
    return errors


def snapshot_summary_from_event_fields(event: Mapping[str, Any]) -> dict[str, Any] | None:
    """Build a snapshot summary from push_service --json tick fields."""
    snap = event.get("snapshot")
    if isinstance(snap, Mapping) and (snap.get("provider") or snap.get("state")):
        out = dict(snap)
        if "complete" not in out:
            out["complete"] = bool(
                out.get("provider") and out.get("state") and _is_number(out.get("hero_left_pct"))
            )
        return out
    if not (event.get("provider") or event.get("state")):
        return None
    hero = _first_number(event, ("hero_left_pct", "hero_left", "hero"))
    week = _first_number(event, ("week_left_pct", "week_left", "week"))
    observed = event.get("observed_at")
    if not isinstance(observed, str):
        obs_unix = event.get("observed_unix")
        if _is_number(obs_unix):
            try:
                observed = datetime.fromtimestamp(int(obs_unix), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except (OverflowError, OSError, ValueError):
                observed = event.get("ts") if isinstance(event.get("ts"), str) else None
        elif isinstance(event.get("ts"), str):
            observed = event.get("ts")
    summary: dict[str, Any] = {
        "provider": event.get("provider"),
        "state": event.get("state"),
        "source": event.get("snapshot_source"),
        "raw_source": event.get("raw_source"),
        "demo": event.get("demo"),
        "sample": bool(event.get("sample")),
        "sequence": event.get("seq", event.get("sequence")),
        "observed_at": observed if isinstance(observed, str) else None,
        "observed_unix": _parse_iso_unix(observed),
        "master_window_id": event.get("master_window_id"),
        "hero_left_pct": int(round(hero)) if hero is not None else None,
        "hero_used_pct": int(round(100.0 - hero)) if hero is not None else None,
        "weekly_left_pct": int(round(week)) if week is not None else None,
        "weekly_used_pct": int(round(100.0 - week)) if week is not None else None,
        "eta_minutes": (
            int(round(float(_first_number(event, ("eta_minutes", "eta")))))
            if _first_number(event, ("eta_minutes", "eta")) is not None
            else None
        ),
        "pace_status": event.get("pace_status"),
        "windows": [],
    }
    summary["complete"] = bool(
        summary.get("provider") and summary.get("state") and summary.get("hero_left_pct") is not None
    )
    return summary


def _snapshot_glob_candidates(bridge_dir: Path) -> list[Path]:
    out_dir = bridge_dir / "out"
    found: list[Path] = []
    if out_dir.is_dir():
        try:
            found = sorted(
                (p for p in out_dir.rglob("snapshot_opencode.json") if p.is_file()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            found = []
    return found


def resolve_snapshot_for_capture(
    runner: Any,
    events: list[dict[str, Any]],
    args: argparse.Namespace,
    *,
    allow_sample: bool,
    bridge_dir: Path | None = None,
) -> dict[str, Any]:
    """Resolve the latest snapshot summary used for device/pixel comparison."""
    bridge = Path(bridge_dir) if bridge_dir is not None else BRIDGE_DIR
    ok_events = [e for e in events if e.get("ok")]
    last = ok_events[-1] if ok_events else (events[-1] if events else None)

    def _finish(summary: dict[str, Any] | None, origin: str, path: Path | str | None) -> dict[str, Any]:
        out = dict(summary) if isinstance(summary, Mapping) else None
        return {
            "summary": out,
            "origin": origin,
            "path": str(path) if path is not None else None,
            "resolved_at": q3.iso_now(),
        }

    if last is not None:
        snap = last.get("snapshot")
        if (
            isinstance(snap, Mapping)
            and snap.get("provider")
            and snap.get("state")
            and _is_number(snap.get("hero_left_pct"))
        ):
            return _finish(dict(snap), "service_event_snapshot", last.get("snapshot_path"))
        sp = last.get("snapshot_path")
        if isinstance(sp, str) and sp:
            summary = load_snapshot_summary(Path(sp))
            if summary is not None and summary.get("complete"):
                return _finish(summary, "event_snapshot_path", sp)

    explicit = getattr(args, "snapshot_json", None)
    if explicit:
        summary = load_snapshot_summary(Path(explicit))
        if summary is not None and summary.get("complete"):
            return _finish(summary, "args_snapshot_json", str(explicit))

    runner_snap = getattr(runner, "snapshot_path", None)
    if isinstance(runner_snap, (str, Path)) and str(runner_snap):
        summary = load_snapshot_summary(Path(runner_snap))
        if summary is not None and summary.get("complete"):
            return _finish(summary, "runner_snapshot_path", str(runner_snap))

    runner_out = getattr(runner, "out_dir", None)
    if isinstance(runner_out, (str, Path)) and str(runner_out):
        summary = load_snapshot_summary(Path(runner_out) / "snapshot_opencode.json")
        if summary is not None and summary.get("complete"):
            return _finish(summary, "service_out_snapshot", str(Path(runner_out) / "snapshot_opencode.json"))

    started_mono = getattr(runner, "started_mono", None)
    start_wall = (
        time.time() - (time.monotonic() - float(started_mono))
        if _is_number(started_mono) else None
    )
    fresh_candidates: list[Path] = []
    stale_candidates: list[Path] = []
    for cand in _snapshot_glob_candidates(bridge):
        if start_wall is not None:
            try:
                fresh = cand.stat().st_mtime >= start_wall - 2.0
            except OSError:
                fresh = False
        else:
            fresh = True
        (fresh_candidates if fresh else stale_candidates).append(cand)
    for cand in fresh_candidates:
        summary = load_snapshot_summary(cand)
        if summary is not None and summary.get("complete"):
            return _finish(summary, "bridge_out_snapshot_fresh", str(cand))

    if last is not None:
        summary = snapshot_summary_from_event_fields(last)
        if summary is not None and summary.get("complete"):
            return _finish(summary, "service_event_fields", last.get("snapshot_path"))

    for cand in stale_candidates:
        summary = load_snapshot_summary(cand)
        if summary is not None and summary.get("complete"):
            return _finish(summary, "bridge_out_snapshot_stale", str(cand))

    if allow_sample:
        summary = load_snapshot_summary(MOCK_OPENCODE_SNAPSHOT)
        if summary is not None:
            summary["sample"] = True
            summary["sample_origin"] = "allow-sample-mock"
            return _finish(summary, "allow_sample_mock", str(MOCK_OPENCODE_SNAPSHOT))

    return _finish(None, "unavailable", None)


# ---------------------------------------------------------------------------
# push_service event sanitization / error extraction
# ---------------------------------------------------------------------------


def _sanitize_rpc(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        return None
    out: dict[str, Any] = {}
    if "ok" in value:
        out["ok"] = bool(value.get("ok"))
    for key in ("error", "returncode", "exit_code", "status", "code"):
        if key in value and value[key] is not None:
            val = value[key]
            out[key] = redact_text(val, 160) if isinstance(val, str) else val
    return out


def sanitize_service_event(record: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only whitelisted, credential-free fields from a service event."""
    if not isinstance(record, Mapping):
        return {"ok": False, "error": "invalid_event"}
    rpc = _sanitize_rpc(record.get("rpc") if isinstance(record.get("rpc"), Mapping) else record.get("send"))
    snapshot = record.get("snapshot")
    snapshot_summary = (
        summarize_snapshot(snapshot) if isinstance(snapshot, Mapping) and snapshot.get("provider") else None
    )
    out: dict[str, Any] = {
        "raw_keys": sorted(str(k) for k in record.keys())[:24],
    }
    for key in (
        "tick", "round", "index", "iteration", "seq", "sequence", "status",
        "elapsed_ms", "timestamp", "ts", "observed_unix", "origin",
        "state_saved", "final",
    ):
        if key in record and record[key] is not None:
            val = record[key]
            out[key] = val if not isinstance(val, str) else redact_text(val, 80)
    if "fallback_error" in record and record.get("fallback_error") is not None:
        out["fallback_error"] = redact_text(record.get("fallback_error"), 160)
    if snapshot_summary is not None:
        out["snapshot"] = snapshot_summary
        out["provider"] = snapshot_summary.get("provider")
        out["state"] = snapshot_summary.get("state")
        out["hero_left_pct"] = snapshot_summary.get("hero_left_pct")
        out["week_left_pct"] = snapshot_summary.get("weekly_left_pct")
        out["eta_minutes"] = snapshot_summary.get("eta_minutes")
        out["observed_at"] = snapshot_summary.get("observed_at")
        out["source"] = snapshot_summary.get("source")
        out["raw_source"] = snapshot_summary.get("raw_source")
        out["snapshot_source"] = snapshot_summary.get("source")
        out["demo"] = snapshot_summary.get("demo")
    else:
        if "provider" in record:
            out["provider"] = record.get("provider")
        if "state" in record:
            out["state"] = record.get("state")
        hero = _first_number(record, ("hero_left_pct", "hero_left", "hero"))
        if hero is not None:
            out["hero_left_pct"] = int(round(hero))
        week = _first_number(record, ("week_left_pct", "week_left", "week"))
        if week is not None:
            out["week_left_pct"] = int(round(week))
        eta = _first_number(record, ("eta_minutes", "eta"))
        if eta is not None:
            out["eta_minutes"] = int(round(eta))
        if isinstance(record.get("observed_at"), str):
            out["observed_at"] = redact_text(record.get("observed_at"), 60)
        for key in ("snapshot_source", "raw_source"):
            if isinstance(record.get(key), str):
                out[key] = redact_text(record.get(key), 80)
        if "demo" in record:
            out["demo"] = record.get("demo")
        out["source"] = record.get("snapshot_source")
    sp = record.get("snapshot_path") or record.get("path")
    if isinstance(sp, str) and sp:
        out["snapshot_path"] = sp
    sample_flag = record.get("sample")
    if sample_flag is None and snapshot_summary is not None:
        sample_flag = bool(snapshot_summary.get("demo") is True or snapshot_summary.get("source") == "demo")
    out["sample"] = bool(sample_flag)
    if "sent" in record:
        out["sent"] = bool(record.get("sent"))
    if rpc is not None:
        out["rpc"] = rpc
        if "rpc_ok" not in out and "ok" in rpc:
            out["rpc_ok"] = rpc["ok"]
        if rpc.get("error"):
            out["rpc_error"] = rpc["error"]
    errors_val = _first_present(record, ("error", "errors", "rpc_error", "code", "error_code", "fallback_error"))
    if errors_val:
        if isinstance(errors_val, (list, tuple)):
            out["errors"] = [redact_text(v, 160) for v in errors_val if v]
        else:
            out["error"] = redact_text(errors_val, 200)
    if "ok" in record:
        ok = bool(record.get("ok"))
    elif isinstance(rpc, Mapping) and "ok" in rpc:
        ok = bool(rpc.get("ok"))
    elif errors_val:
        ok = False
    else:
        ok = bool(out.get("provider") or out.get("state") or "seq" in out or "tick" in out)
    if isinstance(rpc, Mapping) and rpc.get("ok") is False:
        ok = False
    out["ok"] = ok
    return out


def parse_service_events(text: str) -> list[dict[str, Any]]:
    """Parse NDJSON (or a single JSON object/list) service output into events."""
    events: list[dict[str, Any]] = []
    if not text:
        return events
    stripped = text.strip()
    if not stripped:
        return events
    for line in stripped.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, Mapping):
            events.append(sanitize_service_event(parsed))
    if events:
        return events
    try:
        whole = json.loads(stripped)
    except (ValueError, TypeError):
        whole = None
    if isinstance(whole, Mapping):
        events.append(sanitize_service_event(whole))
    elif isinstance(whole, list):
        for item in whole:
            if isinstance(item, Mapping):
                events.append(sanitize_service_event(item))
    return events


_KNOWN_ERROR_CODES = (
    "missing_credentials",
    "invalid_credentials",
    "invalid_auth_file",
    "invalid_cookie_file",
    "missing_auth",
    "no_credentials",
    "auth_missing",
    "http_401",
    "http_403",
    "http_420",
    "http_429",
    "rate_limited",
    "http_error",
    "http_timeout",
    "timeout",
    "network_error",
    "opencode_live_missing",
    "opencode_live_unavailable",
    "opencode_live_timeout",
    "opencode_live_spawn_failed",
    "opencode_live_error",
    "opencode_live_failed",
    "no_official_data",
    "local_estimate_only",
    "snapshot_missing",
    "invalid_snapshot",
    "rpc_failed",
    "rpc_rejected",
    "sequence_rejected",
    "collect_failed",
    "sample_snapshot_without_allow_sample",
    "push_service_missing",
    "push_service_unsupported_cli",
)


def extract_error_codes(
    events: list[dict[str, Any]], log_text: str, start_record: Mapping[str, Any] | None = None,
) -> list[str]:
    """Collect fixed-ish error codes from events / log / start record (redacted)."""
    raw_codes: list[str] = []
    if isinstance(start_record, Mapping) and start_record.get("error"):
        raw_codes.append(str(start_record["error"]))
    for event in events:
        for key in ("error", "errors", "rpc_error", "fallback_error"):
            val = event.get(key)
            if isinstance(val, (list, tuple)):
                raw_codes.extend(str(v) for v in val if v)
            elif val:
                raw_codes.append(str(val))
    lower_log = (log_text or "").lower()
    for code in _KNOWN_ERROR_CODES:
        if code in lower_log:
            raw_codes.append(code)
    for match in re.finditer(r'(?i)["\']?error["\']?\s*[:=]\s*["\']?([a-z0-9_.:-]{3,64})', log_text or ""):
        raw_codes.append(match.group(1))
    cleaned: list[str] = []
    for code in raw_codes:
        safe = redact_text(code, 120).strip()
        if safe and safe not in cleaned:
            cleaned.append(safe)
    # Drop codes that are substrings of a more specific code (e.g. missing_credentials
    # inside opencode_live_failed:missing_credentials).
    filtered = [
        c for c in cleaned
        if not any(other != c and c in other for other in cleaned)
    ]
    return filtered[:8]


# ---------------------------------------------------------------------------
# push_service command construction / process runner
# ---------------------------------------------------------------------------


def _fmt_number(value: float) -> str:
    if abs(float(value) - round(float(value))) < 1e-9:
        return str(int(round(float(value))))
    return f"{float(value):g}"


def build_push_service_command(
    python_exe: str,
    options: list[str],
    *,
    source: str = "opencode",
    interval: float = DEFAULT_INTERVAL,
    max_ticks: int = 6,
    allow_sample: bool = False,
    workspace: Path | None = None,
    rel_project: str | None = None,
    device_id: str | None = None,
    out_dir: Path | None = None,
    json_output: bool = True,
) -> dict[str, Any]:
    """Build the push_service argv using only options reported by --help."""
    opt = set(options or [])
    cmd = [python_exe, "-X", "utf8", "-m", "av_bridge.push_service", "--source", source]
    missing: list[str] = []
    if "--source" not in opt:
        missing.append("--source")
    if "--interval" in opt:
        cmd += ["--interval", _fmt_number(interval)]
    else:
        missing.append("--interval")
    if "--max-ticks" in opt:
        cmd += ["--max-ticks", str(int(max_ticks))]
    else:
        missing.append("--max-ticks")
    allow_included = False
    if allow_sample:
        if "--allow-sample" in opt:
            cmd.append("--allow-sample")
            allow_included = True
    if json_output and "--json" in opt:
        cmd.append("--json")
    if workspace is not None and "--workspace" in opt:
        cmd += ["--workspace", str(workspace)]
    if rel_project and "--project" in opt:
        cmd += ["--project", rel_project]
    if device_id and "--device-id" in opt:
        cmd += ["--device-id", str(device_id)]
    out_included = False
    if out_dir is not None and "--out" in opt:
        cmd += ["--out", str(out_dir)]
        out_included = True
    return {
        "ok": not missing,
        "command": cmd,
        "missing_required": missing,
        "allow_sample_requested": bool(allow_sample),
        "allow_sample_supported": "--allow-sample" in opt,
        "allow_sample_included": allow_included,
        "out_dir_included": out_included,
        "supported_options": sorted(opt),
    }


def terminate_process_tree(
    proc: subprocess.Popen[Any] | None, *, timeout: float = 8.0,
) -> dict[str, Any]:
    """Kill only our own subprocess PID tree (Windows taskkill /T /F)."""
    info: dict[str, Any] = {
        "pid": None, "killed": False, "method": None, "exit_code": None,
    }
    if proc is None:
        info.update(killed=True, method="no_process")
        return info
    info["pid"] = proc.pid
    if proc.poll() is not None:
        info.update(killed=True, method="already-exited", exit_code=proc.returncode)
        return info
    if os.name == "nt":
        try:
            tk = subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=25,
            )
            info["method"] = "taskkill /PID <our-pid> /T /F"
            info["taskkill_exit"] = tk.returncode
            info["taskkill_output"] = q3.excerpt((tk.stdout or "") + " " + (tk.stderr or ""), 300)
        except (OSError, subprocess.TimeoutExpired) as error:
            info["taskkill_error"] = redact_text(error, 200)
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
    info["exit_code"] = proc.poll()
    info["killed"] = proc.poll() is not None
    if not info["method"]:
        info["method"] = "proc.kill"
    return info


class PushServiceRunner:
    """Subprocess wrapper around OC2 ``bridge/av_bridge/push_service.py``."""

    def __init__(
        self, *, python_exe: str, workspace: Path, rel_project: str,
        env: dict[str, str], logger: Any, device_id: str | None = None,
        script: Path | None = None, bridge_dir: Path | None = None,
    ) -> None:
        self.python_exe = python_exe
        self.workspace = Path(workspace)
        self.rel_project = rel_project
        self.env = env
        self.logger = logger
        self.device_id = device_id
        self.script = Path(script) if script is not None else DEFAULT_PUSH_SERVICE_SCRIPT
        self.bridge_dir = Path(bridge_dir) if bridge_dir is not None else BRIDGE_DIR
        self.proc: subprocess.Popen[Any] | None = None
        self.log_path: Path | None = None
        self.command: list[str] | None = None
        self.started_mono: float | None = None
        self.snapshot_path: Path | None = None
        self.out_dir: Path | None = None
        self._options: list[str] | None = None
        self._help_text: str = ""
        self._help_error: str | None = None
        self._stop_record: dict[str, Any] | None = None

    def available(self) -> bool:
        return self.script.is_file()

    def discover_options(self, timeout: float = 20.0) -> list[str]:
        if self._options is not None:
            return self._options
        if not self.available():
            self._options = []
            self._help_error = f"push_service.py missing: {self.script}"
            return self._options
        cmd = [self.python_exe, "-X", "utf8", "-m", "av_bridge.push_service", "--help"]
        try:
            proc = subprocess.run(
                cmd, cwd=str(self.bridge_dir), env=self.env, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
            text = (proc.stdout or "") + "\n" + (proc.stderr or "")
            self._help_text = q3.excerpt(text, 4000)
            self._options = q6.parse_push_options(text)
            if proc.returncode != 0 and not self._options:
                self._help_error = f"--help exit={proc.returncode}: {q3.excerpt(text, 300)}"
        except (OSError, subprocess.TimeoutExpired) as error:
            self._options = []
            self._help_error = f"push_service --help failed: {error}"
        return self._options

    def build_command(
        self, *, source: str = "opencode", interval: float = DEFAULT_INTERVAL,
        max_ticks: int = 6, allow_sample: bool = False, json_output: bool = True,
        out_dir: Path | None = None,
    ) -> dict[str, Any]:
        opts = self.discover_options()
        return build_push_service_command(
            self.python_exe, opts, source=source, interval=interval, max_ticks=max_ticks,
            allow_sample=allow_sample, workspace=self.workspace,
            rel_project=self.rel_project, device_id=self.device_id,
            out_dir=out_dir, json_output=json_output,
        )

    def start(
        self, *, source: str = "opencode", interval: float = DEFAULT_INTERVAL,
        max_ticks: int = 6, allow_sample: bool = False, log_path: Path,
        json_output: bool = True, out_dir: Path | None = None,
    ) -> dict[str, Any]:
        if not self.available():
            return {
                "ok": False,
                "error": "push_service_missing",
                "script": str(self.script),
                "command": None,
                "pid": None,
                "log_path": None,
            }
        built = self.build_command(
            source=source, interval=interval, max_ticks=max_ticks,
            allow_sample=allow_sample, json_output=json_output, out_dir=out_dir,
        )
        if not built["ok"]:
            return {
                "ok": False,
                "error": "push_service_unsupported_cli",
                "missing_required": built["missing_required"],
                "supported_options": built["supported_options"],
                "command": built["command"],
                "pid": None,
                "log_path": None,
                "allow_sample_requested": built["allow_sample_requested"],
                "allow_sample_included": built["allow_sample_included"],
            }
        if allow_sample and not built["allow_sample_included"]:
            return {
                "ok": False,
                "error": "push_service_allow_sample_unsupported",
                "command": built["command"],
                "supported_options": built["supported_options"],
                "pid": None,
                "log_path": None,
                "allow_sample_requested": True,
                "allow_sample_included": False,
            }
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.command = list(built["command"])
        self.log_path = log_path
        self.out_dir = Path(out_dir) if (out_dir is not None and built.get("out_dir_included")) else None
        self.started_mono = time.monotonic()
        self._stop_record = None
        try:
            log_fh = log_path.open("w", encoding="utf-8")
        except OSError as error:
            return {
                "ok": False, "error": "push_service_log_open_failed",
                "detail": redact_text(error, 200), "command": self.command,
                "pid": None, "log_path": str(log_path),
                "allow_sample_requested": built["allow_sample_requested"],
                "allow_sample_included": built["allow_sample_included"],
            }
        try:
            self.proc = subprocess.Popen(
                self.command, cwd=str(self.bridge_dir), env=self.env,
                stdin=subprocess.DEVNULL, stdout=log_fh, stderr=subprocess.STDOUT,
            )
        except OSError as error:
            log_fh.close()
            self.proc = None
            return {
                "ok": False, "error": "push_service_spawn_failed",
                "detail": redact_text(error, 200), "command": self.command,
                "pid": None, "log_path": str(log_path),
                "allow_sample_requested": built["allow_sample_requested"],
                "allow_sample_included": built["allow_sample_included"],
            }
        log_fh.close()
        return {
            "ok": True,
            "error": None,
            "command": self.command,
            "pid": self.proc.pid,
            "log_path": str(log_path),
            "supported_options": built["supported_options"],
            "allow_sample_requested": built["allow_sample_requested"],
            "allow_sample_included": built["allow_sample_included"],
        }

    def poll(self) -> int | None:
        if self.proc is None:
            return None
        return self.proc.poll()

    def is_running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def read_raw_log(self, limit: int = 2000) -> str:
        if self.log_path is None or not self.log_path.is_file():
            return ""
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return redact_text(text[-max(400, int(limit)):], limit)

    def read_events(self) -> list[dict[str, Any]]:
        if self.log_path is None or not self.log_path.is_file():
            return []
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return parse_service_events(text)

    def stop(self, timeout: float = 8.0) -> dict[str, Any]:
        if self._stop_record is not None:
            return self._stop_record
        info = terminate_process_tree(self.proc, timeout=timeout)
        info["stopped"] = bool(info.get("killed"))
        self._stop_record = info
        return info


def cleanup_service_runner(runner: Any) -> dict[str, Any]:
    """Stop our own service runner (idempotent) and normalize the record."""
    if runner is None:
        return {"started_by_us": False, "clean": True, "method": "no_service"}
    try:
        stop = runner.stop() if hasattr(runner, "stop") else {"stopped": True, "method": "noop"}
    except Exception as error:  # noqa: BLE001 - cleanup must not raise
        stop = {"stopped": False, "method": "error", "error": redact_text(error, 200)}
    pid = stop.get("pid") if isinstance(stop, dict) else None
    started = bool(pid is not None or getattr(runner, "started", False) or getattr(runner, "proc", None) is not None)
    if isinstance(stop, dict):
        stop = dict(stop)
        if stop.get("method") == "no_process":
            started = bool(getattr(runner, "started", False))
    clean = bool(isinstance(stop, dict) and stop.get("stopped", stop.get("killed", False)))
    return {
        "started_by_us": started,
        "clean": clean,
        "stop": stop,
    }


# ---------------------------------------------------------------------------
# Pixel probes / evaluators
# ---------------------------------------------------------------------------


def week_fill_probe(
    rgb: bytes, width: int = 480, height: int = 480,
) -> dict[str, Any]:
    """Count lit segments of the 10-segment weekly bar (y=419..429).

    The bar is horizontally centered and the text width can shift it a few
    pixels, so discover the 18px runs instead of assuming fixed x offsets.
    """
    if width != 480 or height != 480 or len(rgb) != width * height * 3:
        return {"ok": False, "reason": f"unexpected size {width}x{height}"}
    col_max: list[int] = []
    for x in range(width):
        peak = 0
        for y in range(WEEK_SEGMENT_Y0, min(height, WEEK_SEGMENT_Y1)):
            o = (y * width + x) * 3
            mx = max(rgb[o], rgb[o + 1], rgb[o + 2])
            if mx > peak:
                peak = mx
        col_max.append(peak)
    runs: list[tuple[int, int]] = []
    x = 0
    while x < width:
        if col_max[x] > 20:
            start = x
            while x < width and col_max[x] > 20:
                x += 1
            runs.append((start, x - 1))
        else:
            x += 1
    # Segment blocks are 18px wide; text glyphs are shorter runs.
    seg_runs = [(a, b) for a, b in runs if 15 <= (b - a + 1) <= 21]
    chosen: list[tuple[int, int]] = []
    for a, b in seg_runs:
        if not chosen:
            chosen.append((a, b))
        else:
            prev = chosen[-1]
            gap = a - prev[1] - 1
            if 2 <= gap <= 8 and abs((a - prev[0]) - 22) <= 2:
                chosen.append((a, b))
        if len(chosen) == WEEK_SEGMENTS_TOTAL:
            break
    # Fall back to first 10 18px runs at pitch ~22 if a partial block shifted.
    if len(chosen) < WEEK_SEGMENTS_TOTAL:
        chosen = seg_runs[:WEEK_SEGMENTS_TOTAL]
    segments: list[dict[str, Any]] = []
    bright = 0
    for idx, (x0, x1) in enumerate(chosen):
        peak = max(col_max[x0:x1 + 1]) if x1 >= x0 else 0
        is_bright = peak >= WEEK_SEGMENT_BRIGHT_MIN
        if is_bright:
            bright += 1
        segments.append({"index": idx, "x0": x0, "x1": x1, "peak": peak, "bright": is_bright})
    return {
        "ok": len(chosen) == WEEK_SEGMENTS_TOTAL,
        "segments_total": WEEK_SEGMENTS_TOTAL,
        "segments_found": len(chosen),
        "segments_bright": bright,
        "estimated_pct": bright * 10,
        "segments": segments,
    }


def expected_phase_for_state(state: Any) -> str | None:
    return STATE_TO_PHASE_CLASS.get(str(state)) if state is not None else None


def evaluate_live_opencode(
    rgb: bytes,
    features: dict[str, Any],
    snapshot: Mapping[str, Any] | None,
    *,
    baseline_normal_rgb: bytes | None = None,
    sample: bool = False,
    width: int = 480,
    height: int = 480,
) -> dict[str, Any]:
    """Pixel + snapshot consistency decision for live_opencode_t0/t1 frames."""
    top = q6.topbar_probe(features)
    screen = q6.classify_screen_v06(features)
    phase_class = q5.classify_phase(features)
    ring = q6.ring_sweep_probe(rgb, width, height)
    provider = q6.provider_label_probe(rgb, width, height)
    week = week_fill_probe(rgb, width, height)
    green_content = int(features.get("green_content") or 0)
    yellow = int(features.get("yellow_pixels") or 0)
    snap: Mapping[str, Any] = snapshot if isinstance(snapshot, Mapping) else {}
    expected_state = snap.get("state")
    expected_phase = expected_phase_for_state(expected_state)
    hero_left = snap.get("hero_left_pct")
    weekly_left = snap.get("weekly_left_pct")
    prov_errors = snapshot_provenance_errors(snap, allow_sample=sample) if snap else ["snapshot_unavailable"]

    checks: dict[str, bool] = {
        "screen_main": screen == "main",
        "topbar_live": top["mode"] == "live"
        and top["green"] >= TOPBAR_ACCENT_MIN
        and top["green"] >= TOPBAR_DOMINANCE * max(top["cyan"], 1),
        "topbar_not_cyan": top["cyan"] <= 40,
        "provider_opencode": bool(provider.get("ok"))
        and int(provider.get("ink") or 0) >= OPCODE_PROVIDER_INK_MIN
        and OPCODE_PROVIDER_BW_MIN <= int(provider.get("bw") or 0) <= OPCODE_PROVIDER_BW_MAX
        and OPCODE_PROVIDER_BH_MIN <= int(provider.get("bh") or 0) <= OPCODE_PROVIDER_BH_MAX,
        "phase_matches_snapshot": expected_phase is not None and phase_class == expected_phase,
        "snapshot_provider_opencode": snap.get("provider") == "opencode",
        "snapshot_not_local_estimate": not _raw_source_is_local_estimate(snap) if snap else False,
        "snapshot_provenance": not prov_errors,
    }
    if expected_state == "normal":
        checks["phase_accent_normal"] = green_content >= NORMAL_GREEN_CONTENT_MIN
    elif expected_state == "pace":
        checks["phase_accent_pace"] = (
            PACE_YELLOW_MIN <= yellow <= PACE_YELLOW_MAX and green_content <= PACE_GREEN_CONTENT_MAX
        )

    expected_sweep: float | None = None
    if _is_number(hero_left):
        expected_sweep = float(hero_left) + RING_SWEEP_OFFSET
        checks["ring_sweep_matches_hero"] = (
            bool(ring.get("ok"))
            and abs(float(ring.get("sweep_pct") or -1.0) - expected_sweep) <= RING_SWEEP_TOLERANCE
        )
    else:
        checks["ring_sweep_matches_hero"] = False

    expected_week_segments: int | None = None
    if _is_number(weekly_left):
        expected_week_segments = int(round(float(weekly_left) / 10.0))
        checks["week_bar_matches_snapshot"] = (
            bool(week.get("ok"))
            and abs(int(week.get("segments_bright") or 0) - expected_week_segments) <= WEEK_SEGMENT_TOLERANCE
        )
    else:
        checks["week_bar_matches_snapshot"] = True

    diffs: dict[str, Any] = {}
    if baseline_normal_rgb is not None:
        diff_n = q6.region_diff_metrics(baseline_normal_rgb, rgb)
        diffs["vs_demo_normal"] = diff_n
        content = diff_n.get("regions", {}).get("content", {})
        checks["differs_from_demo_normal"] = (
            diff_n.get("ok") is True
            and int(content.get("changed_pixels") or 0) >= LIVE_DIFF_VS_NORMAL_MIN_PIXELS
            and float(content.get("changed_ratio") or 0.0) >= LIVE_DIFF_VS_NORMAL_MIN_RATIO
            and int((diff_n.get("regions", {}).get("topbar") or {}).get("changed_pixels") or 0) >= 40
        )
    else:
        diffs["vs_demo_normal"] = {"ok": False, "reason": "baseline_normal_missing"}
        checks["differs_from_demo_normal"] = False

    errors = [name for name, ok in checks.items() if not ok]
    metrics = {
        "screen": screen,
        "phase_class": phase_class,
        "expected_state": expected_state,
        "expected_phase": expected_phase,
        "topbar": top,
        "provider_label": provider,
        "ring_sweep": ring,
        "expected_hero_left_pct": hero_left,
        "expected_ring_sweep_pct": expected_sweep,
        "week_fill": {
            k: v for k, v in week.items() if k != "segments"
        } if week.get("ok") else week,
        "expected_week_left_pct": weekly_left,
        "expected_week_segments": expected_week_segments,
        "green_content": green_content,
        "yellow_pixels": yellow,
        "provenance_errors": prov_errors,
        "sample": bool(sample),
        "snapshot": dict(snap) if snap else None,
        "diffs": diffs,
    }
    return {"ok": not errors, "checks": checks, "errors": errors, "metrics": metrics}


def evaluate_live_continuity(
    t0_eval: Mapping[str, Any] | None,
    t1_eval: Mapping[str, Any] | None,
    *,
    gap_seconds: float,
    min_gap: float = DEFAULT_LIVE_GAP_MIN,
    service_alive_at_t1: bool = True,
    new_success_ticks: int = 0,
    snapshot_refreshed: bool = False,
) -> dict[str, Any]:
    """Decide whether LIVE persisted across the >15s freshness boundary."""
    t0 = t0_eval if isinstance(t0_eval, Mapping) else {}
    t1 = t1_eval if isinstance(t1_eval, Mapping) else {}
    t0_checks = t0.get("checks") or {}
    t1_checks = t1.get("checks") or {}
    checks = {
        "t0_ok": bool(t0.get("ok")),
        "t1_ok": bool(t1.get("ok")),
        "t0_topbar_live": bool(t0_checks.get("topbar_live")),
        "t1_topbar_live": bool(t1_checks.get("topbar_live")),
        "gap_exceeds_min": float(gap_seconds) > float(min_gap),
        "service_alive_at_t1": bool(service_alive_at_t1),
        "heartbeat_evidence": int(new_success_ticks) >= 1 or bool(snapshot_refreshed),
    }
    errors = [name for name, ok in checks.items() if not ok]
    return {
        "ok": not errors,
        "checks": checks,
        "errors": errors,
        "metrics": {
            "gap_seconds": round(float(gap_seconds), 3),
            "min_gap_seconds": float(min_gap),
            "freshness_seconds": FRESHNESS_SECONDS,
            "new_success_ticks": int(new_success_ticks),
            "snapshot_refreshed": bool(snapshot_refreshed),
            "service_alive_at_t1": bool(service_alive_at_t1),
        },
    }


def evaluate_stop_demo(
    rgb: bytes,
    features: dict[str, Any],
    *,
    live_rgb: bytes | None = None,
    baseline_normal_rgb: bytes | None = None,
) -> dict[str, Any]:
    """DEMO cyan dot + NORMAL 64% + CLAUDE CODE after the service stops."""
    top = q6.topbar_probe(features)
    screen = q6.classify_screen_v06(features)
    phase_class = q5.classify_phase(features)
    ring = ring_sweep_probe_v07(rgb)
    provider = provider_label_probe_v07(rgb)
    green_content = int(features.get("green_content") or 0)
    yellow = int(features.get("yellow_pixels") or 0)
    checks: dict[str, bool] = {
        "screen_main": screen == "main",
        "topbar_demo_cyan": top["mode"] == "demo"
        and top["cyan"] >= TOPBAR_ACCENT_MIN
        and top["green"] <= 30,
        "phase_normal_demo": phase_class == "normal"
        and green_content >= NORMAL_GREEN_CONTENT_MIN
        and yellow < 600,
        "ring_sweep_64pct": bool(ring.get("ok"))
        and 60.0 <= float(ring.get("sweep_pct") or -1.0) <= 69.0,
        "provider_claude_code": bool(provider.get("ok"))
        and int(provider.get("bw") or 0) >= 110,
    }
    diffs: dict[str, Any] = {}
    if live_rgb is not None:
        diff_l = q6.region_diff_metrics(live_rgb, rgb)
        diffs["vs_live"] = diff_l
        checks["differs_from_live"] = (
            diff_l.get("ok") is True
            and diff_l["regions"]["content"]["changed_pixels"] >= LIVE_DIFF_VS_NORMAL_MIN_PIXELS
            and diff_l["regions"]["content"]["changed_ratio"] >= LIVE_DIFF_VS_NORMAL_MIN_RATIO
            and diff_l["regions"]["topbar"]["changed_pixels"] >= 40
        )
    else:
        diffs["vs_live"] = {"ok": False, "reason": "live_rgb_missing"}
        checks["differs_from_live"] = False
    if baseline_normal_rgb is not None:
        diff_n = q6.region_diff_metrics(baseline_normal_rgb, rgb)
        diffs["vs_demo_normal_baseline"] = diff_n
        checks["matches_demo_normal_baseline"] = (
            diff_n.get("ok") is True
            and diff_n["regions"]["content"]["changed_ratio"] <= q6.EXPIRY_CONTENT_DIFF_MAX_RATIO
        )
    else:
        diffs["vs_demo_normal_baseline"] = {"ok": False, "reason": "baseline_missing"}
        checks["matches_demo_normal_baseline"] = False
    errors = [name for name, ok in checks.items() if not ok]
    metrics = {
        "screen": screen, "phase_class": phase_class, "topbar": top,
        "green_content": green_content, "yellow_pixels": yellow,
        "ring_sweep": ring, "provider_label": provider, "diffs": diffs,
    }
    return {"ok": not errors, "checks": checks, "errors": errors, "metrics": metrics}


def check_version_supported(
    app_version: Any, *, force: bool = False, min_version: tuple[int, int] = MIN_VERSION,
) -> dict[str, Any]:
    parsed = q3.parse_version_tuple(app_version)
    supported = parsed is not None and parsed >= min_version
    return {
        "supported": bool(supported or force),
        "app_version": app_version,
        "parsed": list(parsed) if parsed is not None else None,
        "min_version": f"{min_version[0]}.{min_version[1]}",
        "forced": bool(force and not supported),
        "naturally_supported": bool(supported),
    }


def detect_v07_source(project: Path) -> dict[str, Any]:
    markers: list[str] = []
    for label, path in (
        ("bridge/av_bridge/push_service.py", DEFAULT_PUSH_SERVICE_SCRIPT),
        ("bridge/av_bridge/opencode_live.py", DEFAULT_OPENCODE_LIVE_SCRIPT),
    ):
        if path.is_file():
            markers.append(label)
    v06 = q6.detect_v06_source(project)
    markers.extend(v06.get("markers") or [])
    required = {"bridge/av_bridge/push_service.py", "bridge/av_bridge/opencode_live.py"}
    return {
        "supported": required.issubset(set(markers)),
        "markers": markers,
        "missing_required": sorted(required - set(markers)),
        "v06_detection": v06,
        "method": "v0.7 bridge module presence + v0.6 firmware markers (comments stripped)",
    }


# ---------------------------------------------------------------------------
# Device flow (extends qa_v06 flow)
# ---------------------------------------------------------------------------


class V07DeviceFlow(q6.V06DeviceFlow):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.service_runner: Any = None
        self.live_t0_monotonic: float | None = None
        self.service_stop_record: dict[str, Any] | None = None


def _decode_out_v07(out: Path, name: str) -> tuple[bytes, dict[str, Any]] | None:
    path = out / name
    if not path.is_file():
        return None
    try:
        w, h, rgb = q3.decode_png_rgb(path)
    except (OSError, q3.PngDecodeError):
        return None
    return rgb, q6.extract_features_v06(rgb, w, h, with_safety=True)


def _compute_max_ticks(args: argparse.Namespace, live_seconds: float, interval: float) -> int:
    explicit = getattr(args, "service_max_ticks", None)
    if explicit:
        return max(1, int(explicit))
    # Enough rounds to span live_seconds + margin even if each RPC is fast.
    return max(4, int(math.ceil((float(live_seconds) + 4.0) / max(float(interval), 0.01))))


def _obs_summary_v07(obs: Mapping[str, Any]) -> dict[str, Any]:
    """Flat probe-style summary for a capture observation."""
    features = obs.get("features") if isinstance(obs.get("features"), Mapping) else {}
    out: dict[str, Any] = {}
    for key in (
        "file", "width", "height", "screen", "kind", "phase", "lang",
        "topbar_mode", "live", "selected_row", "n_rows", "sha256", "safety",
    ):
        if key in obs:
            out[key] = obs.get(key)
    for key in (
        "nonblack_ratio", "mean_luminance", "green_pixels", "green_content",
        "yellow_pixels", "orange_pixels", "red_pixels", "cyan_topbar",
        "topbar_green", "topbar_cyan", "topbar_accent", "ring_ratio",
        "ring_strong_ratio", "tabstrip_ratio", "battery_indicator_ink",
        "hint_kind",
    ):
        if key in features:
            out[key] = features.get(key)
    return out


def _live_event_signature(summary: Mapping[str, Any] | None) -> tuple[Any, Any]:
    if not isinstance(summary, Mapping):
        return (None, None)
    return (summary.get("observed_at"), summary.get("sequence"))


def _events_after_count(events: list[dict[str, Any]], previous_ok_count: int) -> int:
    ok_count = sum(1 for e in events if e.get("ok"))
    return max(0, ok_count - previous_ok_count)


def _persist_snapshot_copy(
    out: Path, name: str, resolution: Mapping[str, Any],
) -> str | None:
    """Copy the resolved snapshot JSON into evidence/snapshots/ for provenance."""
    path = resolution.get("path")
    if not isinstance(path, str) or not path:
        return None
    src = Path(path)
    if not src.is_file():
        return None
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, Mapping):
        return None
    dst = out / "snapshots" / name
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        return None
    return f"snapshots/{name}"


def step_live_opencode(flow: V07DeviceFlow) -> dict[str, Any]:
    args = flow.args
    live = flow.result.setdefault("live", {})
    errors: list[str] = []
    live.setdefault("source", "opencode")
    live.setdefault("allow_sample", bool(getattr(args, "allow_sample", False)))
    live.setdefault("sample", False)
    live.setdefault("real", False)
    live.setdefault("blocked", False)
    live.setdefault("blocked_reason", None)
    live.setdefault("rounds", [])
    live.setdefault("errors", [])

    # 1) Preconditions: MAIN / EN / NORMAL / DEMO (probe driven; no restart).
    flow.ensure_main("LIVE OpenCode: ensure MAIN")
    flow.ensure_demo_topbar("LIVE OpenCode: ensure DEMO before service")
    mp = flow.probe(flow._tag("live_pre_main"))
    if q5.language_from_main(mp["features"])["lang"] != "en":
        flow.ensure_language_en("LIVE OpenCode: ensure EN")
        flow.ensure_main("LIVE OpenCode: ensure MAIN")
        mp = flow.probe(flow._tag("live_pre_main"))
    if mp["phase"] != "normal" or mp["green_pixels"] < q5.NORMAL_GREEN_MIN:
        flow.ensure_phase_normal("LIVE OpenCode: ensure NORMAL baseline")
        flow.ensure_main("LIVE OpenCode: ensure MAIN")
        mp = flow.probe(flow._tag("live_pre_main"))
    if mp["screen"] != "main" or mp["topbar_mode"] != "demo":
        raise q3.DeviceFlowError(
            f"LIVE OpenCode precondition failed: screen={mp['screen']} topbar={mp['topbar_mode']} "
            f"lang={mp['lang']} phase={mp['phase']}"
        )
    live["pre_probe"] = q6.feature_summary_v06(mp)

    # 2) DEMO baseline for diff / expiry comparison.
    base = _decode_out_v07(flow.out, "main_normal_en.png")
    baseline_ok = False
    base_rgb: bytes | None = None
    if base is not None:
        cand_rgb, cand_feat = base
        if (
            q6.classify_screen_v06(cand_feat) == "main"
            and cand_feat.get("topbar_mode") == "demo"
            and q5.classify_phase(cand_feat) == "normal"
            and q5.language_from_main(cand_feat).get("lang") == "en"
        ):
            base_rgb = cand_rgb
            baseline_ok = True
    if not baseline_ok or base_rgb is None:
        _entry_b, obs_b = flow.capture_observed("main_normal_en.png")
        base_rgb = obs_b["rgb"]
        baseline_ok = (
            obs_b["screen"] == "main"
            and obs_b["topbar_mode"] == "demo"
            and obs_b["phase"] == "normal"
            and obs_b["lang"] == "en"
        )
    if not baseline_ok:
        raise q3.DeviceFlowError("LIVE OpenCode: could not establish DEMO main_normal_en.png baseline")
    live["baseline_normal_sha256"] = hashlib.sha256(base_rgb).hexdigest()

    runner = flow.service_runner
    if runner is None:
        runner = PushServiceRunner(
            python_exe=q3.find_python(),
            workspace=Path(getattr(args, "workspace", q3.DEFAULT_WORKSPACE)),
            rel_project=getattr(args, "rel_project", q3.DEFAULT_PROJECT_REL),
            env=os.environ.copy(), logger=flow.logger,
            device_id=getattr(flow.driver, "device_id", None),
        )
        flow.service_runner = runner
    live["service_available"] = bool(runner.available())
    live["service_script"] = str(getattr(runner, "script", DEFAULT_PUSH_SERVICE_SCRIPT))

    allow_sample = bool(getattr(args, "allow_sample", False))
    live_seconds = max(1.0, float(getattr(args, "live_seconds", DEFAULT_LIVE_SECONDS)))
    interval = max(0.05, float(getattr(args, "interval", DEFAULT_INTERVAL)))
    max_ticks = _compute_max_ticks(args, live_seconds, interval)
    start_timeout = max(0.5, float(getattr(args, "service_start_timeout", DEFAULT_SERVICE_START_TIMEOUT)))
    gap_target = max(0.0, float(getattr(args, "live_gap_target", DEFAULT_LIVE_GAP_TARGET)))
    gap_min = max(0.0, float(getattr(args, "live_gap_min", DEFAULT_LIVE_GAP_MIN)))
    if gap_target < gap_min:
        gap_target = gap_min + 0.5

    log_path = flow.out / "logs" / "push_service.log"
    service_out_dir = flow.out / "service_out"
    started = False
    runner_events: list[dict[str, Any]] = []
    try:
        start_rec = runner.start(
            source="opencode", interval=interval, max_ticks=max_ticks,
            allow_sample=allow_sample, log_path=log_path, out_dir=service_out_dir,
        )
        live["service_start"] = {
            k: start_rec.get(k) for k in (
                "ok", "error", "command", "pid", "log_path", "supported_options",
                "allow_sample_requested", "allow_sample_included", "missing_required",
                "detail", "script",
            ) if k in start_rec
        }
        live["service_out_dir"] = str(service_out_dir)
        if start_rec.get("command"):
            live["service_start"]["command_display"] = [redact_text(c, 200) for c in start_rec["command"]]
            live["service_start"].pop("command", None)
        if not start_rec.get("ok"):
            reason = str(start_rec.get("error") or "push_service_start_failed")
            live["blocked"] = True
            live["blocked_reason"] = reason
            live["errors"] = [f"LIVE OpenCode blocked: {reason}"]
            live["service_stop"] = {"stopped": True, "method": "not_started"}
            flow.result["live"] = live
            flow.logger.fail(f"LIVE OpenCode blocked: {reason}")
            raise q3.DeviceFlowError(f"LIVE OpenCode blocked: {reason}")
        started = True
        flow.logger.info(
            f"push_service started pid={start_rec.get('pid')} "
            f"allow_sample={allow_sample} max_ticks={max_ticks} interval={interval}s "
            f"log={start_rec.get('log_path')}"
        )

        # 3) Wait for first successful tick (JSON events or device LIVE probe).
        deadline = time.monotonic() + start_timeout
        first_ok_seen = False
        probe_first_success = False
        last_probe: dict[str, Any] | None = None
        loop_started = time.monotonic()
        while time.monotonic() < deadline:
            runner_events = runner.read_events()
            ok_events = [e for e in runner_events if e.get("ok")]
            if ok_events:
                first_ok_seen = True
                break
            # Permanent credential failures cannot succeed on retry: block early.
            err_blob = " ".join(
                str(e.get("error") or "") + " " + str(e.get("rpc_error") or "")
                for e in runner_events if not e.get("ok")
            ).lower()
            if any(token in err_blob for token in (
                "missing_credentials", "invalid_credentials", "no_credentials",
                "auth_missing", "missing_auth", "invalid_auth_file",
                "invalid_cookie_file", "not_authenticated", "insecure_endpoint",
            )):
                break
            rc = runner.poll()
            if rc is not None:
                runner_events = runner.read_events()
                if any(e.get("ok") for e in runner_events):
                    first_ok_seen = True
                break
            if not runner_events and (time.monotonic() - loop_started) >= 2.0:
                last_probe = flow.probe(flow._tag("live_check"))
                if last_probe["topbar_mode"] == "live":
                    probe_first_success = True
                    break
            time.sleep(0.25)
        runner_events = runner.read_events()
        ok_events = [e for e in runner_events if e.get("ok")]
        live["first_success_source"] = (
            "service_event" if ok_events else ("device_probe" if probe_first_success else None)
        )
        if not ok_events and not probe_first_success:
            log_text = runner.read_raw_log(2000)
            codes = extract_error_codes(runner_events, log_text, start_rec)
            rc = runner.poll()
            if codes:
                reason = "; ".join(codes)
            elif rc not in (None, 0):
                reason = f"push_service_exit_{rc}"
            else:
                reason = "no_successful_tick_timeout"
            live["blocked"] = True
            live["blocked_reason"] = reason
            live["failure_events"] = [e for e in runner_events if not e.get("ok")][-5:]
            live["log_tail"] = log_text
            live["rounds"] = runner_events[-12:]
            live["errors"] = [f"LIVE OpenCode blocked: {reason}"]
            flow.result["live"] = live
            flow.logger.fail(f"LIVE OpenCode blocked: {reason}")
            raise q3.DeviceFlowError(f"LIVE OpenCode blocked: {reason}")

        # Determine whether the snapshot is sample/demo-marked (never impersonate real).
        ev_sample = any(bool(e.get("sample")) for e in ok_events)
        pre_snap = resolve_snapshot_for_capture(
            runner, runner_events, args, allow_sample=allow_sample,
        )
        pre_summary = pre_snap.get("summary")
        snap_sample_flag = bool(
            isinstance(pre_summary, Mapping) and pre_summary.get("sample")
        )
        sample = bool(
            ev_sample
            or snap_sample_flag
            or (not ok_events and not pre_summary and allow_sample)
        )
        if sample and not allow_sample:
            live["blocked"] = True
            live["blocked_reason"] = "sample_snapshot_without_allow_sample"
            live["errors"] = ["LIVE OpenCode blocked: sample_snapshot_without_allow_sample"]
            live["rounds"] = runner_events[-12:]
            flow.result["live"] = live
            flow.logger.fail("LIVE OpenCode blocked: sample_snapshot_without_allow_sample")
            raise q3.DeviceFlowError("LIVE OpenCode blocked: sample_snapshot_without_allow_sample")
        live["sample"] = sample
        live["sample_origin"] = (
            "service_event" if ev_sample
            else ("snapshot_demo_marked" if snap_sample_flag else ("allow-sample-unverified" if sample else None))
        )

        # 4) t0 capture: wait briefly for device LIVE topbar then capture.
        if last_probe is None or last_probe["topbar_mode"] != "live":
            probe_deadline = min(deadline, time.monotonic() + 6.0)
            if time.monotonic() > deadline:
                probe_deadline = time.monotonic() + 4.0
            while True:
                last_probe = flow.probe(flow._tag("live_check"))
                if last_probe["topbar_mode"] == "live" or time.monotonic() >= probe_deadline:
                    break
                time.sleep(0.5)
        live["activation_probe"] = q6.feature_summary_v06(last_probe) if last_probe else None
        if last_probe is None or last_probe["topbar_mode"] != "live":
            live["errors"] = ["LIVE OpenCode: service tick succeeded but device topbar is not LIVE"]
            live["rounds"] = runner_events[-12:]
            flow.result["live"] = live
            raise q3.DeviceFlowError(
                "LIVE OpenCode: service tick succeeded but device topbar is not LIVE "
                f"(mode={(last_probe or {}).get('topbar_mode')})"
            )

        t0_events = runner_events
        ok_events_at_t0 = sum(1 for e in t0_events if e.get("ok"))
        t0_snap = resolve_snapshot_for_capture(
            runner, t0_events, args, allow_sample=allow_sample,
        )
        t0_snap["evidence_copy"] = _persist_snapshot_copy(
            flow.out, "snapshot_opencode_t0.json", t0_snap,
        )
        t0_entry, t0_obs = flow.capture_observed("live_opencode_t0.png")
        if sample and isinstance(t0_snap.get("summary"), dict):
            t0_snap["summary"]["sample"] = True
            t0_snap["summary"].setdefault("sample_origin", live.get("sample_origin") or "allow-sample")
        t0_mono = time.monotonic()
        flow.live_t0_monotonic = t0_mono
        flow.live_last_push_monotonic = t0_mono
        ev0 = evaluate_live_opencode(
            t0_obs["rgb"], t0_obs["features"], t0_snap.get("summary"),
            baseline_normal_rgb=base_rgb, sample=live["sample"],
        )
        live["t0"] = {
            "file": "live_opencode_t0.png",
            "sha256": t0_entry.get("sha256"),
            "captured_monotonic": round(t0_mono, 3),
            "topbar_mode": t0_obs["topbar_mode"],
            "screen": t0_obs["screen"],
            "phase": t0_obs["phase"],
            "probe": _obs_summary_v07(t0_obs),
            "snapshot_resolution": t0_snap,
            "eval": ev0,
        }
        if not ev0["ok"]:
            errors += [f"live_opencode_t0.png: {e}" for e in ev0["errors"]]

        # 5) Keep service heartbeating until t1 - t0 > 16 s; capture t1.
        flow.logger.info(
            f"LIVE t0 captured; keeping push_service alive until gap > {gap_target:.1f}s "
            f"(min {gap_min:.1f}s)"
        )
        while True:
            elapsed = time.monotonic() - t0_mono
            if elapsed >= gap_target:
                break
            time.sleep(min(0.5, max(0.05, gap_target - elapsed)))
        t1_events = runner.read_events()
        service_alive_at_t1 = runner.is_running() if hasattr(runner, "is_running") else (runner.poll() is None)
        ok_events_at_t1 = sum(1 for e in t1_events if e.get("ok"))
        new_ticks = max(0, ok_events_at_t1 - ok_events_at_t0)
        t1_snap = resolve_snapshot_for_capture(
            runner, t1_events, args, allow_sample=allow_sample,
        )
        t1_snap["evidence_copy"] = _persist_snapshot_copy(
            flow.out, "snapshot_opencode_t1.json", t1_snap,
        )
        t1_entry, t1_obs = flow.capture_observed("live_opencode_t1.png")
        if sample and isinstance(t1_snap.get("summary"), dict):
            t1_snap["summary"]["sample"] = True
            t1_snap["summary"].setdefault("sample_origin", live.get("sample_origin") or "allow-sample")
        t1_mono = time.monotonic()
        gap_seconds = t1_mono - t0_mono
        ev1 = evaluate_live_opencode(
            t1_obs["rgb"], t1_obs["features"], t1_snap.get("summary"),
            baseline_normal_rgb=base_rgb, sample=live["sample"],
        )
        sig0 = _live_event_signature(t0_snap.get("summary"))
        sig1 = _live_event_signature(t1_snap.get("summary"))
        snapshot_refreshed = sig0 != sig1 and any(v is not None for v in sig1)
        refresh_evidence = []
        if new_ticks >= 1:
            refresh_evidence.append("new_success_ticks")
        if snapshot_refreshed:
            refresh_evidence.append("snapshot_observed_or_sequence_changed")
        if not refresh_evidence and bool(ev1["checks"].get("topbar_live")) and gap_seconds > FRESHNESS_SECONDS:
            snapshot_refreshed = True
            refresh_evidence.append("device_live_beyond_15s_freshness_window")
        continuity = evaluate_live_continuity(
            ev0, ev1, gap_seconds=gap_seconds, min_gap=gap_min,
            service_alive_at_t1=service_alive_at_t1,
            new_success_ticks=new_ticks, snapshot_refreshed=snapshot_refreshed,
        )
        live["t1"] = {
            "file": "live_opencode_t1.png",
            "sha256": t1_entry.get("sha256"),
            "captured_monotonic": round(t1_mono, 3),
            "gap_seconds": round(gap_seconds, 3),
            "topbar_mode": t1_obs["topbar_mode"],
            "screen": t1_obs["screen"],
            "phase": t1_obs["phase"],
            "probe": _obs_summary_v07(t1_obs),
            "snapshot_resolution": t1_snap,
            "eval": ev1,
        }
        live["continuity"] = continuity
        live["continuity"]["metrics"]["refresh_evidence"] = refresh_evidence
        live["continuity"]["metrics"]["ok_events_at_t0"] = ok_events_at_t0
        live["continuity"]["metrics"]["ok_events_at_t1"] = ok_events_at_t1
        live["rounds"] = [
            {
                k: e.get(k) for k in (
                    "tick", "seq", "ok", "sample", "provider", "state",
                    "hero_left_pct", "week_left_pct", "eta_minutes", "observed_at",
                    "error", "rpc_ok", "rpc_error", "status", "snapshot_path",
                ) if k in e
            }
            for e in t1_events[-16:]
        ]
        live["events_total"] = len(t1_events)
        live["events_ok"] = ok_events_at_t1
        live["events_failed"] = len(t1_events) - ok_events_at_t1
        live["snapshot_t0"] = t0_snap
        live["snapshot_t1"] = t1_snap
        live["activated"] = bool(
            t0_obs["topbar_mode"] == "live" or t1_obs["topbar_mode"] == "live"
        )
        live["continuous_live"] = bool(continuity["ok"])
        if not ev1["ok"]:
            errors += [f"live_opencode_t1.png: {e}" for e in ev1["errors"]]
        if not continuity["ok"]:
            errors += [f"continuity: {e}" for e in continuity["errors"]]
        live["errors"] = errors
        live["ok"] = not errors
        live["real"] = bool(live["ok"] and not live["sample"] and not live["blocked"])
        live["last_push_at"] = q3.iso_now()
        flow.result["live"] = live
        if errors:
            raise q3.DeviceFlowError("; ".join(errors))
        return live
    finally:
        if started:
            stop_rec = runner.stop()
            flow.service_stop_record = stop_rec
            flow.live_last_push_monotonic = time.monotonic()
            live["service_stop"] = stop_rec
            live["service_stopped_at"] = q3.iso_now()
            if flow.result.get("live") is not live:
                flow.result["live"] = live
            flow.logger.info(
                f"push_service stopped: method={stop_rec.get('method')} "
                f"killed={stop_rec.get('killed')} pid={stop_rec.get('pid')}"
            )


def step_stop_fallback(flow: V07DeviceFlow) -> dict[str, Any]:
    live = flow.result.setdefault("live", {})
    if live.get("blocked"):
        flow.logger.warn("LIVE blocked; stop fallback not applicable")
        return {"skipped": True, "reason": "live blocked"}
    if not live.get("activated"):
        raise q3.DeviceFlowError("LIVE OpenCode was not activated; cannot verify stop fallback")
    if flow.live_last_push_monotonic is None:
        flow.live_last_push_monotonic = time.monotonic()
    wait_sec = max(0.0, float(getattr(flow.args, "live_expiry_wait", DEFAULT_EXPIRY_WAIT)))
    remaining = (flow.live_last_push_monotonic + wait_sec) - time.monotonic()
    if remaining > 0:
        flow.logger.info(
            f"after service stop: waiting {remaining:.1f}s for LIVE expiry (>{wait_sec:.1f}s since stop)"
        )
        time.sleep(remaining)
    started = time.monotonic()
    deadline = time.monotonic() + 8.0
    last: dict[str, Any] | None = None
    while True:
        last = flow.probe(flow._tag("after_stop_wait"))
        if last["topbar_mode"] == "demo":
            break
        if time.monotonic() >= deadline:
            raise q3.DeviceFlowError(
                "after_stop_demo: topbar did not return to DEMO "
                f"(mode={last['topbar_mode']} green={last['topbar_green']} cyan={last['topbar_cyan']})"
            )
        time.sleep(1.0)
    wait_seconds = round(time.monotonic() - started, 2)
    entry, obs = flow.capture_observed("after_stop_demo.png")
    live_rgb: bytes | None = None
    for name in ("live_opencode_t1.png", "live_opencode_t0.png"):
        decoded = _decode_out_v07(flow.out, name)
        if decoded is not None:
            live_rgb = decoded[0]
            break
    base_rgb: bytes | None = None
    decoded_base = _decode_out_v07(flow.out, "main_normal_en.png")
    if decoded_base is not None:
        base_rgb = decoded_base[0]
    ev = evaluate_stop_demo(
        obs["rgb"], obs["features"], live_rgb=live_rgb, baseline_normal_rgb=base_rgb,
    )
    stop_info = {
        "file": "after_stop_demo.png",
        "sha256": entry.get("sha256"),
        "topbar_mode": obs["topbar_mode"],
        "screen": obs["screen"],
        "phase": obs["phase"],
        "wait_seconds": wait_seconds,
        "wait_probe": q6.feature_summary_v06(last),
        "eval": ev,
    }
    live["stop"] = stop_info
    live["restored_demo"] = bool(ev["ok"] and obs["topbar_mode"] == "demo")
    if not ev["ok"]:
        live["ok"] = False
        live["errors"] = list(live.get("errors") or []) + [
            f"after_stop_demo.png: {e}" for e in ev["errors"]
        ]
        flow.result["live"] = live
        raise q3.DeviceFlowError("after_stop_demo.png: " + "; ".join(ev["errors"]))
    flow.result["live"] = live
    flow.logger.ok(
        f"stop fallback PASS: DEMO cyan topbar + NORMAL 64% after {wait_seconds}s"
    )
    return ev


def step_skip_expiry_marker(flow: V07DeviceFlow) -> dict[str, Any]:
    live = flow.result.setdefault("live", {})
    live["stop"] = {"skipped": True, "reason": "--skip-expiry"}
    flow.result["live"] = live
    return {"skipped": True, "reason": "--skip-expiry"}


def _main_looks_large_v07(features: Mapping[str, Any]) -> bool:
    """v0.7 removed the main hints; NORMAL uses the wide bilingual LEFT row."""
    ml = features.get("main_label") if isinstance(features.get("main_label"), Mapping) else {}
    ink = int(ml.get("ink") or 0)
    bw = int(ml.get("bw") or 0)
    bh = int(ml.get("bh") or 0)
    return not (ink >= 300 and 90 <= bw <= 150 and bh >= 18)


def _low_battery_bar_ink(rgb: bytes) -> int:
    if len(rgb) != 480 * 480 * 3:
        return 0
    return int(q5.measure_region(rgb, 480, 480, 110, 370, 434, 460, thr=60).get("ink") or 0)


def _battery_indicator_ink_v07(rgb: bytes) -> int:
    # Exclude the topbar dot at x~383..393; a battery glyph+pct sits left of it.
    if len(rgb) != 480 * 480 * 3:
        return 0
    return int(q5.measure_region(rgb, 480, 480, 300, 374, 28, 60, thr=60).get("ink") or 0)


def step_final_main_v07(flow: V07DeviceFlow) -> dict[str, Any]:
    """Final DEMO/EN/NORMAL/USB/LARGE=false check with v0.7 layout probes."""
    pre = flow.probe(flow._tag("final_pre_probe"))
    if pre["topbar_mode"] == "live":
        flow.logger.warn("final: LIVE topbar still active; waiting for expiry to DEMO")
        flow.wait_for_demo("final: LIVE -> DEMO")
    elif pre["topbar_mode"] != "demo":
        raise q3.DeviceFlowError(
            f"final: topbar mode unknown (green={pre['topbar_green']} cyan={pre['topbar_cyan']})"
        )
    rec = flow.ensure_main("final: ensure MAIN")
    p = rec["probe"]
    errors: list[str] = []
    checks: dict[str, Any] = {}
    hub_verified = flow.result.get("hub_row_before_main_exit")
    tour = flow.result.get("subpage_tour") or {}
    if hub_verified is None:
        hub_verified = tour.get("hub_row_before_main_exit")
    if hub_verified != 0:
        flow.gesture("swipe_down", "final: MAIN -> HUB (verify hub_row=0)")
        hp = flow.probe(flow._tag("final_hub"))
        if hp["screen"] != "hub":
            raise q3.DeviceFlowError(f"final: HUB not reached (screen={hp['screen']})")
        flow.align_hub_row(0, "final: align HUB row0")
        hp0 = flow.probe(flow._tag("final_hub_row0"))
        if hp0["screen"] != "hub" or hp0["features"]["selected_row"] != 0:
            raise q3.DeviceFlowError(
                f"final: hub_row0 probe failed (sel={hp0['features']['selected_row']})"
            )
        flow.result["hub_row_verified_probe"] = q6.feature_summary_v06(hp0)
        hub_verified = 0
        flow.result["hub_row_before_main_exit"] = 0
        flow.gesture("swipe_up", "final: HUB row0 -> MAIN")
        rec = flow.ensure_main("final: ensure MAIN after HUB reset")
        p = rec["probe"]
    main_lang = q5.language_from_main(p["features"])
    if main_lang["lang"] != "en":
        flow.ensure_language_en("final: ensure EN")
        rec = flow.ensure_main("final: ensure MAIN EN")
        p = rec["probe"]
        main_lang = q5.language_from_main(p["features"])
    phase_corrected = False
    if p["phase"] != "normal" or p["green_pixels"] < q5.NORMAL_GREEN_MIN:
        flow.result["final_phase_alignment"] = flow.ensure_phase_normal("final: align NORMAL")
        phase_corrected = True
        rec = flow.ensure_main("final: ensure MAIN NORMAL")
        p = rec["probe"]
        main_lang = q5.language_from_main(p["features"])
    p_rgb = p.get("rgb") if isinstance(p, dict) else None
    p_battery = _battery_indicator_ink_v07(p_rgb) if isinstance(p_rgb, (bytes, bytearray)) else 0
    p_low_ink = _low_battery_bar_ink(p_rgb) if isinstance(p_rgb, (bytes, bytearray)) else 0
    p_large = _main_looks_large_v07(p["features"])
    checks["screen"] = p["screen"] == "main" and p["obs"]["kind"] == "main"
    checks["phase_normal"] = p["phase"] == "normal" and p["green_pixels"] >= q5.NORMAL_GREEN_MIN
    checks["language_en"] = main_lang["lang"] == "en"
    checks["active"] = p["obs"]["kind"] == "main"
    checks["topbar_demo"] = p["topbar_mode"] == "demo" and not p["live"]
    checks["large_type_false"] = not p_large
    checks["not_low_battery"] = p_battery < 30 and p_low_ink < 150
    checks["battery_usb"] = p_battery < 30 and p_low_ink < 150
    checks["hub_row_0"] = hub_verified == 0
    for name, ok in checks.items():
        if not ok:
            errors.append(f"final check failed: {name}")
    entry, obs = flow.capture_observed("final_main_en.png")
    cap_rgb = obs["rgb"]
    cap_lang = q5.language_from_main(obs["features"])
    cap_large = _main_looks_large_v07(obs["features"])
    cap_battery = _battery_indicator_ink_v07(cap_rgb)
    cap_low_ink = _low_battery_bar_ink(cap_rgb)
    saved_checks = {
        "screen_main": obs["screen"] == "main",
        "phase_normal": obs["phase"] == "normal" and obs["features"]["green_pixels"] >= q5.NORMAL_GREEN_MIN,
        "language_en": cap_lang["lang"] == "en",
        "active": obs["kind"] == "main",
        "topbar_demo": obs["topbar_mode"] == "demo" and not obs["live"],
        "large_type_false": not cap_large,
        "battery_indicator_absent": cap_battery < 30 and cap_low_ink < 150,
        "not_low_battery": cap_low_ink < 150,
        "safety_zone": bool((obs.get("safety") or {}).get("within")),
    }
    for name, ok in saved_checks.items():
        if not ok:
            errors.append(f"final saved screenshot check failed: {name}")
    info = {
        "file": "final_main_en.png",
        "width": obs["width"],
        "height": obs["height"],
        "sha256": entry.get("sha256"),
        "phase_corrected": phase_corrected,
        "pre_capture_probe": q6.feature_summary_v06(p),
        "pre_language_probe": main_lang,
        "checks": checks,
        "saved_screenshot_checks": saved_checks,
        "capture_language_probe": cap_lang,
        "final_state_detected": {
            "screen": obs["screen"],
            "kind": obs["kind"],
            "phase": obs["phase"],
            "green_pixels": obs["features"]["green_pixels"],
            "topbar_mode": obs["topbar_mode"],
            "live": obs["live"],
            "lang": cap_lang["lang"],
            "lang_method": cap_lang.get("method"),
            "large_type_evidence": f"main_label_bw={((obs['features'].get('main_label') or {}).get('bw'))} large={cap_large}",
            "battery_indicator_ink": cap_battery,
            "hub_row_last_verified": hub_verified,
            "safety": obs.get("safety"),
        },
        "errors": errors,
    }
    flow.result["final_checks"] = info
    flow.result["final_state"] = info["final_state_detected"]
    live_info = flow.result.get("live")
    if isinstance(live_info, dict) and obs["topbar_mode"] == "demo":
        live_info["restored_demo_final"] = True
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def run_device_flow_steps_v07(flow: V07DeviceFlow) -> None:
    args = flow.args
    run_step = q4.run_step
    quick = bool(getattr(args, "quick", False))
    run_step(flow, "start_align_main", lambda: q6.step_start_align_v06(flow), required=True)
    run_step(flow, "align_language_en", lambda: q5.step_align_language_en(flow), required=True)
    run_step(flow, "align_phase_normal", lambda: q5.step_align_phase_normal(flow), required=True)
    run_step(flow, "main_baseline", lambda: q6.step_main_baseline_v06(flow), required=True)
    run_step(flow, "live_opencode", lambda: step_live_opencode(flow), required=True)
    if getattr(args, "skip_expiry", False):
        run_step(flow, "live_stop_fallback", lambda: step_skip_expiry_marker(flow), required=False)
    else:
        run_step(flow, "live_stop_fallback", lambda: step_stop_fallback(flow), required=True)
    run_step(flow, "about_en", lambda: q6.step_about_en_v06(flow), required=True)
    want_zh = bool(getattr(args, "about_zh", False)) and not quick and not getattr(args, "no_about_zh", False)
    if want_zh:
        run_step(flow, "about_zh", lambda: q6.step_about_zh_v06(flow), required=False)
    run_step(
        flow, "restore_language_en_final",
        lambda: q5.step_restore_language_en(flow, "restore_language_final"), required=True,
    )
    run_step(flow, "final_main_capture", lambda: step_final_main_v07(flow), required=True)


# ---------------------------------------------------------------------------
# Device run orchestration
# ---------------------------------------------------------------------------


def _new_device_result_v07(args: argparse.Namespace, project: Path) -> dict[str, Any]:
    return {
        "mode": "device",
        "status": "not-started",
        "skipped": False,
        "reason": None,
        "started_at": q3.iso_now(),
        "device_id": args.device_id,
        "quick": bool(getattr(args, "quick", False)),
        "allow_sample": bool(getattr(args, "allow_sample", False)),
        "skip_expiry": bool(getattr(args, "skip_expiry", False)),
        "live_seconds": float(getattr(args, "live_seconds", DEFAULT_LIVE_SECONDS)),
        "interval": float(getattr(args, "interval", DEFAULT_INTERVAL)),
        "feature_detection_v07": detect_v07_source(project),
        "steps": [],
        "screenshots": [],
        "gesture_log": [],
        "raw_pointer_log": [],
        "raw_long_presses": [],
        "probes": [],
        "capture_checks": {},
        "hub_alignments": [],
        "subpage_row_moves": [],
        "failures": [],
        "warnings": [],
        "live": {},
        "about_nav": [],
        "service_cleanup": None,
        "cleanup": None,
    }


def run_device_v07(
    args: argparse.Namespace,
    out: Path,
    workspace: Path,
    project: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    iris_python: Path,
    iris_script: Path,
    logger: q3.Logger,
) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result = _new_device_result_v07(args, project)
    gateway = q3.GatewaySession(
        python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger
    )
    device_id: str | None = None
    release_owned = False
    flow: V07DeviceFlow | None = None
    try:
        preflight = gateway.preflight()
        result["preflight"] = preflight
        q3._write_json(logs_dir / "preflight_status.json", preflight)
        logger.info(
            f"preflight iris status: running={preflight.get('running')} "
            f"orphaned={bool(preflight.get('orphaned_sessions'))}"
        )
        if preflight.get("running"):
            result["status"] = "skipped-busy"
            result["skipped"] = True
            result["reason"] = (
                "another Project Gateway session is already running for this project; "
                "not taking over or killing it"
            )
            logger.warn(result["reason"])
            return result
        if preflight.get("orphaned_sessions"):
            logger.warn("preflight found orphaned ownership records from a stopped session")
            rec_device = args.device_id or q3.DEFAULT_DEVICE_ID
            rec = q3.mosaico_json(
                python_exe, workspace, env,
                ["iris", "reconcile", "--device-id", rec_device, "--project", rel_project, "--json"],
                timeout=35,
            )
            result["preflight_reconcile"] = {
                "ok": bool(rec["ok"]),
                "exit_code": rec["exit_code"],
                "json": rec.get("json"),
                "stderr_tail": rec.get("stderr_tail"),
            }
            logger.info("preflight reconcile " + ("ok" if rec["ok"] else "failed"))
            deadline = time.monotonic() + 14.0
            status = gateway.status_passive()
            while status.get("running") and time.monotonic() < deadline:
                time.sleep(1.0)
                status = gateway.status_passive()

        url, session_id = gateway.start(timeout=args.gateway_timeout)
        result["gateway_url"] = url
        result["gateway_session_id"] = session_id
        selected_id, skip_reason = gateway.wait_device(timeout=args.device_timeout)
        if not selected_id:
            result["status"] = "skipped-busy"
            result["skipped"] = True
            result["reason"] = skip_reason or "device was not acquired by our Gateway"
            logger.warn("device not acquired; skipping v0.7 device flow: " + result["reason"])
            return result
        device_id = selected_id
        result["device_id"] = device_id
        release_owned = True
        logger.ok(f"gateway owns device {device_id}")

        driver = q3.DeviceDriver(
            iris_python=iris_python,
            iris_script=iris_script,
            mosaico_python=python_exe,
            workspace=workspace,
            rel_project=rel_project,
            env=env,
            url=url,
            device_id=device_id,
            gesture_wait=args.gesture_wait,
            logger=logger,
            out_dir=out,
            screenshot_method=args.screenshot_method,
        )
        device_meta = driver.fetch_device_metadata()
        result["device_info"] = device_meta
        logger.info(
            f"device metadata: boot_id={device_meta.get('boot_id')} "
            f"firmware_mode={device_meta.get('firmware_mode')} "
            f"app_version={device_meta.get('app_version')} "
            f"project={device_meta.get('project_name')} sha={device_meta.get('firmware_sha256')}"
        )
        gate = check_version_supported(device_meta.get("app_version"), force=bool(getattr(args, "force_v07", False)))
        result["v07_version_gate"] = gate
        if not gate["supported"]:
            result["status"] = "expected-unsupported"
            result["skipped"] = True
            result["reason"] = (
                f"device app_version={device_meta.get('app_version')} is pre-v0.7; "
                "v0.7 device flow skipped (use --force-v07 / --force to override)"
            )
            logger.warn(result["reason"])
            return result

        flow = V07DeviceFlow(
            driver, out=out, logs_dir=logs_dir, logger=logger, args=args, result=result
        )
        script_arg = getattr(args, "push_service_script", None)
        flow.service_runner = PushServiceRunner(
            python_exe=python_exe, workspace=workspace, rel_project=rel_project,
            env=env, logger=logger, device_id=device_id,
            script=Path(script_arg) if script_arg else DEFAULT_PUSH_SERVICE_SCRIPT,
        )
        result["push_service_available"] = flow.service_runner.available()
        result["push_service_path"] = str(flow.service_runner.script)
        result["opencode_live_available"] = DEFAULT_OPENCODE_LIVE_SCRIPT.is_file()
        run_device_flow_steps_v07(flow)

        captured_files = {entry.get("file") for entry in result["screenshots"]}
        live_info = result.get("live") or {}
        if getattr(args, "skip_expiry", False):
            required = list(REQUIRED_SCREENSHOTS_V07_SKIP_EXPIRY)
        else:
            required = list(REQUIRED_SCREENSHOTS_V07)
        if live_info.get("blocked"):
            skipped_live_shots = [n for n in required if n in (
                "live_opencode_t0.png", "live_opencode_t1.png", "after_stop_demo.png"
            )]
            required = [n for n in required if n not in skipped_live_shots]
            result["live_blocked_screenshots_skipped"] = skipped_live_shots
        missing = [name for name in required if name not in captured_files]
        if missing:
            result["missing_required_screenshots"] = missing
            result["failures"].append({
                "step": "required_screenshots",
                "detail": "missing: " + ", ".join(missing),
            })
            logger.fail("missing required v0.7 screenshots: " + ", ".join(missing))

        safety_violations: list[dict[str, Any]] = []
        for name, check in (result.get("capture_checks") or {}).items():
            safety = check.get("safety")
            if isinstance(safety, dict) and not safety.get("within", True):
                safety_violations.append({
                    "file": name, "bbox": safety.get("bbox"),
                    "violations": safety.get("violations"),
                })
        result["safety_zone_violations"] = safety_violations
        if safety_violations:
            result["failures"].append({
                "step": "safety_zone",
                "detail": json.dumps(safety_violations, ensure_ascii=False),
            })
            logger.fail(f"safety-zone violations in device captures: {safety_violations}")

        try:
            final_meta = driver.fetch_device_metadata()
            result["device_info_final"] = final_meta
            if final_meta.get("boot_id") != device_meta.get("boot_id"):
                result["failures"].append({
                    "step": "identity",
                    "detail": (
                        f"device boot_id changed during capture: "
                        f"{device_meta.get('boot_id')} -> {final_meta.get('boot_id')}"
                    ),
                })
        except q3.DeviceFlowError as error:
            result["device_info_final_error"] = str(error)
            logger.warn(f"could not re-read device metadata after captures: {error}")

        if result["failures"]:
            result["status"] = "blocked" if (result.get("live") or {}).get("blocked") else "incomplete"
        else:
            result["status"] = "completed"
            logger.ok(
                f"v0.7 device flow completed: {len(result['screenshots'])} screenshots, "
                f"{len(result['gesture_log'])} gestures, "
                f"{len(result['probes'])} probes, "
                f"live real={bool((result.get('live') or {}).get('real'))} "
                f"sample={bool((result.get('live') or {}).get('sample'))}"
            )
    except q3.DeviceFlowError as error:
        result["status"] = "failed"
        result["failures"].append({"step": "device", "detail": str(error)})
        logger.fail(f"device flow failed: {error}")
    except Exception as error:  # noqa: BLE001 - cleanup still runs in finally
        result["status"] = "failed"
        result["failures"].append({
            "step": "device-unexpected",
            "detail": f"{type(error).__name__}: {error}",
        })
        logger.fail(f"unexpected device flow error: {type(error).__name__}: {error}")
    finally:
        if flow is not None:
            result["service_cleanup"] = cleanup_service_runner(flow.service_runner)
            logger.info(
                f"push_service cleanup: started_by_us="
                f"{result['service_cleanup'].get('started_by_us')} "
                f"clean={result['service_cleanup'].get('clean')}"
            )
        else:
            result["service_cleanup"] = {
                "started_by_us": False, "clean": True, "method": "not_created",
            }
        result["cleanup"] = gateway.cleanup(
            device_id=device_id,
            release_owned=release_owned,
            wait_seconds=args.cleanup_wait,
            logger=logger,
        )
        result["finished_at"] = q3.iso_now()
        q3._write_json(out / "device_matrix.json", result)
        q3._write_json(logs_dir / "cleanup.json", result["cleanup"])
    return result


# ---------------------------------------------------------------------------
# Analysis and summary v0.7
# ---------------------------------------------------------------------------


def run_analysis_v07(
    out: Path,
    reference_image: Path | None,
    logger: q3.Logger,
    device_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    analysis = q6.run_analysis_v06(out, reference_image, logger)
    analysis["schema"] = "token-dial-image-analysis/v0.7"
    for item in analysis.get("images") or []:
        if item.get("error"):
            continue
        path = out / item["file"]
        try:
            w, h, rgb = q3.decode_png_rgb(path)
        except (OSError, q3.PngDecodeError):
            continue
        feats = q6.extract_features_v06(rgb, w, h, with_safety=True)
        week = week_fill_probe(rgb, w, h)
        item["v07"] = {
            "topbar": q6.topbar_probe(feats),
            "ring_sweep": q6.ring_sweep_probe(rgb, w, h),
            "provider_label": q6.provider_label_probe(rgb, w, h),
            "week_fill": {k: v for k, v in week.items() if k != "segments"} if week.get("ok") else week,
        }
    if device_result is not None:
        live = device_result.get("live") or {}
        analysis["v07_live"] = {
            "allow_sample": device_result.get("allow_sample"),
            "sample": live.get("sample"),
            "real": live.get("real"),
            "blocked": live.get("blocked"),
            "blocked_reason": live.get("blocked_reason"),
            "t0_ok": ((live.get("t0") or {}).get("eval") or {}).get("ok"),
            "t1_ok": ((live.get("t1") or {}).get("eval") or {}).get("ok"),
            "continuity_ok": (live.get("continuity") or {}).get("ok"),
            "stop_fallback_ok": ((live.get("stop") or {}).get("eval") or {}).get("ok"),
        }
    q3._write_json(out / "analysis.json", analysis)
    return analysis


def _image_table_v07(items: list[dict[str, Any]]) -> list[str]:
    lines = q6._image_table_v06(items)
    if len(lines) >= 2:
        lines[0] = "| 文件 | 尺寸 | 非黑% | 颜色数 | 屏幕/语言/phase | 顶栏 | safety | ring% | provider宽 | WK段 | SHA-256 |"
        lines[1] = "| --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | --- |"
        out = lines[:2]
        for item in items:
            if item.get("error"):
                out.append(f"| `{item['file']}` | — | — | — | — | — | — | — | — | — | ERROR |")
                continue
            interp = item.get("interpretation") or {}
            safety = item.get("safety_zone") or {}
            safe_txt = "ok" if safety.get("within") else f"FAIL {safety.get('violations')}"
            label = f"{interp.get('screen')}/{interp.get('lang')}/{interp.get('phase') or interp.get('detail_tab') or ''}"
            v07 = item.get("v07") or {}
            ring = v07.get("ring_sweep") or {}
            prov = v07.get("provider_label") or {}
            week = v07.get("week_fill") or {}
            out.append(
                f"| `{item['file']}` | {item.get('width')}×{item.get('height')} | "
                f"{(item.get('nonblack_ratio') or 0) * 100:.2f} | {item.get('unique_colors', 0)} | "
                f"{label} | {interp.get('topbar_mode')} | {safe_txt} | "
                f"{ring.get('sweep_pct', '—')} | {prov.get('bw', '—')} | "
                f"{week.get('segments_bright', '—')}/{week.get('segments_total', '—')} | "
                f"`{item.get('sha256', '')[:12]}` |"
            )
        return out
    return lines


def build_summary_md_v07(
    analysis: dict[str, Any] | None,
    device_result: dict[str, Any] | None,
    run_report: dict[str, Any],
) -> str:
    live = (device_result or {}).get("live") or {}
    sample_mode = bool(live.get("sample")) if live else bool(run_report.get("sample"))
    lines: list[str] = [
        "# Token Dial v0.7 QA 摘要（真实 OpenCode LIVE 持续验证）",
        "",
        f"- 生成时间：{q3.iso_now()}",
        f"- 输出目录：`{run_report.get('out')}`",
        f"- 运行结果：`ok={str(run_report.get('ok')).lower()}`",
        f"- 验收性质：`{'SAMPLE 流程自测（sample=true，非真实 OpenCode 凭证验收）' if sample_mode else ('REAL 真实 OpenCode 官方额度' if live.get('real') else '真实模式（未通过/blocked）')}`",
        f"- 模式：device={run_report.get('args', {}).get('device')} "
        f"quick={run_report.get('args', {}).get('quick')} "
        f"allow_sample={run_report.get('args', {}).get('allow_sample')} "
        f"skip_expiry={run_report.get('args', {}).get('skip_expiry')} "
        f"live_seconds={run_report.get('args', {}).get('live_seconds')} "
        f"interval={run_report.get('args', {}).get('interval')}",
        f"- 分析图像数：{len((analysis or {}).get('images') or [])}",
        "",
    ]
    if device_result is not None:
        cleanup = device_result.get("cleanup") or {}
        service_cleanup = device_result.get("service_cleanup") or {}
        info = device_result.get("device_info") or {}
        lines += [
            "## 设备（v0.7）",
            "",
            f"- 状态：`{device_result.get('status')}`"
            + (f"（{device_result.get('reason')}）" if device_result.get("reason") else ""),
            f"- 设备：`{device_result.get('device_id')}` app_version={info.get('app_version')} "
            f"firmware_mode={info.get('firmware_mode')} boot_id={info.get('boot_id')}",
            f"- 固件 SHA-256：`{info.get('firmware_sha256')}`",
            f"- 版本门：{device_result.get('v07_version_gate')}",
            f"- push_service 可用：{device_result.get('push_service_available')} "
            f"path=`{device_result.get('push_service_path')}`；"
            f"opencode_live 可用：{device_result.get('opencode_live_available')}",
            f"- push_service 清理：started_by_us={service_cleanup.get('started_by_us')} "
            f"clean={service_cleanup.get('clean')} stop={service_cleanup.get('stop')}",
            f"- Gateway 清理：started_by_us={cleanup.get('started_by_us')} clean={cleanup.get('clean')}",
            f"- 截图：{len(device_result.get('screenshots') or [])}，"
            f"手势：{len(device_result.get('gesture_log') or [])}，"
            f"raw pointer 长按：{len(device_result.get('raw_long_presses') or [])}，"
            f"探测：{len(device_result.get('probes') or [])}",
            "",
        ]
        if live:
            start = live.get("service_start") or {}
            stop_rec = live.get("service_stop") or {}
            t0 = live.get("t0") or {}
            t1 = live.get("t1") or {}
            t0_ev = t0.get("eval") or {}
            t1_ev = t1.get("eval") or {}
            cont = live.get("continuity") or {}
            stop_ev = (live.get("stop") or {}).get("eval") or {}
            lines += [
                "### OpenCode LIVE 持续验证",
                "",
                f"- sample={live.get('sample')} real={live.get('real')} "
                f"blocked={live.get('blocked')} blocked_reason=`{live.get('blocked_reason')}`",
                f"- service start：ok={start.get('ok')} pid={start.get('pid')} "
                f"allow_sample_included={start.get('allow_sample_included')} "
                f"out_dir=`{live.get('service_out_dir')}` "
                f"command=`{' '.join(start.get('command_display') or [])}`",
                f"- service stop：{stop_rec}",
                f"- events：total={live.get('events_total')} ok={live.get('events_ok')} "
                f"failed={live.get('events_failed')}",
                f"- snapshot t0：origin={(t0.get('snapshot_resolution') or {}).get('origin')} "
                f"summary={_compact_snapshot((t0.get('snapshot_resolution') or {}).get('summary'))}",
                f"- live_opencode_t0.png：topbar={t0.get('topbar_mode')} "
                f"checks={t0_ev.get('checks')} errors={t0_ev.get('errors')}",
                f"- live_opencode_t1.png：topbar={t1.get('topbar_mode')} gap={t1.get('gap_seconds')}s "
                f"checks={t1_ev.get('checks')} errors={t1_ev.get('errors')}",
                f"- snapshot t1：origin={(t1.get('snapshot_resolution') or {}).get('origin')} "
                f"summary={_compact_snapshot((t1.get('snapshot_resolution') or {}).get('summary'))}",
                f"- t0 metrics：ring={(t0_ev.get('metrics') or {}).get('ring_sweep', {}).get('sweep_pct')} "
                f"(expected {(t0_ev.get('metrics') or {}).get('expected_ring_sweep_pct')}), "
                f"provider_bw={((t0_ev.get('metrics') or {}).get('provider_label') or {}).get('bw')}, "
                f"week={((t0_ev.get('metrics') or {}).get('week_fill') or {}).get('segments_bright')}"
                f"/{(t0_ev.get('metrics') or {}).get('week_fill', {}).get('segments_total')} "
                f"(expected {(t0_ev.get('metrics') or {}).get('expected_week_segments')} seg)",
                f"- t1 metrics：ring={(t1_ev.get('metrics') or {}).get('ring_sweep', {}).get('sweep_pct')} "
                f"(expected {(t1_ev.get('metrics') or {}).get('expected_ring_sweep_pct')}), "
                f"provider_bw={((t1_ev.get('metrics') or {}).get('provider_label') or {}).get('bw')}, "
                f"week={((t1_ev.get('metrics') or {}).get('week_fill') or {}).get('segments_bright')}"
                f"/{(t1_ev.get('metrics') or {}).get('week_fill', {}).get('segments_total')} "
                f"(expected {(t1_ev.get('metrics') or {}).get('expected_week_segments')} seg)",
                f"- 持续心跳：ok={cont.get('ok')} checks={cont.get('checks')} "
                f"metrics={cont.get('metrics')}",
                f"- 停止回退：file=`{(live.get('stop') or {}).get('file')}` "
                f"topbar={(live.get('stop') or {}).get('topbar_mode')} "
                f"restored_demo={live.get('restored_demo')} "
                f"wait={(live.get('stop') or {}).get('wait_seconds')}s "
                f"checks={stop_ev.get('checks')} errors={stop_ev.get('errors')}",
                f"- live errors：{live.get('errors')}",
            ]
            if live.get("blocked_reason") or live.get("failure_events"):
                lines.append(f"- failure events：{live.get('failure_events')}")
                if live.get("log_tail"):
                    lines.append(f"- log tail：`{live.get('log_tail')}`")
            rounds = live.get("rounds") or []
            if rounds:
                lines += [
                    "",
                    "| 轮次 | ok | seq | provider/state | hero/week/eta | observed | sample | error |",
                    "| --- | --- | --- | --- | --- | --- | --- | --- |",
                ]
                for r in rounds:
                    lines.append(
                        f"| {r.get('tick', r.get('index', '—'))} | {r.get('ok')} | "
                        f"{r.get('seq', r.get('sequence', '—'))} | "
                        f"{r.get('provider')}/{r.get('state')} | "
                        f"{r.get('hero_left_pct')}/{r.get('week_left_pct')}/{r.get('eta_minutes')} | "
                        f"{r.get('observed_at') or r.get('ts') or r.get('observed_unix')} | "
                        f"{r.get('sample')} | {r.get('error') or r.get('rpc_error') or ''} |"
                    )
            lines.append("")
        about = device_result.get("about") or {}
        if about:
            ap = about.get("about_probe") or {}
            lines.append(
                f"- about_en：file=`{about.get('file')}` screen_probe={ap.get('ok')} "
                f"lang={((about.get('about_lang_probe') or {}).get('lang'))} "
                f"swipe_left_ignored={about.get('swipe_left_still_about')} "
                f"swipe_right_ignored={about.get('swipe_right_still_about')} "
                f"tap_back_sel={about.get('tap_return_selected_row')} "
                f"long_press_back_sel={about.get('long_press_return_selected_row')} "
                f"errors={about.get('errors')}"
            )
        about_zh = device_result.get("about_zh") or {}
        if about_zh:
            lines.append(
                f"- about_zh：file=`{about_zh.get('file')}` "
                f"lang={((about_zh.get('about_lang_probe') or {}).get('lang'))} "
                f"errors={about_zh.get('errors')}"
            )
        fin = device_result.get("final_checks") or {}
        if fin:
            det = fin.get("final_state_detected") or {}
            lines += [
                "",
                f"- final：file={fin.get('file')} checks={fin.get('checks')} "
                f"saved_checks={fin.get('saved_screenshot_checks')}",
                f"  - detected：screen={det.get('screen')} kind={det.get('kind')} phase={det.get('phase')} "
                f"green={det.get('green_pixels')} topbar={det.get('topbar_mode')} live={det.get('live')} "
                f"lang={det.get('lang')} ({det.get('lang_method')}) "
                f"large={det.get('large_type_evidence')} battery_ink={det.get('battery_indicator_ink')} "
                f"hub_row={det.get('hub_row_last_verified')}",
            ]
        lines += ["", "### 步骤", ""]
        steps = device_result.get("steps") or []
        if steps:
            lines += [
                "| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 | 错误 |",
                "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
            ]
            for step in steps:
                shots = ", ".join(f"`{s}`" for s in (step.get("screenshots") or [])) or "—"
                err = step.get("error") or ""
                if len(err) > 220:
                    err = err[:220] + "…"
                lines.append(
                    f"| `{step.get('name')}` | {step.get('required')} | {step.get('status')} | "
                    f"{step.get('elapsed_seconds')} | {len(step.get('gestures') or [])} | "
                    f"{len(step.get('raw_long_presses') or [])} | {shots} | {err} |"
                )
        else:
            lines.append("- 无。")
        failures = device_result.get("failures") or []
        warnings = device_result.get("warnings") or []
        lines += ["", "### 设备失败 / 警告", ""]
        if failures:
            lines += [f"- FAIL: `{f.get('step')}` {f.get('detail')}" for f in failures]
        else:
            lines.append("- 失败：无。")
        if warnings:
            lines += [f"- WARN: `{w.get('step')}` {w.get('detail')}" for w in warnings]
        else:
            lines.append("- 警告：无。")
        safety_viol = device_result.get("safety_zone_violations") or []
        lines += ["", "### 视觉安全区（[24,456]×[20,460]，像素阈值>40）", ""]
        if safety_viol:
            lines += [f"- FAIL: `{v.get('file')}` {v.get('violations')} bbox={v.get('bbox')}" for v in safety_viol]
        else:
            lines.append("- 全部设备截图安全区通过。")
        lines.append("")
    if analysis is not None:
        images = analysis.get("images") or []
        lines += ["## 设备截图", ""]
        lines += _image_table_v07(images) if images else ["- 无。"]
        lines += ["", "## 分析警告", ""]
        aw = analysis.get("warnings") or []
        lines += [f"- {w}" for w in aw] if aw else ["- 无。"]
        lines.append("")
    return "\n".join(lines)


def _compact_snapshot(summary: Any) -> dict[str, Any] | None:
    if not isinstance(summary, Mapping):
        return None
    return {
        k: summary.get(k) for k in (
            "provider", "state", "source", "raw_source", "sample", "sequence",
            "hero_left_pct", "weekly_left_pct", "eta_minutes", "observed_at",
        ) if k in summary
    }


# ---------------------------------------------------------------------------
# Self-test fixtures: real-reference synthetic frames + mock driver/service
# ---------------------------------------------------------------------------


class _NullLogger:
    def log(self, level: str, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def ok(self, message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        pass

    def fail(self, message: str) -> None:
        pass

    def close(self) -> None:
        pass


_REF_CACHE: dict[str, tuple[int, int, bytes] | None] = {}


def _load_ref(path: Path) -> tuple[int, int, bytes] | None:
    key = str(path)
    if key in _REF_CACHE:
        return _REF_CACHE[key]
    if not path.is_file():
        _REF_CACHE[key] = None
        return None
    try:
        _REF_CACHE[key] = q3.decode_png_rgb(path)
    except (OSError, q3.PngDecodeError):
        _REF_CACHE[key] = None
    return _REF_CACHE[key]


def _dim_green_topbar(rgb: bytes, alpha: float = 0.78, width: int = 480, height: int = 480) -> bytes:
    """Simulate OC3 breathing topbar at its lowest alpha over dark background."""
    buf = bytearray(rgb)
    bg = (10, 12, 15)
    for y in range(q6.TOPBAR_Y0, min(q6.TOPBAR_Y1, height)):
        for x in range(q6.TOPBAR_X0, min(q6.TOPBAR_X1, width)):
            o = (y * width + x) * 3
            r, g, b = buf[o], buf[o + 1], buf[o + 2]
            if q6._is_green(r, g, b):
                buf[o] = int(round(r * alpha + bg[0] * (1.0 - alpha)))
                buf[o + 1] = int(round(g * alpha + bg[1] * (1.0 - alpha)))
                buf[o + 2] = int(round(b * alpha + bg[2] * (1.0 - alpha)))
    return bytes(buf)


def synthetic_live_opencode_frame() -> bytes | None:
    """LIVE OPENCODE frame fixture captured from v0.7 device with mock 62%/70%.

    Falls back to the legacy v0.3 capture recolored green only when the v0.7
    fixture is absent (older probe geometry; self-test will report failures).
    """
    ref = _load_ref(V07_LIVE_REF)
    if ref is not None:
        _, _, rgb = ref
        live = bytearray(rgb)
        for y in range(456, 480):
            row = y * 480 * 3
            if any(live[row:row + 480 * 3]):
                live[row:row + 480 * 3] = b"\x00" * (480 * 3)
        return bytes(live)
    ref = _load_ref(V03_OPENCODE_REF)
    if ref is None:
        return None
    _, _, rgb = ref
    live = bytearray(q6._recolor_topbar_green(rgb, 480, 480))
    for y in range(456, 480):
        row = y * 480 * 3
        live[row:row + 480 * 3] = b"\x00" * (480 * 3)
    return bytes(live)


def _demo_main_rgb() -> bytes | None:
    ref = _load_ref(V07_DEMO_REF) or _load_ref(V06_QUICK_DEMO_REF)
    if ref is None:
        return None
    return ref[2]


def _codex_ref_rgb() -> bytes | None:
    ref = _load_ref(V07_CODEX_REF) or _load_ref(
        TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.6" / "quick" / "live_codex.png"
    )
    if ref is None:
        return None
    return ref[2]


def _mock_snapshot_payload() -> dict[str, Any]:
    if MOCK_OPENCODE_SNAPSHOT.is_file():
        try:
            data = json.loads(MOCK_OPENCODE_SNAPSHOT.read_text(encoding="utf-8"))
            if isinstance(data, Mapping):
                return dict(data)
        except (OSError, ValueError):
            pass
    return {
        "schema_version": 2, "protocol_version": "2.0", "provider": "opencode",
        "state": "normal", "agent_label": "OPENCODE", "source_id": "opencode-main",
        "source": "official", "raw_source": "opencode_go.usage",
        "snapshot_id": "opencode-normal-01", "sequence": 103,
        "observed_at": "2026-12-24T12:25:52Z", "expires_at": "2026-12-24T12:55:52Z",
        "utc_offset_minutes": 480, "clock_trust": {"trusted": True, "source": "system"},
        "master_window_id": "five_hour", "overage_pct": 0,
        "windows": [
            {"id": "five_hour", "role": "primary", "label": "5H", "minutes": 300,
             "used_pct": 38, "resets_at": "2026-12-24T15:31:00Z", "source": "official"},
            {"id": "seven_day", "role": "weekly", "label": "WK", "minutes": 10080,
             "used_pct": 30, "resets_at": "2026-12-27T16:00:00Z", "source": "official"},
        ],
        "pace": {"status": "cruise", "reliable": True, "eta_minutes": 41},
        "ledger": {}, "bridge": {},
    }


class MockTokenDialDriverV07(q6.MockTokenDialDriverV06):
    """qa_v06 mock driver + simulated LIVE freshness for v0.7 flow tests."""

    def __init__(self, out_dir: Path, *, initial: dict[str, Any] | None = None,
                 device_id: str = "mock-device-v07", app_version: str = "0.7.0",
                 clock: Any = time.monotonic) -> None:
        super().__init__(
            out_dir, initial=initial, device_id=device_id, app_version=app_version,
        )
        self.clock = clock
        self.demo_main_rgb = _demo_main_rgb()
        self.live_frame = synthetic_live_opencode_frame()
        self.push_history: list[dict[str, Any]] = []

    def push_live(self, summary: Mapping[str, Any], *, ttl: float = 0.35) -> None:
        now = self.clock()
        frame = self.live_frame or self._render_rgb()
        self.state["live_frame"] = frame
        self.state["live_until"] = now + float(ttl)
        self.state["live_snapshot"] = dict(summary)
        self.state["live"] = True
        self.push_history.append({
            "at": now, "ttl": float(ttl), "state": summary.get("state"),
            "hero_left_pct": summary.get("hero_left_pct"),
            "weekly_left_pct": summary.get("weekly_left_pct"),
        })

    def _live_active(self) -> bool:
        until = self.state.get("live_until")
        if until is None:
            return False
        if self.clock() < float(until) and self.state.get("live_frame") is not None:
            return True
        self.state["live_until"] = None
        self.state["live_frame"] = None
        self.state["live_snapshot"] = None
        self.state["live"] = False
        return False

    def _render_rgb(self) -> bytes:
        s = self.state
        power = q5.POWER_CYCLE[s["power"] % 4].lower() if "power" in s else "active"
        if power != "active":
            return q5.synthetic_frame(power=power)
        if s["screen"] == "main":
            if self._live_active():
                return s["live_frame"]
            if self._phase_name() == "normal" and self.demo_main_rgb is not None:
                return self.demo_main_rgb
            return q5.synthetic_frame(
                screen="main", lang=s["lang"], phase=self._phase_name(),
                large_type=bool(s["large_type"]), battery=s["battery"],
            )
        if s["screen"] == "about":
            return q6.synthetic_about_frame_v06(lang=s["lang"], live=False)
        return super()._render_rgb()


class MockPushServiceRunner:
    """In-process stand-in for PushServiceRunner used by --self-test only."""

    def __init__(
        self, driver: MockTokenDialDriverV07, snapshot_path: Path, snapshot: Mapping[str, Any],
        *, allow_sample_supported: bool = True, fail_mode: str | None = None,
        emit_sample: bool = True, tick_interval: float = 0.04, freshness_ttl: float = 0.35,
        snapshot_summary: Mapping[str, Any] | None = None,
    ) -> None:
        self.driver = driver
        self.snapshot_path = Path(snapshot_path)
        self.snapshot = dict(snapshot)
        self.allow_sample_supported = bool(allow_sample_supported)
        self.fail_mode = fail_mode
        self.emit_sample = bool(emit_sample)
        self.tick_interval = float(tick_interval)
        self.freshness_ttl = float(freshness_ttl)
        self.script = Path("mock://av_bridge/push_service.py")
        self.started = False
        self.stopped = False
        self.pid: int | None = None
        self.command: list[str] | None = None
        self.log_path: Path | None = None
        self.allow_sample_included = False
        self.allow_sample_requested = False
        self.max_ticks = 0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []
        self._exit_code: int | None = None
        self._summary = dict(snapshot_summary or summarize_snapshot(self.snapshot))
        self._base_sequence = int(self.snapshot.get("sequence") or 100)

    def available(self) -> bool:
        return True

    def discover_options(self) -> list[str]:
        opts = ["--source", "--interval", "--max-ticks", "--json", "--workspace", "--project", "--device-id"]
        if self.allow_sample_supported:
            opts.append("--allow-sample")
        return sorted(opts)

    def build_command(self, **kwargs: Any) -> dict[str, Any]:
        return build_push_service_command("python", self.discover_options(), **kwargs)

    def start(
        self, *, source: str = "opencode", interval: float = DEFAULT_INTERVAL,
        max_ticks: int = 6, allow_sample: bool = False, log_path: Path,
        json_output: bool = True, out_dir: Path | None = None,
    ) -> dict[str, Any]:
        self.command = ["python", "-m", "av_bridge.push_service", "--source", source,
                        "--interval", _fmt_number(interval), "--max-ticks", str(max_ticks), "--json"]
        self.out_dir = Path(out_dir) if out_dir is not None else None
        self.allow_sample_requested = bool(allow_sample)
        if allow_sample and not self.allow_sample_supported:
            return {
                "ok": False, "error": "push_service_allow_sample_unsupported",
                "command": self.command, "pid": None, "log_path": None,
                "allow_sample_requested": True, "allow_sample_included": False,
                "supported_options": self.discover_options(),
            }
        if allow_sample:
            self.command.append("--allow-sample")
        self.allow_sample_included = bool(allow_sample)
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_ticks = int(max_ticks)
        self.started = True
        self.pid = 424242
        self._exit_code = None
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return {
            "ok": True, "error": None, "command": list(self.command), "pid": self.pid,
            "log_path": str(self.log_path), "supported_options": self.discover_options(),
            "allow_sample_requested": self.allow_sample_requested,
            "allow_sample_included": self.allow_sample_included,
        }

    def _run(self) -> None:
        tick = 0
        while not self._stop_event.is_set() and tick < self.max_ticks:
            tick += 1
            if self.fail_mode:
                event = {
                    "tick": tick, "seq": self._base_sequence + tick, "ok": False,
                    "error": self.fail_mode, "rpc_ok": False, "sample": False,
                }
                with self._lock:
                    self._events.append(sanitize_service_event(event))
                self._exit_code = 1
                return
            summary = dict(self._summary)
            summary["sequence"] = self._base_sequence + tick
            summary["sample"] = bool(self.emit_sample)
            summary["complete"] = True
            event = {
                "tick": tick, "seq": summary["sequence"], "ok": True, "sent": True,
                "sample": bool(self.emit_sample), "snapshot_path": str(self.snapshot_path),
                "provider": summary.get("provider"), "state": summary.get("state"),
                "hero_left_pct": summary.get("hero_left_pct"),
                "week_left_pct": summary.get("weekly_left_pct"),
                "eta_minutes": summary.get("eta_minutes"),
                "observed_at": summary.get("observed_at"),
                "snapshot_source": summary.get("source"),
                "raw_source": summary.get("raw_source"),
                "snapshot": summary, "rpc": {"ok": True},
            }
            self.driver.push_live(summary, ttl=self.freshness_ttl)
            with self._lock:
                self._events.append(sanitize_service_event(event))
            if self._stop_event.wait(self.tick_interval):
                return
        self._exit_code = 0

    def poll(self) -> int | None:
        if self._thread is None:
            return self._exit_code
        if self._thread.is_alive():
            return None
        return self._exit_code

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def read_events(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._events]

    def read_raw_log(self, limit: int = 2000) -> str:
        return ""

    def stop(self) -> dict[str, Any]:
        if self.stopped:
            return {"stopped": True, "killed": True, "method": "already-stopped", "pid": self.pid}
        self.stopped = True
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self._exit_code = 0 if self._exit_code is None else self._exit_code
        return {"stopped": True, "killed": True, "method": "mock_stop", "pid": self.pid, "exit_code": 0}


def _mock_args_v07(**overrides: Any) -> argparse.Namespace:
    base = dict(
        long_press_hold=0.0, hold_settle=0.0, gesture_wait=0.0,
        quick=True, allow_sample=True, skip_expiry=False, about_zh=False,
        no_about_zh=True, force_v07=False, live_seconds=0.6, interval=0.05,
        live_gap_target=0.25, live_gap_min=0.2, live_expiry_wait=0.35,
        service_start_timeout=3.0, service_max_ticks=100,
        workspace=q3.DEFAULT_WORKSPACE, rel_project=q3.DEFAULT_PROJECT_REL,
        snapshot_json=None, push_service_script=None,
    )
    base.update(overrides)
    return argparse.Namespace(**base)


def _mock_result_v07() -> dict[str, Any]:
    return {
        "mode": "device", "status": "not-started", "steps": [],
        "screenshots": [], "gesture_log": [], "raw_pointer_log": [],
        "raw_long_presses": [], "probes": [], "capture_checks": {},
        "hub_alignments": [], "subpage_row_moves": [], "failures": [],
        "warnings": [], "about_nav": [], "live": {}, "allow_sample": True,
    }


def _run_mock_flow_e2e(
    tmp_path: Path, *, allow_sample: bool = True, fail_mode: str | None = None,
    emit_sample: bool | None = None,
) -> tuple[V07DeviceFlow, MockPushServiceRunner, MockTokenDialDriverV07, Exception | None]:
    """Run the v0.7 step flow against the mock driver + mock service."""
    out = tmp_path / "mock_flow"
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    snapshot = _mock_snapshot_payload()
    snapshot_path = out / "snapshot_opencode.json"
    snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    driver = MockTokenDialDriverV07(out, initial={
        "screen": "main", "lang": "en", "hub_row": 0, "phase_idx": 0,
    })
    runner = MockPushServiceRunner(
        driver, snapshot_path, snapshot, fail_mode=fail_mode,
        emit_sample=allow_sample if emit_sample is None else emit_sample,
    )
    args = _mock_args_v07(allow_sample=allow_sample, snapshot_json=str(snapshot_path))
    result = _mock_result_v07()
    result["allow_sample"] = allow_sample
    flow = V07DeviceFlow(
        driver, out=out, logs_dir=logs_dir, logger=_NullLogger(), args=args, result=result,
    )
    flow.service_runner = runner
    error: Exception | None = None
    try:
        run_device_flow_steps_v07(flow)
    except Exception as exc:  # noqa: BLE001 - recorded for assertions
        error = exc
    return flow, runner, driver, error


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------


def run_self_test() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        results.append((name, bool(condition), detail))
        print(f"[{'OK' if condition else 'FAIL'}] {name}" + (f" ({detail})" if detail and not condition else ""))

    # 1) Helpers / imports.
    check("qa_v03/v04/v05/v06 helpers importable", all(callable(getattr(mod, name, None)) for mod, names in (
        (q3, ("GatewaySession", "DeviceDriver", "decode_png_rgb", "sha256_file")),
        (q4, ("run_step",)),
        (q5, ("V05DeviceFlow", "extract_features", "synthetic_frame", "classify_phase")),
        (q6, ("V06DeviceFlow", "extract_features_v06", "evaluate_live_expiry", "step_about_en_v06")),
    ) for name in names))

    # 2) Version gate.
    gate_06 = check_version_supported("0.6.0")
    gate_07 = check_version_supported("0.7.0")
    gate_071 = check_version_supported("0.7.1")
    gate_010 = check_version_supported("0.10.0")
    gate_none = check_version_supported(None)
    gate_force = check_version_supported("0.6.0", force=True)
    check("version gate: <0.7 unsupported, >=0.7 supported, force overrides",
          gate_06["supported"] is False and gate_07["supported"] is True
          and gate_071["supported"] is True and gate_010["supported"] is True
          and gate_none["supported"] is False
          and gate_force["supported"] is True and gate_force["forced"] is True,
          f"{gate_06} {gate_07} {gate_force}")

    # 3) CLI parsing / default output path.
    args_st = parse_args(["--self-test"])
    check("parse --self-test", args_st.self_test is True)
    args_def = parse_args(["--device", "--tag", "final"])
    check("parse --device --tag final defaults",
          args_def.device is True and args_def.tag == "final"
          and args_def.live_seconds == 22.0 and args_def.interval == 4.0
          and args_def.allow_sample is False
          and resolve_output(args_def) == (DEFAULT_OUT_ROOT / "final").resolve())
    args_flags = parse_args([
        "--device", "--quick", "--allow-sample", "--skip-expiry", "--live-seconds", "20",
        "--interval", "5", "--device-id", "dev1", "--force",
    ])
    check("parse --quick/--allow-sample/--skip-expiry/--force",
          args_flags.quick is True and args_flags.allow_sample is True
          and args_flags.skip_expiry is True and args_flags.live_seconds == 20.0
          and args_flags.interval == 5.0 and args_flags.device_id == "dev1"
          and args_flags.force_v07 is True)

    # 4) push_service command construction.
    full_opts = q6.parse_push_options(
        "usage: push_service [-h] --source {opencode} [--interval S] [--max-ticks N] "
        "[--allow-sample] [--json] [--workspace DIR] [--project P] [--device-id ID] [--out DIR]\n"
    )
    cmd_real = build_push_service_command(
        "python", full_opts, source="opencode", interval=4.0, max_ticks=7,
        allow_sample=False, workspace=Path(r"D:\Mosaico\agent_vane_ws"),
        rel_project="projects/token_dial", device_id="dev123",
        out_dir=Path(r"C:\Windows\Temp\opencode\service_out"),
    )
    check("push_service command real mode",
          cmd_real["ok"] is True and "--source" in cmd_real["command"]
          and "opencode" in cmd_real["command"]
          and cmd_real["command"][cmd_real["command"].index("--interval") + 1] == "4"
          and cmd_real["command"][cmd_real["command"].index("--max-ticks") + 1] == "7"
          and "--json" in cmd_real["command"]
          and "--workspace" in cmd_real["command"]
          and "--project" in cmd_real["command"]
          and "--device-id" in cmd_real["command"]
          and "--out" in cmd_real["command"]
          and cmd_real["out_dir_included"] is True
          and "--allow-sample" not in cmd_real["command"]
          and cmd_real["allow_sample_included"] is False,
          str(cmd_real))
    cmd_sample = build_push_service_command(
        "python", full_opts, source="opencode", interval=4.0, max_ticks=7, allow_sample=True,
    )
    check("push_service command includes --allow-sample only when requested",
          cmd_sample["ok"] is True and "--allow-sample" in cmd_sample["command"]
          and cmd_sample["allow_sample_included"] is True
          and cmd_sample["allow_sample_requested"] is True,
          str(cmd_sample))
    minimal_opts = q6.parse_push_options("usage: push_service --source opencode --interval S\n")
    cmd_min = build_push_service_command("python", minimal_opts, source="opencode", max_ticks=4)
    check("push_service command reports missing required options",
          cmd_min["ok"] is False and "--max-ticks" in cmd_min["missing_required"],
          str(cmd_min))
    no_sample_opts = [o for o in full_opts if o != "--allow-sample"]
    cmd_nosample = build_push_service_command(
        "python", no_sample_opts, source="opencode", max_ticks=4, allow_sample=True,
    )
    check("push_service command flags unsupported --allow-sample",
          cmd_nosample["ok"] is True and cmd_nosample["allow_sample_included"] is False
          and cmd_nosample["allow_sample_supported"] is False,
          str(cmd_nosample))

    missing_runner = PushServiceRunner(
        python_exe="python", workspace=q3.DEFAULT_WORKSPACE,
        rel_project="projects/token_dial", env=os.environ.copy(),
        logger=_NullLogger(), script=Path(r"C:\nonexistent\push_service.py"),
    )
    miss_start = missing_runner.start(log_path=Path(r"C:\Windows\Temp\opencode\unused.log"))
    check("missing push_service returns structured FAIL (no exception)",
          missing_runner.available() is False and miss_start.get("ok") is False
          and miss_start.get("error") == "push_service_missing",
          str(miss_start))

    # 5) Event sanitization / redaction.
    dirty_event = {
        "tick": 1, "ok": False, "error": "http_401 Authorization: Bearer secret-token-abc",
        "cookie": "sid=supersecret", "token": "abc123", "provider": "opencode",
        "state": "normal", "hero": 62, "week": 70,
    }
    clean_event = sanitize_service_event(dirty_event)
    blob = json.dumps(clean_event, ensure_ascii=False)
    check("service event sanitizer drops secrets and redacts errors",
          "supersecret" not in blob and "secret-token-abc" not in blob
          and "abc123" not in blob and clean_event.get("ok") is False
          and "http_401" in str(clean_event.get("error")),
          blob)
    events_parsed = parse_service_events(
        '{"tick":1,"ok":true,"provider":"opencode","state":"normal","hero":62,"week":70}\n'
        'not json line\n'
    )
    check("service NDJSON parser ignores non-JSON lines",
          len(events_parsed) == 1 and events_parsed[0]["ok"] is True
          and events_parsed[0]["hero_left_pct"] == 62,
          str(events_parsed))
    codes = extract_error_codes([{"ok": False, "error": "missing_credentials"}], "")
    check("error code extraction keeps fixed code",
          codes == ["missing_credentials"], str(codes))
    oc2_event = sanitize_service_event({
        "tick": 2, "ts": "2026-12-22T10:00:04Z", "ok": True, "sent": True,
        "source": "opencode", "sequence": 103456, "provider": "opencode",
        "state": "normal", "hero_left_pct": 62, "week_left_pct": 70,
        "sample": False, "origin": "opencode_live_module", "status": 0,
        "error": None, "observed_unix": 1798000000, "fallback_error": None,
        "state_saved": True, "final": False,
    })
    check("OC2 push_service --json event fields preserved",
          oc2_event.get("ok") is True and oc2_event.get("tick") == 2
          and oc2_event.get("sequence") == 103456
          and oc2_event.get("hero_left_pct") == 62
          and oc2_event.get("week_left_pct") == 70
          and oc2_event.get("origin") == "opencode_live_module"
          and oc2_event.get("ts") == "2026-12-22T10:00:04Z",
          str(oc2_event))
    ev_summary = snapshot_summary_from_event_fields(oc2_event)
    check("snapshot summary built from OC2 tick fields",
          ev_summary is not None and ev_summary.get("complete") is True
          and ev_summary.get("provider") == "opencode"
          and ev_summary.get("hero_left_pct") == 62
          and ev_summary.get("weekly_left_pct") == 70
          and isinstance(ev_summary.get("observed_at"), str),
          str(ev_summary))
    check("auto max_ticks covers live_seconds at 4s interval",
          _compute_max_ticks(argparse.Namespace(service_max_ticks=0), 22.0, 4.0) >= 6
          and _compute_max_ticks(argparse.Namespace(service_max_ticks=0), 1.0, 0.05) >= 100,
          str(_compute_max_ticks(argparse.Namespace(service_max_ticks=0), 22.0, 4.0)))

    # 6) LIVE probes on real reference frames + synthetic opencode frame.
    demo_ref = _demo_main_rgb()
    live_opencode_rgb = synthetic_live_opencode_frame()
    live_codex_rgb = _codex_ref_rgb()
    if demo_ref is not None and live_opencode_rgb is not None and live_codex_rgb is not None:
        f_demo = q6.extract_features_v06(demo_ref, 480, 480)
        f_live_oc = q6.extract_features_v06(live_opencode_rgb, 480, 480)
        f_live_codex = q6.extract_features_v06(live_codex_rgb, 480, 480)
        f_dim = q6.extract_features_v06(_dim_green_topbar(live_opencode_rgb, 0.78), 480, 480)
        check("DEMO topbar cyan vs LIVE topbar green probes",
              f_demo["topbar_mode"] == "demo" and f_demo["topbar_cyan"] >= 60
              and f_live_oc["topbar_mode"] == "live" and f_live_oc["topbar_green"] >= 60
              and f_live_oc["topbar_cyan"] <= 40
              and f_live_codex["topbar_mode"] == "live",
              f"{f_demo['topbar_mode']} {f_live_oc['topbar_mode']} {f_live_codex['topbar_mode']}")
        check("breathing dimmed LIVE topbar (alpha 0.78) still detected as live",
              f_dim["topbar_mode"] == "live" and f_dim["topbar_green"] >= 60,
              f"{f_dim['topbar_mode']} green={f_dim['topbar_green']}")
        prov_oc = q6.provider_label_probe(live_opencode_rgb)
        prov_demo = q6.provider_label_probe(demo_ref)
        prov_codex = q6.provider_label_probe(live_codex_rgb)
        check("provider label widths: OPENCODE > CODEX, CLAUDE widest (v0.7)",
              OPCODE_PROVIDER_BW_MIN <= int(prov_oc.get("bw") or 0) <= OPCODE_PROVIDER_BW_MAX
              and int(prov_demo.get("bw") or 0) >= 115
              and 60 <= int(prov_codex.get("bw") or 0) <= 115
              and int(prov_oc.get("bw") or 0) > int(prov_codex.get("bw") or 0),
              f"{prov_oc} {prov_demo} {prov_codex}")
        w_demo = week_fill_probe(demo_ref)
        w_oc = week_fill_probe(live_opencode_rgb)
        w_codex = week_fill_probe(live_codex_rgb)
        check("week bar segments: DEMO 5, OPENCODE 7, CODEX 7",
              w_demo.get("segments_bright") == 5 and w_oc.get("segments_bright") == 7
              and w_codex.get("segments_bright") == 7,
              f"{w_demo.get('segments_bright')} {w_oc.get('segments_bright')} {w_codex.get('segments_bright')}")
        snap_mock = summarize_snapshot(_mock_snapshot_payload())
        snap_mock["sample"] = True
        ev_ok = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, snap_mock,
            baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE opencode evaluation accepts matching frame + snapshot",
              ev_ok["ok"] is True and ev_ok["checks"].get("provider_opencode")
              and ev_ok["checks"].get("ring_sweep_matches_hero")
              and ev_ok["checks"].get("week_bar_matches_snapshot"),
              f"{ev_ok['errors']} {ev_ok['checks']}")
        ev_demo = evaluate_live_opencode(
            demo_ref, f_demo, snap_mock, baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE evaluation rejects DEMO cyan frame",
              not ev_demo["ok"] and ev_demo["checks"].get("topbar_live") is False
              and ev_demo["checks"].get("provider_opencode") is False,
              f"{ev_demo['errors']}")
        ev_codex = evaluate_live_opencode(
            live_codex_rgb, f_live_codex, snap_mock, baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE evaluation rejects CODEX provider for opencode snapshot",
              not ev_codex["ok"] and ev_codex["checks"].get("provider_opencode") is False,
              f"{ev_codex['errors']}")
        bad_snap = dict(snap_mock)
        bad_snap["hero_left_pct"] = 10
        ev_bad_ring = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, bad_snap, baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE evaluation rejects snapshot/device hero mismatch",
              not ev_bad_ring["ok"] and ev_bad_ring["checks"].get("ring_sweep_matches_hero") is False,
              f"{ev_bad_ring['errors']}")
        local_snap = dict(snap_mock)
        local_snap["raw_source"] = "opencode_local_estimate"
        ev_local = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, local_snap, baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE evaluation rejects opencode_local_estimate snapshot",
              not ev_local["ok"] and ev_local["checks"].get("snapshot_not_local_estimate") is False,
              f"{ev_local['errors']}")
        nonofficial = dict(snap_mock)
        nonofficial["source"] = "demo"
        nonofficial["sample"] = False
        ev_nonoff = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, nonofficial, baseline_normal_rgb=demo_ref, sample=False,
        )
        check("LIVE real mode rejects non-official snapshot source",
              not ev_nonoff["ok"] and ev_nonoff["checks"].get("snapshot_provenance") is False,
              f"{ev_nonoff['errors']}")
        sample_unflagged = dict(snap_mock)
        sample_unflagged["sample"] = False
        ev_unflagged = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, sample_unflagged, baseline_normal_rgb=demo_ref, sample=True,
        )
        check("LIVE sample mode requires explicit sample flag",
              not ev_unflagged["ok"] and ev_unflagged["checks"].get("snapshot_provenance") is False,
              f"{ev_unflagged['errors']}")
        # Real mode accepts an official opencode snapshot (source=official, sample=False).
        real_snap = dict(snap_mock)
        real_snap["sample"] = False
        ev_real = evaluate_live_opencode(
            live_opencode_rgb, f_live_oc, real_snap, baseline_normal_rgb=demo_ref, sample=False,
        )
        check("LIVE real mode accepts official snapshot + matching frame",
              ev_real["ok"] is True, f"{ev_real['errors']}")

        # 7) Continuity + stop fallback decisions.
        cont_ok = evaluate_live_continuity(
            ev_ok, ev_ok, gap_seconds=16.2, min_gap=16.0,
            service_alive_at_t1=True, new_success_ticks=2, snapshot_refreshed=True,
        )
        cont_short = evaluate_live_continuity(
            ev_ok, ev_ok, gap_seconds=15.9, min_gap=16.0,
            service_alive_at_t1=True, new_success_ticks=2, snapshot_refreshed=True,
        )
        cont_t1_demo = evaluate_live_continuity(
            ev_ok, ev_demo, gap_seconds=16.2, min_gap=16.0,
            service_alive_at_t1=True, new_success_ticks=2, snapshot_refreshed=True,
        )
        cont_dead = evaluate_live_continuity(
            ev_ok, ev_ok, gap_seconds=16.2, min_gap=16.0,
            service_alive_at_t1=False, new_success_ticks=0, snapshot_refreshed=False,
        )
        check("continuity: >16s + both live + heartbeats passes",
              cont_ok["ok"] is True, f"{cont_ok['errors']}")
        check("continuity rejects <=16s gap", cont_short["ok"] is False
              and cont_short["checks"].get("gap_exceeds_min") is False)
        check("continuity rejects t1 DEMO", cont_t1_demo["ok"] is False
              and cont_t1_demo["checks"].get("t1_topbar_live") is False)
        check("continuity rejects dead service / no heartbeat evidence",
              cont_dead["ok"] is False and cont_dead["checks"].get("service_alive_at_t1") is False
              and cont_dead["checks"].get("heartbeat_evidence") is False)
        stop_ok = evaluate_stop_demo(
            demo_ref, f_demo, live_rgb=live_opencode_rgb, baseline_normal_rgb=demo_ref,
        )
        stop_bad = evaluate_stop_demo(
            live_opencode_rgb, f_live_oc, live_rgb=live_opencode_rgb, baseline_normal_rgb=demo_ref,
        )
        check("stop fallback accepts DEMO NORMAL/64%/CLAUDE CODE",
              stop_ok["ok"] is True, f"{stop_ok['errors']}")
        check("stop fallback rejects still-LIVE frame",
              stop_bad["ok"] is False and stop_bad["checks"].get("topbar_demo_cyan") is False,
              f"{stop_bad['errors']}")
    else:
        check("v0.3/v0.6 reference screenshots present for v0.7 probes", False,
              f"demo={demo_ref is not None} opencode={live_opencode_rgb is not None} codex={live_codex_rgb is not None}")

    # 8) Cleanup logic: kill our own spawned process tree, idempotent stop.
    try:
        child = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        kill_rec = terminate_process_tree(child, timeout=5.0)
        kill_rec2 = terminate_process_tree(child, timeout=5.0)
        check("cleanup kills our own PID tree and is idempotent",
              kill_rec.get("killed") is True and child.poll() is not None
              and kill_rec2.get("method") == "already-exited",
              f"{kill_rec} {kill_rec2}")
    except OSError as error:
        check("cleanup kills our own PID tree and is idempotent", False, str(error))
    no_service_cleanup = cleanup_service_runner(None)
    check("cleanup_service_runner(None) clean no-op",
          no_service_cleanup.get("clean") is True and no_service_cleanup.get("started_by_us") is False)

    # 9) Mock ABOUT flow via qa_v06 step (regression on mock driver).
    temp_root = Path(r"C:\Windows\Temp\opencode")
    if not temp_root.is_dir():
        temp_root = Path(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(prefix="qa_v07_selftest_", dir=str(temp_root)) as tmp:
        tmp_path = Path(tmp)
        d_about = MockTokenDialDriverV07(tmp_path / "about", initial={
            "screen": "main", "lang": "en", "hub_row": 0, "phase_idx": 0,
        })
        flow_about = V07DeviceFlow(
            d_about, out=tmp_path / "about", logs_dir=tmp_path / "about" / "logs",
            logger=_NullLogger(), args=_mock_args_v07(), result=_mock_result_v07(),
        )
        info_about = q6.step_about_en_v06(flow_about)
        check("mock ABOUT EN flow (qa_v06 step on v0.7 mock driver)",
              info_about.get("errors") == []
              and flow_about.result["capture_checks"]["about.png"]["screen"] == "about"
              and flow_about.result["capture_checks"]["about.png"]["lang"] == "en"
              and (tmp_path / "about" / "about.png").is_file(),
              str(info_about.get("errors")))

        # 10) Full mock flow E2E with allow-sample (clearly marked sample).
        flow_s, runner_s, driver_s, err_s = _run_mock_flow_e2e(tmp_path, allow_sample=True)
        live_s = flow_s.result.get("live") or {}
        steps_s = {s["name"]: s for s in flow_s.result.get("steps") or []}
        check("mock full flow (--allow-sample) completes without step failures",
              err_s is None and not flow_s.result.get("failures")
              and all(s.get("status") == "pass" for s in steps_s.values()),
              f"err={err_s} failures={flow_s.result.get('failures')} "
              f"steps={ {k: v.get('status') for k, v in steps_s.items()} }")
        check("mock full flow records sample=true / real=false / real=false honesty",
              live_s.get("sample") is True and live_s.get("real") is False
              and live_s.get("blocked") is False
              and (live_s.get("service_start") or {}).get("allow_sample_included") is True,
              f"sample={live_s.get('sample')} real={live_s.get('real')} blocked={live_s.get('blocked')}")
        check("mock full flow captures t0/t1 LIVE + continuity + stop DEMO",
              ((live_s.get("t0") or {}).get("eval") or {}).get("ok") is True
              and ((live_s.get("t1") or {}).get("eval") or {}).get("ok") is True
              and (live_s.get("continuity") or {}).get("ok") is True
              and ((live_s.get("stop") or {}).get("eval") or {}).get("ok") is True
              and (tmp_path / "mock_flow" / "live_opencode_t0.png").is_file()
              and (tmp_path / "mock_flow" / "live_opencode_t1.png").is_file()
              and (tmp_path / "mock_flow" / "after_stop_demo.png").is_file(),
              f"live={live_s.get('errors')} cont={(live_s.get('continuity') or {}).get('errors')} "
              f"stop={((live_s.get('stop') or {}).get('eval') or {}).get('errors')}")
        check("mock full flow final DEMO EN NORMAL + service stopped",
              ((flow_s.result.get("final_checks") or {}).get("checks") or {}).get("topbar_demo") is True
              and ((flow_s.result.get("final_checks") or {}).get("saved_screenshot_checks") or {}).get("screen_main") is True
              and runner_s.stopped is True and driver_s.state.get("live_until") is None,
              f"final={flow_s.result.get('final_checks', {}).get('checks')} stopped={runner_s.stopped}")

        # 11) Real collection failure (missing credentials) must block honestly.
        flow_f, runner_f, _driver_f, err_f = _run_mock_flow_e2e(
            tmp_path / "fail", allow_sample=False, fail_mode="missing_credentials",
        )
        live_f = flow_f.result.get("live") or {}
        check("mock real failure blocks with error code (no fake PASS)",
              err_f is None
              and live_f.get("blocked") is True
              and "missing_credentials" in str(live_f.get("blocked_reason"))
              and live_f.get("sample") is False and live_f.get("real") is False
              and live_f.get("ok") is not True
              and not (tmp_path / "fail" / "mock_flow" / "live_opencode_t0.png").exists()
              and any("LIVE OpenCode blocked" in (f.get("detail") or "")
                      for f in flow_f.result.get("failures") or []),
              f"blocked={live_f.get('blocked')} reason={live_f.get('blocked_reason')} "
              f"failures={flow_f.result.get('failures')}")

        # 12) Sample event without --allow-sample must be rejected (no impersonation).
        flow_ns, _runner_ns, _driver_ns, _err_ns = _run_mock_flow_e2e(
            tmp_path / "nosample", allow_sample=False, fail_mode=None, emit_sample=True,
        )
        live_ns = flow_ns.result.get("live") or {}
        check("mock sample event without --allow-sample blocked honestly",
              live_ns.get("blocked") is True
              and live_ns.get("blocked_reason") == "sample_snapshot_without_allow_sample"
              and live_ns.get("sample") is False and live_ns.get("real") is False,
              f"blocked={live_ns.get('blocked')} reason={live_ns.get('blocked_reason')}")

    # 13) Source detection (missing project has no v0.6 firmware markers; bridge
    #     module presence reflects the parallel OC1/OC2 files on disk).
    det = detect_v07_source(Path(r"C:\nonexistent-token-dial-project"))
    expected_supported = (
        DEFAULT_PUSH_SERVICE_SCRIPT.is_file() and DEFAULT_OPENCODE_LIVE_SCRIPT.is_file()
    )
    check("detect_v07_source missing project reports no firmware markers",
          det["supported"] is expected_supported
          and (det.get("v06_detection") or {}).get("markers") == []
          and isinstance(det.get("missing_required"), list),
          str(det)[:300])

    failed_results = [r for r in results if not r[1]]
    print(f"\n[{'OK' if not failed_results else 'FAIL'}] self-test: "
          f"{len(results) - len(failed_results)}/{len(results)} passed")
    return 0 if not failed_results else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Token Dial v0.7 QA harness: real OpenCode LIVE continuous "
                    "verification via resident push_service + stop fallback + "
                    "ABOUT/final DEMO regression.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/qa_v07.py --self-test\n"
               "  python tools/qa_v07.py --device --tag final\n"
               "  python tools/qa_v07.py --device --quick --tag quick\n"
               "  python tools/qa_v07.py --device --allow-sample --tag sample-flow\n"
               "  python tools/qa_v07.py --device --live-seconds 22 --interval 4 --skip-expiry --tag fast\n"
               "\nReal runs require OpenCode credentials on the host; if OC1/OC2 cannot "
               "collect official usage the run is recorded as FAIL/blocked (never a fake PASS). "
               "--allow-sample is only for flow self-test and is marked sample=true. "
               "No restart, flash or direct serial access is performed; cleanup only stops "
               "this run's own push_service PID tree and Gateway client PID tree.\n",
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, default=None, help="output evidence directory")
    target.add_argument("--tag", default=None, help="output under evidence/firmware/v0.7/<tag>")
    parser.add_argument("--device", action="store_true", help="run v0.7 device flow (default)")
    parser.add_argument("--self-test", action="store_true", help="run static + mock unit tests only")
    parser.add_argument("--quick", action="store_true",
                        help="device: skip optional ABOUT ZH (core LIVE flow still runs)")
    parser.add_argument("--allow-sample", action="store_true",
                        help="explicitly allow sample flow self-test (marked sample=true; never real acceptance)")
    parser.add_argument("--skip-expiry", action="store_true",
                        help="skip dedicated after_stop_demo.png wait/capture (final step still waits for DEMO)")
    parser.add_argument("--force-v07", "--force", dest="force_v07", action="store_true",
                        help="run v0.7 device flow even if app_version < 0.7.0")
    parser.add_argument("--live-seconds", type=float, default=DEFAULT_LIVE_SECONDS,
                        help="target LIVE heartbeat coverage seconds (default 22)")
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL,
                        help="push_service --interval seconds (default 4)")
    parser.add_argument("--live-gap-target", type=float, default=DEFAULT_LIVE_GAP_TARGET,
                        help="seconds between t0 and t1 captures (default 16.5)")
    parser.add_argument("--live-gap-min", type=float, default=DEFAULT_LIVE_GAP_MIN,
                        help="minimum acceptable t1-t0 gap (default 16.0; must exceed 15s freshness)")
    parser.add_argument("--live-expiry-wait", type=float, default=DEFAULT_EXPIRY_WAIT,
                        help="seconds after service stop before DEMO fallback check (default 16.5)")
    parser.add_argument("--service-start-timeout", type=float, default=DEFAULT_SERVICE_START_TIMEOUT,
                        help="max seconds to wait for first successful tick / LIVE (default 15)")
    parser.add_argument("--service-max-ticks", type=int, default=0,
                        help="override push_service --max-ticks (default auto from --live-seconds/--interval)")
    parser.add_argument("--about-zh", action="store_true", help="also run optional Chinese ABOUT capture")
    parser.add_argument("--no-about-zh", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--snapshot-json", type=Path, default=None,
                        help="optional explicit snapshot_opencode.json to compare with device pixels")
    parser.add_argument("--push-service-script", type=Path, default=None,
                        help="override bridge/av_bridge/push_service.py path (debug)")
    parser.add_argument("--device-id", default=None,
                        help=f"device id (default auto; known board: {q3.DEFAULT_DEVICE_ID})")
    parser.add_argument("--workspace", type=Path, default=q3.DEFAULT_WORKSPACE,
                        help="agent_vane_ws workspace dir")
    parser.add_argument("--project", default=q3.DEFAULT_PROJECT_REL,
                        help="project path relative to workspace (or absolute)")
    parser.add_argument("--iris-python", type=Path, default=None, help="ESP-Iris host venv python")
    parser.add_argument("--iris-script", type=Path, default=None, help="esp_iris.py tool path")
    parser.add_argument("--reference-image", type=Path, default=None,
                        help="optional baseline PNG for analysis diff")
    parser.add_argument("--screenshot-method", choices=["ctl", "mosaico"], default="ctl",
                        help="device frame capture path (default ctl)")
    parser.add_argument("--gesture-wait", type=float, default=1.2,
                        help="seconds after each gesture (default 1.2)")
    parser.add_argument("--gateway-timeout", type=float, default=45.0)
    parser.add_argument("--device-timeout", type=float, default=25.0)
    parser.add_argument("--cleanup-wait", type=float, default=42.0)
    parser.add_argument("--long-press-hold", type=float, default=0.95,
                        help="wall-clock hold between raw pointer phase0 down/phase2 up")
    parser.add_argument("--hold-settle", type=float, default=0.7,
                        help="seconds after raw pointer up before next probe/capture")
    args = parser.parse_args(argv)
    if not (0.0 < args.interval < 15.0):
        parser.error("--interval must be > 0 and < 15 seconds (device freshness window is 15s)")
    if args.live_gap_min < 0.0 or args.live_gap_target < 0.0:
        parser.error("--live-gap-min/--live-gap-target must be >= 0")
    return args


def resolve_output(args: argparse.Namespace) -> Path:
    if args.out is not None:
        return args.out.expanduser().resolve()
    if args.tag:
        return (DEFAULT_OUT_ROOT / args.tag).resolve()
    return (DEFAULT_OUT_ROOT / time.strftime("%Y%m%d-%H%M%S")).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.self_test:
        return run_self_test()

    do_device = bool(args.device)
    if not do_device:
        do_device = True  # v0.7 harness is device-centric by default

    out = resolve_output(args)
    out.mkdir(parents=True, exist_ok=True)
    logger = q3.Logger(out / "run.log")
    started_at = q3.iso_now()
    started = time.monotonic()

    workspace = args.workspace.expanduser().resolve()
    project_arg = Path(args.project)
    project = project_arg if project_arg.is_absolute() else (workspace / project_arg)
    try:
        rel_project = project.resolve().relative_to(workspace).as_posix()
    except ValueError:
        rel_project = str(project)
    args.workspace = workspace
    args.rel_project = rel_project
    python_exe = q3.find_python()
    iris_python = q3.locate_iris_python(args.iris_python)
    iris_script = args.iris_script or (
        workspace / "submodule" / "esp-mosaico-utils" / "ESP-Iris" / "components"
        / "esp_iris" / "tools" / "esp_iris.py"
    )
    env, env_info = q3.build_environment(workspace, include_cc=False)

    logger.info(f"Token Dial v0.7 QA harness v{VERSION} -> {out}")
    logger.info(
        f"workspace={workspace} project={rel_project} device={do_device} quick={args.quick} "
        f"allow_sample={args.allow_sample} skip_expiry={args.skip_expiry} "
        f"live_seconds={args.live_seconds} interval={args.interval}"
    )
    logger.info(f"python={python_exe} iris_python={iris_python} iris_script={iris_script}")
    q3._write_json(out / "environment.json", {
        "generated_at": q3.iso_now(),
        "platform": sys.platform,
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "mosaico_python": python_exe,
        "iris_python": str(iris_python),
        "iris_script": str(iris_script),
        "workspace": str(workspace),
        "project": rel_project,
        "project_dir": str(project),
        "push_service_script": str(DEFAULT_PUSH_SERVICE_SCRIPT),
        "push_service_present": DEFAULT_PUSH_SERVICE_SCRIPT.is_file(),
        "opencode_live_script": str(DEFAULT_OPENCODE_LIVE_SCRIPT),
        "opencode_live_present": DEFAULT_OPENCODE_LIVE_SCRIPT.is_file(),
        "env": env_info,
    })

    device_result: dict[str, Any] | None = None
    analysis_result: dict[str, Any] | None = None
    fatal_failures: list[dict[str, Any]] = []
    run_report: dict[str, Any] = {}
    try:
        if do_device:
            if not iris_python.is_file():
                msg = f"ESP-Iris python runtime not found: {iris_python}"
                logger.fail(msg)
                device_result = {
                    "mode": "device", "status": "failed", "skipped": True,
                    "reason": msg, "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                    "service_cleanup": {"started_by_us": False, "clean": True},
                    "live": {},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            elif not iris_script.is_file():
                msg = f"esp_iris.py not found: {iris_script}"
                logger.fail(msg)
                device_result = {
                    "mode": "device", "status": "failed", "skipped": True,
                    "reason": msg, "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                    "service_cleanup": {"started_by_us": False, "clean": True},
                    "live": {},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            else:
                device_result = run_device_v07(
                    args, out, workspace, project, rel_project, env, python_exe,
                    iris_python, iris_script, logger,
                )
        try:
            analysis_result = run_analysis_v07(out, args.reference_image, logger, device_result)
            logger.ok(f"analysis written: {out / 'analysis.json'}")
        except Exception as error:  # noqa: BLE001 - keep cleanup / run report alive
            logger.fail(f"analysis failed: {type(error).__name__}: {error}")
            analysis_result = None
    finally:
        live = (device_result or {}).get("live") or {}
        if device_result is not None:
            for failure in device_result.get("failures") or []:
                fatal_failures.append({"stage": "device", **failure})
            cleanup = device_result.get("cleanup") or {}
            if cleanup.get("started_by_us") and not cleanup.get("clean"):
                fatal_failures.append({"stage": "gateway-cleanup", "detail": "gateway cleanup not clean"})
            service_cleanup = device_result.get("service_cleanup") or {}
            if service_cleanup.get("started_by_us") and not service_cleanup.get("clean"):
                fatal_failures.append({"stage": "service-cleanup", "detail": "push_service cleanup not clean"})
            if device_result.get("status") != "completed":
                fatal_failures.append({
                    "stage": "device-status",
                    "detail": f"status={device_result.get('status')} "
                              f"reason={device_result.get('reason')}",
                })
        device_summary = None
        if device_result is not None:
            device_summary = {
                "status": device_result.get("status"),
                "skipped": bool(device_result.get("skipped")),
                "reason": device_result.get("reason"),
                "device_id": device_result.get("device_id"),
                "app_version": (device_result.get("device_info") or {}).get("app_version"),
                "firmware_sha256": (device_result.get("device_info") or {}).get("firmware_sha256"),
                "quick": bool(device_result.get("quick")),
                "allow_sample": bool(device_result.get("allow_sample")),
                "screenshots": len(device_result.get("screenshots") or []),
                "missing_required_screenshots": device_result.get("missing_required_screenshots") or [],
                "steps": len(device_result.get("steps") or []),
                "failed_steps": [s.get("name") for s in (device_result.get("steps") or []) if not s.get("ok")],
                "gestures": len(device_result.get("gesture_log") or []),
                "raw_long_presses": len(device_result.get("raw_long_presses") or []),
                "probes": len(device_result.get("probes") or []),
                "failures": device_result.get("failures") or [],
                "warnings": device_result.get("warnings") or [],
                "safety_zone_violations": device_result.get("safety_zone_violations") or [],
                "live": {
                    "sample": live.get("sample"),
                    "real": live.get("real"),
                    "blocked": live.get("blocked"),
                    "blocked_reason": live.get("blocked_reason"),
                    "activated": live.get("activated"),
                    "continuous_live": live.get("continuous_live"),
                    "restored_demo": live.get("restored_demo"),
                    "ok": live.get("ok"),
                    "errors": live.get("errors") or [],
                    "service_available": live.get("service_available"),
                    "service_script": live.get("service_script"),
                    "service_start": live.get("service_start"),
                    "service_stop": live.get("service_stop"),
                    "t0_checks": ((live.get("t0") or {}).get("eval") or {}).get("checks"),
                    "t1_checks": ((live.get("t1") or {}).get("eval") or {}).get("checks"),
                    "continuity_checks": (live.get("continuity") or {}).get("checks"),
                    "continuity_metrics": (live.get("continuity") or {}).get("metrics"),
                    "stop_checks": ((live.get("stop") or {}).get("eval") or {}).get("checks"),
                } if live else None,
                "about": {
                    "ok": (device_result.get("about") or {}).get("errors") == [],
                    "errors": (device_result.get("about") or {}).get("errors") or [],
                } if device_result.get("about") else None,
                "about_zh": {
                    "ok": (device_result.get("about_zh") or {}).get("errors") == [],
                    "errors": (device_result.get("about_zh") or {}).get("errors") or [],
                } if device_result.get("about_zh") else None,
                "final_state": device_result.get("final_state"),
                "service_cleanup": device_result.get("service_cleanup"),
                "cleanup_clean": (device_result.get("cleanup") or {}).get("clean"),
                "gateway_started": (device_result.get("cleanup") or {}).get("started_by_us"),
            }
        analysis_summary = None
        if analysis_result is not None:
            images = analysis_result.get("images") or []
            analysis_summary = {
                "images": len(images),
                "device_images": sum(1 for i in images if i.get("category") == "device"),
                "safety_zone_violations": analysis_result.get("safety_zone_violations") or [],
                "warnings": analysis_result.get("warnings") or [],
                "analysis_json": str(out / "analysis.json"),
                "summary_md": str(out / "summary.md"),
            }
        run_ok = len(fatal_failures) == 0
        sample_mode = bool(live.get("sample")) if live else False
        finished_at = q3.iso_now()
        elapsed = round(time.monotonic() - started, 2)
        rerun = (
            f'python "{SCRIPT_PATH}"'
            + (f' --out "{out}"' if args.out else (f' --tag "{args.tag}"' if args.tag else ""))
            + " --device"
            + (" --quick" if args.quick else "")
            + (" --allow-sample" if args.allow_sample else "")
            + (" --skip-expiry" if args.skip_expiry else "")
            + (f" --live-seconds {args.live_seconds:g}" if args.live_seconds != DEFAULT_LIVE_SECONDS else "")
            + (f" --interval {args.interval:g}" if args.interval != DEFAULT_INTERVAL else "")
            + (" --force-v07" if args.force_v07 else "")
            + (" --about-zh" if args.about_zh else "")
        ).strip()
        run_report = {
            "tool": "token_dial/tools/qa_v07.py",
            "version": VERSION,
            "started_at": started_at,
            "finished_at": finished_at,
            "elapsed_seconds": elapsed,
            "out": str(out),
            "args": {
                "device": do_device,
                "quick": bool(args.quick),
                "allow_sample": bool(args.allow_sample),
                "skip_expiry": bool(args.skip_expiry),
                "force_v07": bool(args.force_v07),
                "live_seconds": args.live_seconds,
                "interval": args.interval,
                "live_gap_target": args.live_gap_target,
                "live_gap_min": args.live_gap_min,
                "live_expiry_wait": args.live_expiry_wait,
                "service_start_timeout": args.service_start_timeout,
                "service_max_ticks": args.service_max_ticks,
                "about_zh": bool(args.about_zh),
                "device_id": args.device_id,
                "tag": args.tag,
                "snapshot_json": str(args.snapshot_json) if args.snapshot_json else None,
            },
            "ok": run_ok,
            "sample": sample_mode,
            "real_opencode": bool(live.get("real")) if live else False,
            "acceptance": (
                "sample-only-not-real" if sample_mode
                else ("real-opencode" if (live.get("real") if live else False) else "not-accepted")
            ),
            "fatal_failures": fatal_failures,
            "device": device_summary,
            "analysis": analysis_summary,
            "rerun": rerun,
        }
        q3._write_json(out / "run.json", run_report)
        summary = build_summary_md_v07(analysis_result, device_result, run_report)
        (out / "summary.md").write_text(summary, encoding="utf-8")
        logger.info(
            f"run finished in {elapsed}s ok={run_ok} "
            f"device={(device_summary or {}).get('status')} "
            f"sample={sample_mode} real={bool(live.get('real')) if live else False}"
        )
        logger.close()
    return 0 if run_report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
