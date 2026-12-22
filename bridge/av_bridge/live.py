"""Token Dial Host Bridge live read-only collectors (Claude / Codex / OpenCode).

Standard library only. Reads local source files or stdin; never touches the
network, never reads credential files/environment variables, and never logs or
stores raw payloads, prompts, paths or credentials. Snapshot construction reuses
``av_bridge.adapters`` and ``av_bridge.snapshot`` (whitelist fields only).

Input filename conventions under ``--input-dir DIR``:
  claude    claude_statusline.json   Claude Code statusline JSON payload
  codex     codex_rollout.jsonl      Codex rollout JSONL; latest valid record
  opencode  opencode_go_usage.json   OpenCode Go official usage JSON
  estimate  opencode_stats.json      ``opencode stats --json`` (estimate-only,
                                     read only by ``collect_opencode_local_estimate``;
                                     never produces an official snapshot)

Modes:
  live    (default) read inputs; missing/malformed/empty official data fails,
          never falls back to bundled samples and never fabricates windows.
  sample  read bundled ``mock/snapshot_*`` fixtures and emit schema-valid
          demo-marked snapshots (``demo: true`` / ``source: "demo"`` /
          ``raw_source: "host_demo_fixture"``), matching the daemon's fixture
          detection. Sample output is never presented as live data.

CLI:
  python -m av_bridge.live --source all --input-dir DIR --out DIR
  python -m av_bridge.live --source claude --stdin --out DIR
  python -m av_bridge.live --source all --sample --out DIR
  python -m av_bridge.live --source all --allow-sample --input-dir DIR --out DIR
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:  # package import (python -m av_bridge.live / tests)
    from . import adapters as adapters_mod
    from . import snapshot as snapshot_mod
    from .adapters import AdapterError
except ImportError:  # pragma: no cover - direct script execution fallback
    import adapters as adapters_mod  # type: ignore[no-redef]
    import snapshot as snapshot_mod  # type: ignore[no-redef]
    from adapters import AdapterError  # type: ignore[no-redef]

MODE_LIVE = "live"
MODE_SAMPLE = "sample"

INPUT_FILENAMES: dict[str, str] = {
    "claude": "claude_statusline.json",
    "codex": "codex_rollout.jsonl",
    "opencode": "opencode_go_usage.json",
}
OPENCODE_STATS_FILENAME = "opencode_stats.json"

_DEMO_SOURCE_ID = "demo-sample"
_UNSET = object()


class LiveError(AdapterError):
    """Fixed-code live collector error (never echoes payload/path/credential)."""


# ---------------------------------------------------------------------------
# Input helpers (read-only; fixed error codes only)
# ---------------------------------------------------------------------------


def normalize_source_key(source: str) -> str:
    """Normalize a preset source key/alias to ``claude|codex|opencode``."""
    if not isinstance(source, str):
        raise LiveError("unknown_source")
    key = adapters_mod.SOURCE_ALIASES.get(source.strip().lower())
    if key is None or key not in adapters_mod.SOURCE_KEYS:
        raise LiveError("unknown_source")
    return key


def _read_file_text(path: Path) -> str:
    if not path.is_file():
        raise LiveError("input_missing")
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise LiveError("invalid_json") from exc
    except OSError as exc:
        raise LiveError("input_unreadable") from exc


def _read_live_text(
    source_key: str,
    input_dir: str | os.PathLike[str] | None,
    stdin_text: str | None,
    input_path: str | os.PathLike[str] | None,
) -> tuple[str, Path | None]:
    # Precedence: explicit stdin text > explicit input file > input-dir lookup.
    if stdin_text is not None:
        if not isinstance(stdin_text, str):
            raise LiveError("invalid_input")
        return stdin_text, None
    if input_path is not None:
        path = Path(input_path).expanduser()
    elif input_dir is not None:
        path = Path(input_dir).expanduser() / INPUT_FILENAMES[source_key]
    else:
        raise LiveError("input_missing")
    return _read_file_text(path), path


def _parse_json_object(text: str) -> Mapping[str, Any]:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise LiveError("invalid_json") from exc
    if not isinstance(data, Mapping):
        raise LiveError("invalid_payload")
    return data


def _reject_prebuilt_snapshot(payload: Mapping[str, Any]) -> None:
    """Reject prebuilt v2 snapshots so mock fixtures cannot pose as live data."""
    if adapters_mod._is_v2_snapshot(payload):
        raise LiveError("prebuilt_snapshot")


def _payload_has_observed(payload: Mapping[str, Any]) -> bool:
    for key in ("observed_at", "timestamp"):
        if payload.get(key) is not None:
            return True
    inner = payload.get("payload")
    if isinstance(inner, Mapping) and inner.get("timestamp") is not None:
        return True
    nested = payload.get("token_count")
    if isinstance(nested, Mapping) and nested.get("timestamp") is not None:
        return True
    return False


def _resolve_observed_for_live(
    payload: Mapping[str, Any],
    path: Path | None,
    explicit_observed_at: Any | None,
) -> Any | None:
    """Resolve observation time; fall back to file mtime, never to "fresh now"
    when a local file has no source timestamp (stdin without a timestamp still
    falls through to adapters' current-time default)."""
    if explicit_observed_at is not None:
        return explicit_observed_at
    if _payload_has_observed(payload):
        return None  # let adapters use the payload's own timestamp
    if path is not None:
        try:
            mtime = path.stat().st_mtime
            return datetime.fromtimestamp(mtime, tz=timezone.utc).replace(
                microsecond=0
            )
        except (OSError, OverflowError, ValueError):
            return None
    return None


def _adapter_kwargs(
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any]:
    kwargs = dict(options)
    if observed_at is not None:
        kwargs["observed_at"] = observed_at
    if sequence is not None:
        kwargs["sequence"] = sequence
    if snapshot_id is not None:
        kwargs["snapshot_id"] = snapshot_id
    return kwargs


# ---------------------------------------------------------------------------
# Per-source live collectors
# ---------------------------------------------------------------------------


def _collect_claude_live(
    text: str,
    path: Path | None,
    *,
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any] | None:
    payload = _parse_json_object(text)
    _reject_prebuilt_snapshot(payload)
    observed = _resolve_observed_for_live(payload, path, observed_at)
    kwargs = _adapter_kwargs(observed, sequence, snapshot_id, options)
    return adapters_mod.adapt_claude(payload, **kwargs)


def _collect_opencode_live(
    text: str,
    path: Path | None,
    *,
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any] | None:
    payload = _parse_json_object(text)
    _reject_prebuilt_snapshot(payload)
    if path is not None and path.name.lower() == OPENCODE_STATS_FILENAME:
        raise LiveError("local_estimate_only")
    if adapters_mod._looks_like_opencode_stats(payload):
        raise LiveError("local_estimate_only")
    observed = _resolve_observed_for_live(payload, path, observed_at)
    kwargs = _adapter_kwargs(observed, sequence, snapshot_id, options)
    snapshot = adapters_mod.adapt_opencode(payload, **kwargs)
    if snapshot is None:
        # Catch remaining stats shapes: they are estimate-only, never official.
        try:
            adapters_mod.opencode_local_estimate(payload)
        except AdapterError:
            return None
        raise LiveError("local_estimate_only")
    return snapshot


def _codex_records(text: str) -> list[Mapping[str, Any]]:
    """Parse a JSONL rollout (or single JSON object/array) into mappings."""
    stripped = text.strip()
    if not stripped:
        return []
    try:
        whole = json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        whole = _UNSET
    if whole is not _UNSET:
        if isinstance(whole, Mapping):
            return [whole]
        if isinstance(whole, list):
            return [item for item in whole if isinstance(item, Mapping)]
        raise LiveError("invalid_payload")

    records: list[Mapping[str, Any]] = []
    parsed_any = False
    nonempty = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        nonempty += 1
        try:
            obj = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue  # ignore malformed lines
        parsed_any = True
        if isinstance(obj, Mapping):
            records.append(obj)
        elif isinstance(obj, list):
            records.extend(item for item in obj if isinstance(item, Mapping))
    if nonempty and not parsed_any:
        raise LiveError("invalid_json")
    return records


def _collect_codex_live(
    text: str,
    path: Path | None,
    *,
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any] | None:
    records = _codex_records(text)
    last_snapshot: dict[str, Any] | None = None
    last_error: AdapterError | None = None
    candidates = 0
    for record in records:
        _reject_prebuilt_snapshot(record)
        try:
            rate = adapters_mod._codex_rate_limits(record)
        except AdapterError as exc:
            candidates += 1
            last_error = exc
            continue
        if rate is None:
            continue  # non rate_limit event
        candidates += 1
        observed = _resolve_observed_for_live(record, path, observed_at)
        kwargs = _adapter_kwargs(observed, sequence, snapshot_id, options)
        try:
            snapshot = adapters_mod.adapt_codex(record, **kwargs)
        except AdapterError as exc:
            last_error = exc
            continue
        if snapshot is not None:
            last_snapshot = snapshot
    if last_snapshot is not None:
        return last_snapshot
    if candidates and last_error is not None:
        raise last_error
    return None


# ---------------------------------------------------------------------------
# Sample mode (explicit fixture/demo output; never masquerades as live)
# ---------------------------------------------------------------------------


def _collect_sample_snapshot(
    source_key: str,
    *,
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any]:
    try:
        fixture = adapters_mod._load_sample_fixture(source_key)
    except AdapterError as exc:
        raise LiveError(getattr(exc, "code", "sample_missing")) from exc

    provider = fixture.get("provider") or snapshot_mod.SOURCE_KEY_TO_PROVIDER[source_key]
    windows = fixture.get("windows")
    if not isinstance(windows, list) or not windows:
        raise LiveError("invalid_fixture")

    observed = observed_at if observed_at is not None else fixture.get("observed_at")
    seq = sequence if sequence is not None else fixture.get("sequence", 1)
    sid = snapshot_id if snapshot_id is not None else fixture.get("snapshot_id")

    utc_offset = options.get("utc_offset_minutes")
    if utc_offset is None:
        utc_offset = fixture.get(
            "utc_offset_minutes", snapshot_mod.DEFAULT_UTC_OFFSET_MINUTES
        )

    master = fixture.get("master_window_id")
    pace_fixture = fixture.get("pace")
    build_kwargs: dict[str, Any] = {
        "provider": provider,
        "windows": windows,
        "observed_at": observed,
        "evaluated_at": fixture.get("evaluated_at", observed),
        "utc_offset_minutes": utc_offset,
        "source": "demo",
        "raw_source": "host_demo_fixture",
        "agent_label": fixture.get("agent_label"),
        "source_id": _DEMO_SOURCE_ID,
        "snapshot_id": sid,
        "sequence": seq,
        "ledger": fixture.get("ledger"),
        "demo": True,
        "isolated_cache_key": f"token-dial-demo-{source_key}",
        "derived": fixture.get("derived"),
        "alerts": {"enabled": False, "reason": "demo"},
    }
    if master:
        build_kwargs["preferred_master_window_id"] = master
    if isinstance(pace_fixture, Mapping) and master:
        build_kwargs["paces"] = {master: pace_fixture}
    elif pace_fixture is not None:
        build_kwargs["pace"] = pace_fixture

    for key, value in options.items():
        if key not in adapters_mod._BUILD_OPTION_KEYS:
            raise TypeError(f"unexpected option: {key}")
        if key in ("demo", "isolated_cache_key", "alerts"):
            continue  # keep demo/fixture markers fixed
        build_kwargs[key] = value

    try:
        return snapshot_mod.build_snapshot(**build_kwargs)
    except ValueError as exc:
        raise LiveError("invalid_fixture") from exc


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def collect_live_snapshot(
    source: str,
    input_dir: str | os.PathLike[str] | None = None,
    stdin_text: str | None = None,
    *,
    mode: str = MODE_LIVE,
    input_path: str | os.PathLike[str] | None = None,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    **options: Any,
) -> dict[str, Any] | None:
    """Collect one normalized schema-v2 snapshot for a single source.

    ``mode="live"`` (default) reads ``stdin_text``, ``input_path`` or the
    convention file under ``input_dir``. Missing inputs raise ``LiveError``
    with a fixed code; missing official data returns ``None``; malformed data or
    upstream HTTP error envelopes raise ``AdapterError``/``LiveError`` with a
    fixed code. No sample fallback is performed in live mode.

    ``mode="sample"`` ignores inputs and rebuilds the bundled mock fixture as a
    schema-valid demo-marked snapshot (``demo: true`` / ``source: "demo"`` /
    ``raw_source: "host_demo_fixture"`` / ``state: "demo"``).

    Optional ``observed_at``, ``sequence``, ``snapshot_id`` and build options
    pass through to the adapters. Returns a schema-v2 dict or ``None``.
    """
    source_key = normalize_source_key(source)
    if not isinstance(mode, str):
        raise LiveError("invalid_mode")
    mode_key = mode.strip().lower()
    if mode_key not in (MODE_LIVE, MODE_SAMPLE):
        raise LiveError("invalid_mode")

    if mode_key == MODE_SAMPLE:
        return _collect_sample_snapshot(
            source_key,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            options=options,
        )

    text, path = _read_live_text(source_key, input_dir, stdin_text, input_path)
    if source_key == "claude":
        return _collect_claude_live(
            text,
            path,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            options=options,
        )
    if source_key == "codex":
        return _collect_codex_live(
            text,
            path,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            options=options,
        )
    return _collect_opencode_live(
        text,
        path,
        observed_at=observed_at,
        sequence=sequence,
        snapshot_id=snapshot_id,
        options=options,
    )


def collect_opencode_local_estimate(
    *,
    input_dir: str | os.PathLike[str] | None = None,
    input_path: str | os.PathLike[str] | None = None,
    stdin_text: str | None = None,
    observed_at: Any | None = None,
) -> dict[str, Any]:
    """Return the LEDGER-only estimate from ``opencode stats --json``.

    Never produces quota windows, remaining %, master window, or an official
    snapshot. Reads ``opencode_stats.json`` under ``input_dir`` (or explicit
    path/stdin) and delegates to ``adapters.opencode_local_estimate``.
    """
    if stdin_text is not None:
        if not isinstance(stdin_text, str):
            raise LiveError("invalid_input")
        payload = _parse_json_object(stdin_text)
    else:
        if input_path is not None:
            path = Path(input_path).expanduser()
        elif input_dir is not None:
            path = Path(input_dir).expanduser() / OPENCODE_STATS_FILENAME
        else:
            raise LiveError("input_missing")
        payload = _parse_json_object(_read_file_text(path))
    return adapters_mod.opencode_local_estimate(payload, observed_at=observed_at)


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------


def _existing_sequence(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, Mapping):
        return None
    seq = data.get("sequence")
    if isinstance(seq, bool) or not isinstance(seq, int):
        return None
    if seq < 1 or seq > 2**53 - 1:
        return None
    return seq


def _next_sequence(out_dir: Path, source_key: str) -> int | None:
    existing = _existing_sequence(out_dir / f"snapshot_{source_key}.json")
    return existing + 1 if existing is not None else None


def _write_snapshot(
    out_dir: Path, source_key: str, snapshot: Mapping[str, Any]
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"snapshot_{source_key}.json"
    data = (json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8"
    )
    fd, tmp_name = tempfile.mkstemp(
        prefix=".snapshot-", suffix=".tmp", dir=str(out_dir)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return path


def _infer_source_from_text(text: str) -> str | None:
    stripped = text.strip()
    if not stripped:
        return None
    candidates: list[Mapping[str, Any]] = []
    try:
        whole = json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        whole = _UNSET
    if whole is not _UNSET:
        if isinstance(whole, Mapping):
            candidates.append(whole)
        elif isinstance(whole, list):
            candidates.extend(item for item in whole if isinstance(item, Mapping))
    else:
        for line in stripped.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, ValueError):
                continue
            if isinstance(obj, Mapping):
                candidates.append(obj)
    for candidate in candidates:
        try:
            key = adapters_mod._infer_source_key(candidate)
        except Exception:
            key = None
        if key is not None:
            return key
    for candidate in candidates:
        try:
            if adapters_mod._codex_rate_limits(candidate) is not None:
                return "codex"
        except AdapterError:
            continue
    return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.live",
        description=(
            "Token Dial v2 Host Bridge live read-only collectors. Reads local "
            "Claude Code / Codex / OpenCode payload files or stdin; no network, "
            "no credential access, no fabricated quota data."
        ),
    )
    parser.add_argument(
        "--source",
        choices=("claude", "codex", "opencode", "all"),
        default="all",
        help="source to collect (default: all three presets)",
    )
    parser.add_argument(
        "--input-dir",
        metavar="DIR",
        default=None,
        help=(
            "directory containing claude_statusline.json, codex_rollout.jsonl, "
            "opencode_go_usage.json"
        ),
    )
    parser.add_argument(
        "--input",
        metavar="FILE",
        default=None,
        help="explicit input file for a single --source",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="read JSON/JSONL input text from stdin",
    )
    parser.add_argument(
        "--out",
        default=None,
        help=(
            "output directory for snapshot_<source>.json "
            "(default: bridge/out next to the av_bridge package)"
        ),
    )
    parser.add_argument(
        "--mode",
        choices=(MODE_LIVE, MODE_SAMPLE),
        default=MODE_LIVE,
        help="live (default; read real inputs) or sample (bundled demo fixtures)",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="alias for --mode sample: write demo-marked mock fixtures",
    )
    parser.add_argument(
        "--allow-sample",
        action="store_true",
        help=(
            "live mode with explicit per-source fallback to demo-marked sample "
            "fixtures when live data is missing/invalid"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    mode = MODE_SAMPLE if args.sample else args.mode
    if args.mode == MODE_SAMPLE:
        mode = MODE_SAMPLE
    if mode == MODE_SAMPLE and args.allow_sample:
        parser.error("--sample/--mode sample and --allow-sample are mutually exclusive")
    if args.stdin and (args.input_dir or args.input):
        parser.error("--stdin is mutually exclusive with --input-dir/--input")
    if args.input and args.source == "all":
        parser.error("--input requires a single --source")
    if mode == MODE_SAMPLE and (args.stdin or args.input or args.input_dir):
        parser.error("sample mode reads bundled mock fixtures; omit input options")

    out_dir = Path(args.out) if args.out else adapters_mod.DEFAULT_OUT_DIR
    if args.source == "all":
        sources: tuple[str, ...] = tuple(adapters_mod.SOURCE_KEYS)
    else:
        sources = (args.source,)

    stdin_text: str | None = None
    if args.stdin:
        try:
            stdin_text = sys.stdin.read()
        except OSError:
            print("error: stdin: read_failed", file=sys.stderr)
            return 1
        if args.source == "all":
            inferred = _infer_source_from_text(stdin_text)
            if inferred is None:
                print("error: stdin: unknown_source", file=sys.stderr)
                return 1
            sources = (inferred,)

    failures = 0
    for source_key in sources:
        sequence = _next_sequence(out_dir, source_key)
        snapshot_obj: dict[str, Any] | None = None
        error_code: str | None = None

        if mode == MODE_SAMPLE:
            try:
                snapshot_obj = collect_live_snapshot(
                    source_key, mode=MODE_SAMPLE, sequence=sequence
                )
            except AdapterError as exc:
                error_code = exc.code
            except (ValueError, TypeError) as exc:
                error_code = exc.__class__.__name__
        else:
            try:
                snapshot_obj = collect_live_snapshot(
                    source_key,
                    input_dir=None if args.stdin else args.input_dir,
                    stdin_text=stdin_text if args.stdin else None,
                    input_path=None if args.stdin else args.input,
                    mode=MODE_LIVE,
                    sequence=sequence,
                )
            except AdapterError as exc:
                error_code = exc.code
            except (ValueError, TypeError) as exc:
                error_code = exc.__class__.__name__
            if snapshot_obj is None and error_code is None:
                error_code = "no_official_data"
            if snapshot_obj is None and error_code is not None and args.allow_sample:
                print(
                    f"fallback: {source_key}: {error_code} -> demo sample fixture",
                    file=sys.stderr,
                )
                error_code = None
                try:
                    snapshot_obj = collect_live_snapshot(
                        source_key, mode=MODE_SAMPLE, sequence=sequence
                    )
                except AdapterError as exc:
                    error_code = exc.code
                except (ValueError, TypeError) as exc:
                    error_code = exc.__class__.__name__

        if snapshot_obj is None:
            failures += 1
            print(
                f"error: {source_key}: {error_code or 'no_official_data'}",
                file=sys.stderr,
            )
            continue
        try:
            path = _write_snapshot(out_dir, source_key, snapshot_obj)
        except OSError:
            failures += 1
            print(f"error: {source_key}: write_failed", file=sys.stderr)
            continue
        is_fixture = (
            snapshot_obj.get("demo") is True
            or snapshot_obj.get("source") == "demo"
        )
        suffix = ", fixture=demo" if is_fixture else ""
        print(
            f"wrote {path.name} "
            f"({snapshot_obj['provider']}, state={snapshot_obj['state']}{suffix})"
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
