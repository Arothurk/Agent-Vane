#!/usr/bin/env python3
"""Final deliverables audit for token_dial v0.2.

Verifies inventory, JSON validity, mock schema conformance, prototype audit,
external-link hygiene and brand constraints. Writes:
    evidence/verification/deliverables-audit.json
Exit code 0 = all checks passed.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence" / "verification" / "deliverables-audit.json"
report: dict = {"version": "0.2.0", "checks": {}, "failures": []}


def check(name: str, ok: bool, detail=None):
    report["checks"][name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        report["failures"].append(f"{name}: {detail}")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# 1. Docs / inventory
docs = sorted(p.name for p in (ROOT / "docs").glob("*") if p.is_file())
required_docs = [
    "DESIGN_BRIEF.md", "DECISIONS.md", "design-spec.md", "research-and-copy.md",
    "technical-spec.md", "feature-settings-v2.md", "hardware-fusion.md",
    "hardware-capability-matrix.json", "bridge-protocol-v2.md", "copy-matrix.json",
]
check("required_docs", all(d in docs for d in required_docs), {"found": len(docs), "missing": [d for d in required_docs if d not in docs]})
check("readme", (ROOT / "README.md").is_file(), (ROOT / "README.md").stat().st_size)
check("prototype_file", (ROOT / "prototype/index.html").is_file(), (ROOT / "prototype/index.html").stat().st_size)

# 2. JSON validity
json_files = sorted(list((ROOT / "mock").glob("*.json")) + list((ROOT / "docs").glob("*.json")) + [ROOT / "design/tokens.json"])
json_errors = []
for p in json_files:
    try:
        load(p)
    except Exception as exc:  # noqa: BLE001
        json_errors.append(f"{p.name}: {exc}")
check("json_parse", not json_errors, {"files": len(json_files), "errors": json_errors[:5]})

# 3. Mock schema conformance (snapshots)
schema = load(ROOT / "mock/schema.json")
snapshots = sorted((ROOT / "mock").glob("snapshot_*.json"))
schema_result = {"snapshots": len(snapshots), "valid": 0, "errors": []}
try:
    from jsonschema import Draft202012Validator, FormatChecker
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for p in snapshots:
        data = load(p)
        errs = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if errs:
            schema_result["errors"].append(f"{p.name}: {errs[0].message}")
        else:
            schema_result["valid"] += 1
except Exception as exc:  # noqa: BLE001
    schema_result["errors"].append(f"jsonschema unavailable/error: {exc}")
check("mock_schema", len(snapshots) == 9 and schema_result["valid"] == 9 and not schema_result["errors"], schema_result)

# 4. Mock semantic spot checks
normal = load(ROOT / "mock/snapshot_claude_normal.json")
wins = {w["id"]: w for w in normal.get("windows", [])}
check("mock_normal_values",
      wins.get("five_hour", {}).get("used_pct") == 36
      and wins.get("seven_day", {}).get("used_pct") == 59
      and normal.get("observed_at", "").startswith("2026-12-24T12:25:52"),
      {"observed_at": normal.get("observed_at"), "windows": {k: v.get("used_pct") for k, v in wins.items()}})
stale = load(ROOT / "mock/snapshot_stale.json")
check("mock_stale_age", int(stale.get("stale", {}).get("age_s", 0)) > 1800, {"age_s": stale.get("stale", {}).get("age_s")})
opencode_ok = (
    (ROOT / "mock/snapshot_opencode_normal.json").exists()
    and schema["properties"]["provider"]["enum"].count("opencode") == 1
    and schema["properties"]["agent_label"]["enum"].count("OPENCODE") == 1
    and "opencode_go.usage" in schema["properties"]["raw_source"]["enum"]
)
if opencode_ok:
    oc = load(ROOT / "mock/snapshot_opencode_normal.json")
    ocw = {w["id"]: w for w in oc.get("windows", [])}
    opencode_ok = (
        oc.get("provider") == "opencode" and oc.get("agent_label") == "OPENCODE"
        and len(ocw) == 3 and ocw.get("five_hour", {}).get("used_pct") == 38
        and ocw.get("seven_day", {}).get("used_pct") == 30
        and ocw.get("extra_monthly", {}).get("role") == "extra"
    )
check("mock_opencode_source", opencode_ok, {"has_snapshot": (ROOT / "mock/snapshot_opencode_normal.json").exists()})
power = load(ROOT / "mock/device_power_example.json")
check("mock_power_examples", bool(power), {"keys": list(power)[:8]})

# 5. Prototype hygiene
html = (ROOT / "prototype/index.html").read_text(encoding="utf-8")
ext_src = re.findall(r'(?:src|href)=["\'](?:https?:)?//', html)
ext_css = re.findall(r'url\(["\']?https?://', html)
check("prototype_no_external", not ext_src and not ext_css, {"src_href": len(ext_src), "css": len(ext_css)})
fonts_ref = re.findall(r'url\(["\']?([^)"\']+\.ttf)["\']?\)', html)
missing_fonts = [f for f in fonts_ref if not (ROOT / "prototype" / f).resolve().exists()]
check("prototype_fonts_exist", bool(fonts_ref) and not missing_fonts, {"referenced": fonts_ref, "missing": missing_fonts})
for token in ["l1Provider", "LIVE 20:25", "14:02:11"]:
    check(f"prototype_no_legacy_{token}", token not in html)
check("prototype_hub_and_log", all(k in html for k in ["lowPowerBar", "aodView", "sleepVeil", "logChart", "deckTitle", "powerSeg"]))
check("prototype_opencode", all(k in html for k in ['data-agent="opencode"', "OPENCODE", "opencode:", "AGENT_ORDER"]), {"agent_buttons": html.count('data-agent=')})
check("mock_opencode_source_ui", "agent=opencode" in (ROOT / "docs/copy-matrix.json").read_text(encoding="utf-8") or "OPENCODE" in (ROOT / "docs/copy-matrix.json").read_text(encoding="utf-8"), "copy-matrix providers OPENCODE")

# 6. Prototype audit result
audit_path = ROOT / "evidence/verification/prototype-audit.json"
audit = load(audit_path)
check("prototype_audit", bool(audit.get("ok")) and len(audit.get("checks", [])) >= 33 and not audit.get("failures"),
      {"ok": audit.get("ok"), "cases": len(audit.get("checks", [])), "failures": len(audit.get("failures", []))})

# 7. Visual assets / evidence counts
mockups = sorted((ROOT / "design/mockups").glob("*.png"))
check("mockups_count", len(mockups) == 28, {"count": len(mockups)})
ev_proto = sorted((ROOT / "evidence/prototype").glob("*.png"))
ev_v2 = sorted((ROOT / "evidence/prototype-v2").glob("*.png"))
check("evidence_screenshots", len(ev_proto) == 16 and len(ev_v2) == 20, {"prototype": len(ev_proto), "prototype_v2": len(ev_v2)})

# 8. Brand constraints
icon = ROOT / "design/brand/icon-64.png"
if icon.exists():
    im = Image.open(icon)
    brand = {"size": list(im.size), "mode": im.mode, "bytes": icon.stat().st_size}
    check("brand_icon_64", im.size == (64, 64) and im.mode == "RGBA" and icon.stat().st_size <= 64 * 1024, brand)
else:
    check("brand_icon_64", False, "missing icon-64.png")

# 9. Copy / hardware matrix
copy = load(ROOT / "docs/copy-matrix.json")
v2_total = sum(len(v) for grp in copy.get("v2", {}).values() for v in ([grp] if isinstance(grp, dict) else []))
leaf = 0
def count_leaf(node):
    global leaf
    if isinstance(node, dict):
        if "zh" in node and "en" in node:
            leaf += 1
        else:
            for v in node.values():
                count_leaf(v)
    elif isinstance(node, list):
        for v in node:
            count_leaf(v)
count_leaf(copy.get("v2", {}))
check("copy_matrix_v2", leaf == 148 and len(copy.get("forbidden_phrases", [])) >= 11, {"v2_leaf_pairs": leaf, "forbidden": len(copy.get("forbidden_phrases", []))})
hw = load(ROOT / "docs/hardware-capability-matrix.json")
check("hardware_matrix", bool(hw), {"top_keys": list(hw)[:6]})

report["ok"] = not report["failures"]
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"ok": report["ok"], "checks": len(report["checks"]), "failures": report["failures"]}, ensure_ascii=False))
sys.exit(0 if report["ok"] else 1)
