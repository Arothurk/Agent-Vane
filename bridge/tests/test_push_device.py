"""Unit tests for Token Dial v0.6 Host -> device live packet pusher.

Run from the bridge directory:
    python -m unittest discover -s tests

All tests are self-contained: synthetic/mock snapshots, temporary directories,
no real device, no network, no credentials. The only CLI subprocesses are
``--dry-run`` invocations (plus mocked ``subprocess.run`` for send paths).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
MOCK_DIR = REPO_ROOT / "mock"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import push_device  # noqa: E402
from av_bridge.push_device import (  # noqa: E402
    LoadedSnapshot,
    build_reconcile_command,
    build_rpc_command,
    load_live_snapshot,
    pack_snapshot,
    reconcile_device,
    send_rpc,
    unpack_packet,
)

CLAUDE_MOCK = "snapshot_claude_normal.json"
CODEX_MOCK = "snapshot_codex_pace.json"
OPENCODE_MOCK = "snapshot_opencode_normal.json"


def _mock(name: str) -> dict:
    return json.loads((MOCK_DIR / name).read_text(encoding="utf-8"))


def _epoch(text: str) -> int:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return int(dt.astimezone(timezone.utc).timestamp())


def _local_second(text: str) -> int:
    dt = datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone()
    return dt.hour * 3600 + dt.minute * 60 + dt.second


def _expected_flags(sec: int) -> int:
    return 0x0001 | 0x0002 | (((sec >> 8) & 0x1FF) << 2)


def _expected_reserved0(sec: int) -> int:
    return sec & 0xFF


MOCK_OBSERVED = "2026-12-24T12:25:52Z"
MOCK_LOCAL_SEC = _local_second(MOCK_OBSERVED)


def _write_json(directory: Path, name: str, data: object) -> Path:
    path = directory / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _u16(packet: bytes, offset: int) -> int:
    return struct.unpack_from("<H", packet, offset)[0]


def _i16(packet: bytes, offset: int) -> int:
    return struct.unpack_from("<h", packet, offset)[0]


def _i32(packet: bytes, offset: int) -> int:
    return struct.unpack_from("<i", packet, offset)[0]


def _u32(packet: bytes, offset: int) -> int:
    return struct.unpack_from("<I", packet, offset)[0]


# Offsets from components/app_game_runtime/av_live.h (packed struct).
OFFSETS = {
    "magic": 0,
    "version": 4,
    "provider": 6,
    "phase": 7,
    "hero_left_pct": 8,
    "week_left_pct": 10,
    "eta_minutes": 12,
    "overage_pct": 14,
    "age_minutes": 16,
    "flags": 18,
    "reset_seconds": 20,
    "battery_soc": 24,
    "reserved0": 25,
    "reset_clock": 26,
    "week_reset_clock": 34,
    "sequence": 50,
    "observed_unix": 54,
    "reserved": 58,
}


def _find_av_live_h() -> Path | None:
    candidates = [
        Path(
            os.environ.get(
                "TOKEN_DIAL_AV_LIVE_H",
                REPO_ROOT.parent
                / "agent_vane_ws"
                / "projects"
                / "token_dial"
                / "components"
                / "app_game_runtime"
                / "av_live.h",
            )
        ),
        Path(__file__).resolve().parents[3]
        / "agent_vane_ws"
        / "projects"
        / "token_dial"
        / "components"
        / "app_game_runtime"
        / "av_live.h",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


class PacketLayoutTests(unittest.TestCase):
    def test_packet_struct_is_64_bytes_and_offsets_match_header_layout(self):
        self.assertEqual(push_device.PACKET_SIZE, 64)
        self.assertEqual(struct.calcsize("<4sHBBhhhhhHiBB8s16sII6s"), 64)
        self.assertEqual(
            push_device.SERVICE_ID,
            "0x2001",
        )
        self.assertEqual(push_device.METHOD_ID, "1")
        self.assertEqual(push_device.AV_LIVE_SERVICE_ID, 0x2001)
        self.assertEqual(push_device.AV_LIVE_METHOD_ID, 1)
        # Manual little-endian offset boundaries from the header.
        sizes = {
            "magic": 4,
            "version": 2,
            "provider": 1,
            "phase": 1,
            "hero_left_pct": 2,
            "week_left_pct": 2,
            "eta_minutes": 2,
            "overage_pct": 2,
            "age_minutes": 2,
            "flags": 2,
            "reset_seconds": 4,
            "battery_soc": 1,
            "reserved0": 1,
            "reset_clock": 8,
            "week_reset_clock": 16,
            "sequence": 4,
            "observed_unix": 4,
            "reserved": 6,
        }
        cursor = 0
        for name, size in sizes.items():
            self.assertEqual(OFFSETS[name], cursor, name)
            cursor += size
        self.assertEqual(cursor, 64)

    def test_av_live_header_static_assert_size_64(self):
        header = _find_av_live_h()
        if header is None:
            self.skipTest("workspace av_live.h not present")
        text = header.read_text(encoding="utf-8")
        self.assertIn("#define AV_LIVE_PACKET_SIZE 64U", text)
        self.assertIn(
            "_Static_assert(sizeof(av_live_packet_t) == AV_LIVE_PACKET_SIZE", text
        )
        self.assertIn("#define AV_LIVE_SERVICE_ID 0x2001U", text)
        self.assertIn("#define AV_LIVE_METHOD_ID 1U", text)
        # Field declaration order matches the offsets used by pack_snapshot.
        fields = [
            "char magic[4]",
            "uint16_t version",
            "uint8_t provider",
            "uint8_t phase",
            "int16_t hero_left_pct",
            "int16_t week_left_pct",
            "int16_t eta_minutes",
            "int16_t overage_pct",
            "int16_t age_minutes",
            "uint16_t flags",
            "int32_t reset_seconds",
            "uint8_t battery_soc",
            "uint8_t reserved0",
            "char reset_clock[8]",
            "char week_reset_clock[16]",
            "uint32_t sequence",
            "uint32_t observed_unix",
            "uint8_t reserved[6]",
        ]
        positions = [text.find(field) for field in fields]
        self.assertNotIn(-1, positions)
        self.assertEqual(positions, sorted(positions))


class PackSnapshotTests(unittest.TestCase):
    def _pack(self, snapshot: dict, sequence: int = 1, observed_unix=None) -> bytes:
        return pack_snapshot(
            snapshot, sequence=sequence, observed_unix=observed_unix
        )

    def test_claude_mock_fields_offsets_and_little_endian(self):
        snap = _mock(CLAUDE_MOCK)
        packet = self._pack(snap, sequence=101)
        self.assertEqual(len(packet), 64)

        # Raw slices / little-endian encoding.
        self.assertEqual(packet[0:4], b"AVL1")
        self.assertEqual(packet[4:6], b"\x01\x00")
        self.assertEqual(_u16(packet, OFFSETS["version"]), 1)
        self.assertEqual(packet[6], 0)
        self.assertEqual(packet[7], 0)
        self.assertEqual(packet[8:10], struct.pack("<h", 64))
        self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), 64)
        self.assertEqual(_i16(packet, OFFSETS["week_left_pct"]), 41)
        self.assertEqual(_i16(packet, OFFSETS["eta_minutes"]), 23)
        self.assertEqual(_i16(packet, OFFSETS["overage_pct"]), 0)
        self.assertEqual(_i16(packet, OFFSETS["age_minutes"]), 0)
        self.assertEqual(
            _u16(packet, OFFSETS["flags"]), _expected_flags(MOCK_LOCAL_SEC)
        )
        self.assertEqual(_i32(packet, OFFSETS["reset_seconds"]), 8048)
        self.assertEqual(packet[24], 82)
        self.assertEqual(packet[25], _expected_reserved0(MOCK_LOCAL_SEC))
        self.assertEqual(packet[26:34], b"22:40\x00\x00\x00")
        self.assertEqual(packet[34:50], b"3d03h" + b"\x00" * 11)
        self.assertEqual(packet[50:54], struct.pack("<I", 101))
        self.assertEqual(
            _u32(packet, OFFSETS["observed_unix"]),
            _epoch("2026-12-24T12:25:52Z"),
        )
        self.assertEqual(packet[54:58], struct.pack("<I", 1798115152))
        # v0.8 reserved[6]: no extra (0xFF) + marker 0x80 + hours LE.
        self.assertEqual(packet[58:64], b"\xff\x80\x00\x00\x4b\x00")
        # Clocks are ASCII and NUL padded.
        self.assertTrue(all(b < 128 for b in packet[26:50]))

        fields = unpack_packet(packet)
        self.assertEqual(fields["magic"], "AVL1")
        self.assertEqual(fields["provider"], 0)
        self.assertEqual(fields["phase"], 0)
        self.assertEqual(fields["hero_left_pct"], 64)
        self.assertEqual(fields["week_left_pct"], 41)
        self.assertEqual(fields["eta_minutes"], 23)
        self.assertEqual(fields["overage_pct"], 0)
        self.assertEqual(fields["age_minutes"], 0)
        self.assertEqual(fields["flags"], _expected_flags(MOCK_LOCAL_SEC))
        self.assertEqual(fields["observed_second_of_day"], MOCK_LOCAL_SEC)
        self.assertEqual(fields["reset_seconds"], 8048)
        self.assertEqual(fields["battery_soc"], 82)
        self.assertEqual(fields["reset_clock"], "22:40")
        self.assertEqual(fields["week_reset_clock"], "3d03h")
        self.assertEqual(fields["sequence"], 101)
        self.assertEqual(fields["observed_unix"], 1798115152)
        self.assertEqual(fields["reserved_hex"], "ff8000004b00")
        self.assertFalse(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], -1)
        self.assertEqual(fields["extra_reset_hours"], 0)
        self.assertEqual(fields["week_reset_hours"], 75)

    def test_codex_and_opencode_mocks_actual_fields(self):
        cases = (
            (
                CODEX_MOCK,
                {
                    "provider": 1,
                    "phase": 1,
                    "hero": 52,
                    "week": 67,
                    "eta": 40,
                    "overage": 0,
                    "reset_seconds": 11528,
                    "reset_clock": "23:38",
                    "week_clock": "3d03h",
                    "sequence": 102,
                },
            ),
            (
                OPENCODE_MOCK,
                {
                    "provider": 2,
                    "phase": 0,
                    "hero": 62,
                    "week": 70,
                    "eta": 41,
                    "overage": 0,
                    "reset_seconds": 11108,
                    "reset_clock": "23:31",
                    "week_clock": "3d03h",
                    "sequence": 103,
                },
            ),
        )
        for name, expected in cases:
            with self.subTest(name=name):
                snap = _mock(name)
                packet = self._pack(snap, sequence=expected["sequence"])
                self.assertEqual(len(packet), 64)
                self.assertEqual(packet[6], expected["provider"])
                self.assertEqual(packet[7], expected["phase"])
                self.assertEqual(
                    _i16(packet, OFFSETS["hero_left_pct"]), expected["hero"]
                )
                self.assertEqual(
                    _i16(packet, OFFSETS["week_left_pct"]), expected["week"]
                )
                self.assertEqual(_i16(packet, OFFSETS["eta_minutes"]), expected["eta"])
                self.assertEqual(
                    _i16(packet, OFFSETS["overage_pct"]), expected["overage"]
                )
                self.assertEqual(
                    _i32(packet, OFFSETS["reset_seconds"]),
                    expected["reset_seconds"],
                )
                self.assertEqual(packet[24], 82)
                self.assertEqual(
                    _u16(packet, OFFSETS["flags"]),
                    _expected_flags(MOCK_LOCAL_SEC),
                )
                self.assertEqual(
                    unpack_packet(packet)["reset_clock"], expected["reset_clock"]
                )
                self.assertEqual(
                    unpack_packet(packet)["week_reset_clock"], expected["week_clock"]
                )
                self.assertEqual(
                    _u32(packet, OFFSETS["sequence"]), expected["sequence"]
                )
                self.assertEqual(
                    _u32(packet, OFFSETS["observed_unix"]),
                    _epoch("2026-12-24T12:25:52Z"),
                )
                if name == OPENCODE_MOCK:
                    self.assertEqual(packet[58:64], b"\x4c\x80\xd3\x02\x4b\x00")
                    fields = unpack_packet(packet)
                    self.assertTrue(fields["has_extra"])
                    self.assertEqual(fields["extra_left_pct"], 76)
                    self.assertEqual(fields["extra_reset_hours"], 723)
                    self.assertEqual(fields["week_reset_hours"], 75)
                else:
                    self.assertEqual(packet[58:64], b"\xff\x80\x00\x00\x4b\x00")
                    fields = unpack_packet(packet)
                    self.assertFalse(fields["has_extra"])
                    self.assertEqual(fields["extra_left_pct"], -1)
                    self.assertEqual(fields["extra_reset_hours"], 0)
                    self.assertEqual(fields["week_reset_hours"], 75)

    def test_provider_mapping_and_rejections(self):
        base = _mock(CLAUDE_MOCK)
        for provider, code in (("claude_code", 0), ("codex", 1), ("opencode", 2)):
            with self.subTest(provider=provider):
                snap = dict(base, provider=provider)
                packet = self._pack(snap, sequence=1)
                self.assertEqual(packet[OFFSETS["provider"]], code)
        for bad in ("local_jsonl", "claude", "", "bogus", None):
            with self.subTest(bad=bad):
                snap = dict(base, provider=bad)
                with self.assertRaises(ValueError):
                    self._pack(snap, sequence=1)

    def test_state_to_phase_mapping(self):
        base = _mock(CLAUDE_MOCK)
        expected = {
            "normal": 0,
            "pace": 1,
            "warn80": 2,
            "crit95": 3,
            "over": 4,
            "stale": 5,
            "offline": 6,
            "demo": 8,
        }
        for state, phase in expected.items():
            with self.subTest(state=state):
                snap = dict(base, state=state)
                packet = self._pack(snap, sequence=1)
                self.assertEqual(packet[OFFSETS["phase"]], phase)
        for bad in ("unpaired", "unknown", "", None):
            with self.subTest(bad=bad):
                snap = dict(base, state=bad)
                with self.assertRaises(ValueError):
                    self._pack(snap, sequence=1)

    def test_master_left_overage_eta_use_actual_mock_fields(self):
        base = _mock(CLAUDE_MOCK)

        def pack_fields(**changes):
            snap = json.loads(json.dumps(base))
            for key, value in changes.items():
                if key == "master_used":
                    snap["windows"][0]["used_pct"] = value
                elif key == "weekly_used":
                    snap["windows"][1]["used_pct"] = value
                elif key == "eta":
                    snap["pace"]["eta_minutes"] = value
                else:
                    snap[key] = value
            packet = self._pack(snap, sequence=1)
            return (
                _i16(packet, OFFSETS["hero_left_pct"]),
                _i16(packet, OFFSETS["week_left_pct"]),
                _i16(packet, OFFSETS["eta_minutes"]),
                _i16(packet, OFFSETS["overage_pct"]),
            )

        # Derived from master (five_hour, used 36) and weekly (seven_day, used 59).
        self.assertEqual(pack_fields(), (64, 41, 23, 0))
        # Over 100 clamps hero_left to 0; top-level overage_pct is clamped 0..100.
        self.assertEqual(pack_fields(master_used=104, overage_pct=4), (0, 41, 23, 4))
        self.assertEqual(pack_fields(overage_pct=150), (64, 41, 23, 100))
        self.assertEqual(pack_fields(overage_pct=-3), (64, 41, 23, 0))
        # Fractional values round; eta None/negative becomes -1.
        self.assertEqual(pack_fields(master_used=95.6, weekly_used=0), (4, 100, 23, 0))
        self.assertEqual(pack_fields(eta=None)[2], -1)
        self.assertEqual(pack_fields(eta=-7)[2], -1)
        self.assertEqual(pack_fields(eta=40.6)[2], 41)

    def test_window_left_pct_override_and_missing_windows(self):
        base = _mock(CLAUDE_MOCK)
        snap = json.loads(json.dumps(base))
        snap["windows"][0]["left_pct"] = 77.2
        snap["windows"][1]["left_pct"] = 12
        packet = self._pack(snap, sequence=1)
        self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), 77)
        self.assertEqual(_i16(packet, OFFSETS["week_left_pct"]), 12)

        # Master window id not present in windows -> hero -1, week from weekly.
        snap = json.loads(json.dumps(base))
        snap["master_window_id"] = "missing"
        packet = self._pack(snap, sequence=1)
        self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), -1)
        self.assertEqual(_i16(packet, OFFSETS["week_left_pct"]), 41)
        self.assertEqual(_i32(packet, OFFSETS["reset_seconds"]), 0)
        self.assertEqual(unpack_packet(packet)["reset_clock"], "--:--")

        # No windows at all -> hero -1, week 0, eta still from pace.
        snap = json.loads(json.dumps(base))
        snap["windows"] = []
        packet = self._pack(snap, sequence=1)
        self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), -1)
        self.assertEqual(_i16(packet, OFFSETS["week_left_pct"]), 0)
        self.assertEqual(unpack_packet(packet)["week_reset_clock"], "--:--")

    def test_reserved_extension_extra_week_hours_and_legacy_decode(self):
        base = _mock(OPENCODE_MOCK)
        packet = self._pack(base, sequence=1)
        self.assertEqual(packet[58:64], b"\x4c\x80\xd3\x02\x4b\x00")
        fields = unpack_packet(packet)
        self.assertEqual(fields["reserved_hex"], "4c80d3024b00")
        self.assertTrue(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], 76)
        self.assertEqual(fields["extra_reset_hours"], 723)
        self.assertEqual(fields["week_reset_hours"], 75)

        # Extra window matched by id=extra_monthly even when role is not extra.
        snap = json.loads(json.dumps(base))
        snap["windows"][2]["id"] = "extra_monthly"
        snap["windows"][2]["role"] = "monthly"
        snap["windows"][2]["used_pct"] = 29.4  # round(70.6) -> 71
        packet = self._pack(snap, sequence=1)
        fields = unpack_packet(packet)
        self.assertEqual(fields["extra_left_pct"], 71)
        self.assertTrue(fields["has_extra"])
        self.assertEqual(packet[58], 71)

        # Extra remaining clamps 0..100; extra/week reset hours clamp 0xFFFF.
        snap = json.loads(json.dumps(base))
        snap["windows"][2]["used_pct"] = 150
        snap["windows"][2]["resets_at"] = "2040-01-01T00:00:00Z"
        snap["windows"][1]["resets_at"] = "2040-01-01T00:00:00Z"
        packet = self._pack(snap, sequence=1)
        self.assertEqual(packet[58], 0)
        self.assertEqual(packet[59], 0x80)
        self.assertEqual(packet[60:62], b"\xff\xff")
        self.assertEqual(packet[62:64], b"\xff\xff")
        fields = unpack_packet(packet)
        self.assertTrue(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], 0)
        self.assertEqual(fields["extra_reset_hours"], 0xFFFF)
        self.assertEqual(fields["week_reset_hours"], 0xFFFF)

        snap = json.loads(json.dumps(base))
        snap["windows"][2]["used_pct"] = -40
        packet = self._pack(snap, sequence=1)
        self.assertEqual(packet[58], 100)
        self.assertEqual(unpack_packet(packet)["extra_left_pct"], 100)

        # Missing extra/weekly resets: marker stays 0x80, hours are zero.
        snap = json.loads(json.dumps(base))
        snap["windows"][1].pop("resets_at", None)
        snap["windows"][2].pop("resets_at", None)
        packet = self._pack(snap, sequence=1)
        self.assertEqual(packet[58:64], b"\x4c\x80\x00\x00\x00\x00")
        fields = unpack_packet(packet)
        self.assertTrue(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], 76)
        self.assertEqual(fields["extra_reset_hours"], 0)
        self.assertEqual(fields["week_reset_hours"], 0)

        # Marker 0x80 with 0xFF extra left: no extra, hours ignored, week kept.
        no_extra = bytearray(packet)
        no_extra[58:64] = b"\xff\x80\x12\x34\x4b\x00"
        fields = unpack_packet(bytes(no_extra))
        self.assertFalse(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], -1)
        self.assertEqual(fields["extra_reset_hours"], 0)
        self.assertEqual(fields["week_reset_hours"], 75)
        self.assertEqual(fields["reserved_hex"], "ff8012344b00")

        # Legacy v0.6 packet (reserved all zero): no extra and week reset 0.
        legacy = bytearray(packet)
        legacy[58:64] = b"\x00" * 6
        fields = unpack_packet(bytes(legacy))
        self.assertFalse(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], -1)
        self.assertEqual(fields["extra_reset_hours"], 0)
        self.assertEqual(fields["week_reset_hours"], 0)
        self.assertEqual(fields["reserved_hex"], "000000000000")

        # Non-0x80 marker is treated as legacy even with nonzero bytes.
        legacy[58:64] = b"\x4c\x81\xd3\x02\x4b\x00"
        fields = unpack_packet(bytes(legacy))
        self.assertFalse(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], -1)
        self.assertEqual(fields["extra_reset_hours"], 0)
        self.assertEqual(fields["week_reset_hours"], 0)
        self.assertEqual(fields["reserved_hex"], "4c81d3024b00")

    def test_clocks_utc8_and_other_offsets(self):
        base = _mock(CLAUDE_MOCK)
        packet = self._pack(base, sequence=1)
        self.assertEqual(unpack_packet(packet)["reset_clock"], "22:40")
        self.assertEqual(unpack_packet(packet)["week_reset_clock"], "3d03h")

        def clocks(offset, reset, week_reset):
            snap = json.loads(json.dumps(base))
            snap["utc_offset_minutes"] = offset
            snap["windows"][0]["resets_at"] = reset
            snap["windows"][1]["resets_at"] = week_reset
            packet = self._pack(snap, sequence=1)
            return (
                unpack_packet(packet)["reset_clock"],
                unpack_packet(packet)["week_reset_clock"],
                packet[26:34],
                packet[34:50],
            )

        # UTC -> 14:40; UTC-5 -> 09:40; weekly countdown is offset-independent.
        self.assertEqual(
            clocks(0, "2026-12-24T14:40:00Z", "2026-12-27T16:00:00Z")[:2],
            ("14:40", "3d03h"),
        )
        self.assertEqual(
            clocks(-300, "2026-12-24T14:40:00Z", "2026-12-27T16:00:00Z")[:2],
            ("09:40", "3d03h"),
        )
        # UTC+8 crossing midnight -> 01:05 next day; weekly countdown 5d04h.
        reset_clock, week_clock, reset_raw, week_raw = clocks(
            480, "2026-12-24T17:05:00Z", "2026-12-29T16:30:00Z"
        )
        self.assertEqual(reset_clock, "01:05")
        self.assertEqual(week_clock, "5d04h")
        self.assertEqual(reset_raw, b"01:05\x00\x00\x00")
        self.assertEqual(week_raw, b"5d04h" + b"\x00" * 11)
        self.assertEqual(len(reset_raw), 8)
        self.assertEqual(len(week_raw), 16)

    def test_reset_seconds_clamped_and_missing(self):
        base = _mock(CLAUDE_MOCK)
        snap = json.loads(json.dumps(base))
        snap["windows"][0]["resets_at"] = "2026-12-24T12:00:00Z"  # before observed
        packet = self._pack(snap, sequence=1)
        self.assertEqual(_i32(packet, OFFSETS["reset_seconds"]), 0)

        snap = json.loads(json.dumps(base))
        del snap["windows"][0]["resets_at"]
        snap["windows"][1].pop("resets_at", None)
        packet = self._pack(snap, sequence=1)
        self.assertEqual(_i32(packet, OFFSETS["reset_seconds"]), 0)
        self.assertEqual(unpack_packet(packet)["reset_clock"], "--:--")
        self.assertEqual(unpack_packet(packet)["week_reset_clock"], "--:--")

    def test_battery_soc_default_and_override(self):
        base = _mock(CLAUDE_MOCK)
        packet = self._pack(base, sequence=1)
        self.assertEqual(packet[OFFSETS["battery_soc"]], 82)
        for value, expected in ((55, 55), (0, 0), (100, 100), (150, 82), (-1, 82), (True, 82), ("50", 82)):
            with self.subTest(value=value):
                snap = dict(base, battery_soc=value)
                packet = self._pack(snap, sequence=1)
                self.assertEqual(packet[OFFSETS["battery_soc"]], expected)

    def test_sequence_increment_and_observed_unix_handling(self):
        snap = _mock(CLAUDE_MOCK)
        first = self._pack(snap, sequence=500, observed_unix=1700000000)
        second = self._pack(snap, sequence=501, observed_unix=1700000000)
        self.assertEqual(_u32(first, OFFSETS["sequence"]), 500)
        self.assertEqual(_u32(second, OFFSETS["sequence"]), 501)
        self.assertEqual(
            _u32(second, OFFSETS["sequence"]) - _u32(first, OFFSETS["sequence"]), 1
        )
        self.assertEqual(_u32(first, OFFSETS["observed_unix"]), 1700000000)
        self.assertEqual(first[:OFFSETS["sequence"]], second[:OFFSETS["sequence"]])
        self.assertEqual(
            first[OFFSETS["observed_unix"] :], second[OFFSETS["observed_unix"] :]
        )

        # Default observed_unix comes from snapshot observed_at.
        defaulted = self._pack(snap, sequence=1)
        self.assertEqual(
            _u32(defaulted, OFFSETS["observed_unix"]),
            _epoch("2026-12-24T12:25:52Z"),
        )

        for bad_seq in (0, -1, 0x100000000, True, "5", 1.5):
            with self.subTest(bad_seq=bad_seq):
                with self.assertRaises(ValueError):
                    self._pack(snap, sequence=bad_seq)
        for bad_obs in (-1, 0x100000000, True, "1700000000", 1.5):
            with self.subTest(bad_obs=bad_obs):
                with self.assertRaises(ValueError):
                    self._pack(snap, sequence=1, observed_unix=bad_obs)
        bad_snap = dict(snap)
        del bad_snap["observed_at"]
        with self.assertRaises(ValueError):
            self._pack(bad_snap, sequence=1)
        with self.assertRaises(ValueError):
            self._pack([], sequence=1)  # type: ignore[arg-type]

    def test_av1_local_second_meta_golden_bounds_and_legacy_decode(self):
        snap = _mock(CLAUDE_MOCK)
        # Explicit golden: sec=73852 (0x1207C) -> high9=0x120 -> flags live +
        # marker + high<<2 = 0x0001|0x0002|0x0480 = 0x0483; reserved0=0x7C.
        packet = pack_snapshot(
            snap, sequence=1, local_second_of_day=73852
        )
        self.assertEqual(len(packet), 64)
        self.assertEqual(_u16(packet, OFFSETS["flags"]), 0x0483)
        self.assertEqual(packet[25], 0x7C)
        fields = unpack_packet(packet)
        self.assertEqual(fields["observed_second_of_day"], 73852)
        self.assertEqual(fields["flags"], 0x0483)

        for sec in (0, 1, 255, 256, 3600, 43200, 73852, 86399):
            with self.subTest(sec=sec):
                pkt = pack_snapshot(snap, sequence=1, local_second_of_day=sec)
                expected_flags = (
                    0x0001
                    | 0x0002
                    | (((sec >> 8) & 0x1FF) << 2)
                )
                self.assertEqual(_u16(pkt, OFFSETS["flags"]), expected_flags)
                self.assertEqual(expected_flags & 0xF800, 0)
                self.assertEqual(pkt[25], sec & 0xFF)
                decoded = unpack_packet(pkt)
                self.assertEqual(decoded["observed_second_of_day"], sec)
                self.assertEqual(
                    (((decoded["flags"] >> 2) & 0x1FF) << 8)
                    | (pkt[25] & 0xFF),
                    sec,
                )

        # Legacy packet with marker bit clear: ignore reserved0 / high bits.
        legacy = bytearray(packet)
        legacy[18:20] = struct.pack("<H", 0x0001)
        legacy[25] = 0x7C
        decoded = unpack_packet(bytes(legacy))
        self.assertEqual(decoded["observed_second_of_day"], -1)
        self.assertEqual(decoded["flags"], 0x0001)
        legacy[18:20] = struct.pack("<H", 0x0001 | (0x1FF << 2))
        self.assertEqual(unpack_packet(bytes(legacy))["observed_second_of_day"], -1)

        # Invalid explicit local_second_of_day rejected.
        for bad in (-1, 86400, 131071, True, False, "10", 1.5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    pack_snapshot(snap, sequence=1, local_second_of_day=bad)

        # Marker set with sec>86399 or reserved high flags rejected on unpack.
        bad_high = bytearray(packet)
        # 0x152<<8 = 86528 > 86399 regardless of low byte.
        bad_high[18:20] = struct.pack("<H", 0x0001 | 0x0002 | (0x152 << 2))
        bad_high[25] = 0
        with self.assertRaises(push_device.PacketValueError):
            unpack_packet(bytes(bad_high))
        bad_reserved = bytearray(packet)
        bad_reserved[18:20] = struct.pack(
            "<H", 0x0800 | 0x0001 | 0x0002
        )
        with self.assertRaises(push_device.PacketValueError):
            unpack_packet(bytes(bad_reserved))

        # Default derives local seconds-of-day from observed_at timezone.
        default_packet = pack_snapshot(snap, sequence=1)
        self.assertEqual(
            unpack_packet(default_packet)["observed_second_of_day"],
            MOCK_LOCAL_SEC,
        )

    def test_unpack_packet_size_validation(self):
        packet = self._pack(_mock(CLAUDE_MOCK), sequence=7)
        self.assertEqual(unpack_packet(packet)["sequence"], 7)
        for bad in (b"", packet[:63], packet + b"\x00"):
            with self.subTest(length=len(bad)):
                with self.assertRaises(ValueError):
                    unpack_packet(bad)
        with self.assertRaises(ValueError):
            unpack_packet("not-bytes")  # type: ignore[arg-type]
        # bytes/bytearray/memoryview all accepted.
        self.assertEqual(unpack_packet(bytearray(packet))["sequence"], 7)
        self.assertEqual(unpack_packet(memoryview(packet))["sequence"], 7)


class LoadLiveSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="td-push-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_input_dir_snapshot_falls_back_to_mock_sample(self):
        for source, expected_name in (
            ("claude", "snapshot_claude_normal.json"),
            ("codex", "snapshot_codex_pace.json"),
            ("opencode", "snapshot_opencode_normal.json"),
        ):
            with self.subTest(source=source):
                loaded = load_live_snapshot(source, input_dir=self.tmp, sample=True)
                self.assertIsInstance(loaded, LoadedSnapshot)
                self.assertTrue(loaded.sample)
                self.assertEqual(loaded.origin, "mock")
                self.assertEqual(loaded.path.name, expected_name)
                self.assertEqual(loaded.source, source)
                self.assertFalse(loaded.demo_marked)

    def test_missing_snapshot_without_sample_raises(self):
        for kwargs in (
            {"input_dir": self.tmp, "sample": False},
            {"input_dir": self.tmp, "sample": True, "path": self.tmp / "nope.json"},
            {"sample": False, "input_dir": self.tmp},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError) as ctx:
                    load_live_snapshot("claude", **kwargs)
                self.assertIn("snapshot_missing", str(ctx.exception))

    def test_input_dir_snapshot_is_not_sample(self):
        target = self.tmp / "snapshot_claude.json"
        shutil.copyfile(MOCK_DIR / CLAUDE_MOCK, target)
        loaded = load_live_snapshot("claude", input_dir=self.tmp, sample=False)
        self.assertFalse(loaded.sample)
        self.assertEqual(loaded.origin, "input_dir")
        self.assertEqual(loaded.path, target)
        # Aliases normalize to canonical source keys.
        alias = load_live_snapshot("claude_code", input_dir=self.tmp, sample=False)
        self.assertEqual(alias.source, "claude")
        with self.assertRaises(ValueError):
            load_live_snapshot("local_jsonl", input_dir=self.tmp, sample=False)

    def test_explicit_file_no_fallback_and_mock_origin(self):
        target = _write_json(self.tmp, "custom.json", _mock(CLAUDE_MOCK))
        loaded = load_live_snapshot("claude", path=target, sample=True)
        self.assertFalse(loaded.sample)
        self.assertEqual(loaded.origin, "file")
        self.assertEqual(loaded.path, target)

        loaded_mock = load_live_snapshot(
            "claude", path=MOCK_DIR / CLAUDE_MOCK, sample=False
        )
        self.assertTrue(loaded_mock.sample)
        self.assertEqual(loaded_mock.origin, "mock")

        demo = _mock(CLAUDE_MOCK)
        demo["source"] = "demo"
        demo_path = _write_json(self.tmp, "demo.json", demo)
        loaded_demo = load_live_snapshot("claude", path=demo_path, sample=False)
        self.assertTrue(loaded_demo.sample)
        self.assertTrue(loaded_demo.demo_marked)

    def test_invalid_json_schema_and_fields_raise_value_error(self):
        bad_cases = []
        bad_cases.append(("bad.json", "{not json"))
        bad_cases.append(("list.json", "[]"))

        def mutate(fn):
            snap = _mock(CLAUDE_MOCK)
            fn(snap)
            return snap

        mutations = {
            "schema1.json": lambda s: s.update(schema_version=1),
            "schema_str.json": lambda s: s.update(schema_version="2"),
            "protocol.json": lambda s: s.update(protocol_version="1.0"),
            "state.json": lambda s: s.update(state="bogus"),
            "provider.json": lambda s: s.update(provider="bogus"),
            "missing_pace.json": lambda s: s.pop("pace"),
            "missing_windows.json": lambda s: s.pop("windows"),
            "empty_windows.json": lambda s: s.update(windows=[]),
            "bad_master.json": lambda s: s.update(master_window_id="nope"),
            "bad_dt.json": lambda s: s.update(observed_at="not-a-date"),
            "bad_offset.json": lambda s: s.update(utc_offset_minutes=9999),
            "bad_trust.json": lambda s: s.update(clock_trust={"trusted": "yes"}),
            "bad_used.json": lambda s: s["windows"][0].update(used_pct=500),
            "bad_overage.json": lambda s: s.update(overage_pct=101),
            "bad_sequence.json": lambda s: s.update(sequence=0),
            "bad_window_source.json": lambda s: s["windows"][0].update(source="x"),
        }
        for name, fn in mutations.items():
            bad_cases.append((name, mutate(fn)))

        for name, content in bad_cases:
            with self.subTest(name=name):
                path = self.tmp / name
                if isinstance(content, str):
                    path.write_text(content, encoding="utf-8")
                else:
                    path.write_text(json.dumps(content), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_live_snapshot("claude", path=path, sample=True)

    def test_all_bundled_mock_snapshots_validate(self):
        names = (
            "snapshot_claude_normal.json",
            "snapshot_codex_pace.json",
            "snapshot_opencode_normal.json",
            "snapshot_warn80.json",
            "snapshot_crit95.json",
            "snapshot_over.json",
            "snapshot_stale.json",
            "snapshot_offline.json",
            "snapshot_demo.json",
        )
        for name in names:
            path = MOCK_DIR / name
            if not path.is_file():
                continue
            with self.subTest(name=name):
                loaded = load_live_snapshot("claude", path=path, sample=True)
                self.assertEqual(loaded.snapshot["schema_version"], 2)
                packet = pack_snapshot(
                    loaded.snapshot, sequence=loaded.snapshot["sequence"]
                )
                if name == "snapshot_offline.json":
                    self.assertEqual(packet[7], 6)
                if name == "snapshot_stale.json":
                    self.assertEqual(packet[7], 5)
                if name == "snapshot_demo.json":
                    self.assertEqual(packet[7], 8)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="td-push-cli-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(BRIDGE_DIR)
        return subprocess.run(
            [sys.executable, "-m", "av_bridge.push_device", *args],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )

    def test_cli_dry_run_hex_prints_parseable_hex(self):
        proc = self._run_cli(
            "--source",
            "claude",
            "--file",
            str(MOCK_DIR / CLAUDE_MOCK),
            "--dry-run",
            "--hex",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr.strip(), "")
        out = proc.stdout.strip()
        self.assertRegex(out, r"^[0-9a-f]{128}$")
        self.assertEqual(len(out), 128)
        packet = bytes.fromhex(out)
        self.assertEqual(len(packet), 64)
        self.assertEqual(packet[:4], b"AVL1")
        fields = unpack_packet(packet)
        self.assertEqual(fields["provider"], 0)
        self.assertEqual(fields["phase"], 0)
        self.assertEqual(fields["hero_left_pct"], 64)
        self.assertEqual(fields["week_left_pct"], 41)
        self.assertEqual(fields["eta_minutes"], 23)
        self.assertEqual(fields["reset_clock"], "22:40")
        self.assertEqual(fields["week_reset_clock"], "3d03h")
        self.assertEqual(fields["sequence"], 101)
        self.assertEqual(fields["battery_soc"], 82)
        self.assertGreater(fields["observed_unix"], 1700000000)

    def test_cli_dry_run_json_missing_snapshot_marks_sample(self):
        proc = self._run_cli(
            "--source",
            "opencode",
            "--input-dir",
            str(self.tmp),
            "--dry-run",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        record = json.loads(proc.stdout.strip())
        self.assertTrue(record["ok"])
        self.assertTrue(record["dry_run"])
        self.assertFalse(record["sent"])
        self.assertTrue(record["sample"])
        self.assertEqual(record["origin"], "mock")
        self.assertEqual(record["source"], "opencode")
        self.assertEqual(record["provider_name"], "opencode")
        self.assertEqual(record["state"], "normal")
        self.assertIsNone(record["send"])
        fields = record["fields"]
        self.assertEqual(fields["provider"], 2)
        self.assertEqual(fields["hero_left_pct"], 62)
        self.assertEqual(fields["reset_clock"], "23:31")
        self.assertEqual(fields["sequence"], 103)
        self.assertTrue(fields["has_extra"])
        self.assertEqual(fields["extra_left_pct"], 76)
        self.assertEqual(fields["extra_reset_hours"], 723)
        self.assertEqual(fields["week_reset_hours"], 75)
        self.assertEqual(len(record["hex"]), 128)
        self.assertEqual(bytes.fromhex(record["hex"]), bytes.fromhex(record["hex"]))

    def test_cli_dry_run_missing_without_sample_fails_nonzero(self):
        proc = self._run_cli(
            "--source",
            "claude",
            "--input-dir",
            str(self.tmp),
            "--no-sample",
            "--dry-run",
            "--hex",
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "")
        self.assertIn("snapshot_missing", proc.stderr)

    def test_cli_invalid_file_fails_nonzero(self):
        bad = self.tmp / "bad.json"
        bad.write_text("{oops", encoding="utf-8")
        proc = self._run_cli("--source", "claude", "--file", str(bad), "--dry-run", "--json")
        self.assertNotEqual(proc.returncode, 0)
        record = json.loads(proc.stdout.strip())
        self.assertFalse(record["ok"])
        self.assertIn("invalid_snapshot", record["error"])

    def test_cli_help_and_hex_json_mutually_exclusive(self):
        proc = self._run_cli("--help")
        self.assertEqual(proc.returncode, 0)
        self.assertIn("0x2001", proc.stdout)
        self.assertIn("--source", proc.stdout)
        proc = self._run_cli("--hex", "--json", "--dry-run")
        self.assertEqual(proc.returncode, 2)


class SendAndLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="td-push-send-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_build_rpc_command_service_method_payload(self):
        payload_hex = "ab" * 64
        ws = Path("C:/fake-ws")
        cmd = build_rpc_command(
            payload_hex,
            workspace=ws,
            project="projects/token_dial",
            device_id="dev-1",
            python="python-test",
        )
        self.assertEqual(cmd[0], "python-test")
        self.assertEqual(cmd[1], str(ws / "mosaico.py"))
        rpc_index = cmd.index("rpc")
        self.assertEqual(cmd[rpc_index - 1], "iris")
        self.assertEqual(cmd[rpc_index + 1], "0x2001")
        self.assertEqual(cmd[rpc_index + 2], "1")
        payload_index = cmd.index("--payload-hex")
        self.assertEqual(cmd[payload_index + 1], payload_hex)
        project_index = cmd.index("--project")
        self.assertEqual(cmd[project_index + 1], "projects/token_dial")
        self.assertIn("--json", cmd)
        device_index = cmd.index("--device-id")
        self.assertEqual(cmd[device_index + 1], "dev-1")

        no_device = build_rpc_command(payload_hex, workspace=ws, python="py")
        self.assertNotIn("--device-id", no_device)
        self.assertEqual(no_device[0], "py")
        # Real argv always uses sys.executable when python is omitted.
        self.assertEqual(build_rpc_command(payload_hex, workspace=ws)[0], sys.executable)

    def test_main_sends_payload_via_mocked_subprocess_argv(self):
        completed = subprocess.CompletedProcess(
            args=["mosaico.py"],
            returncode=0,
            stdout='{"ok": true, "command": "rpc", "status": "succeeded", "response": {"bytes": [0]}}\n',
            stderr="",
        )
        stdout = io.StringIO()
        with mock.patch.object(
            push_device.subprocess, "run", return_value=completed
        ) as run_mock, mock.patch.object(
            push_device, "_now_unix", return_value=1700000123
        ), contextlib.redirect_stdout(stdout):
            rc = push_device.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(MOCK_DIR / CLAUDE_MOCK),
                    "--workspace",
                    str(self.tmp),
                    "--device-id",
                    "dev-9",
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(run_mock.call_count, 1)
        call = run_mock.call_args
        argv = call.args[0]
        self.assertEqual(argv[0], sys.executable)
        self.assertEqual(argv[1], str(self.tmp / "mosaico.py"))
        rpc_index = argv.index("rpc")
        self.assertEqual(argv[rpc_index - 1], "iris")
        self.assertEqual(argv[rpc_index + 1], "0x2001")
        self.assertEqual(argv[rpc_index + 2], "1")
        payload_index = argv.index("--payload-hex")
        payload_hex = argv[payload_index + 1]
        self.assertRegex(payload_hex, r"^[0-9a-f]{128}$")
        packet = bytes.fromhex(payload_hex)
        self.assertEqual(packet[:4], b"AVL1")
        self.assertEqual(_u32(packet, OFFSETS["sequence"]), 101)
        self.assertEqual(_u32(packet, OFFSETS["observed_unix"]), 1700000123)
        self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), 64)
        self.assertEqual(argv[argv.index("--project") + 1], "projects/token_dial")
        self.assertIn("--json", argv)
        self.assertEqual(argv[argv.index("--device-id") + 1], "dev-9")
        self.assertEqual(call.kwargs["cwd"], str(self.tmp))
        self.assertTrue(call.kwargs["capture_output"])
        self.assertEqual(call.kwargs["timeout"], push_device.DEFAULT_RPC_TIMEOUT_S)
        self.assertIn("sent:", stdout.getvalue())
        self.assertIn("seq=101", stdout.getvalue())

    def test_repeat_increments_sequence_and_observed_unix(self):
        completed = subprocess.CompletedProcess(
            args=["mosaico.py"],
            returncode=0,
            stdout='{"ok": true, "command": "rpc", "status": "succeeded"}\n',
            stderr="",
        )
        stdout = io.StringIO()
        with mock.patch.object(
            push_device.subprocess, "run", return_value=completed
        ) as run_mock, mock.patch.object(
            push_device,
            "_now_unix",
            side_effect=[1700000000, 1700000002, 1700000004],
        ), mock.patch.object(push_device.time, "sleep") as sleep_mock, contextlib.redirect_stdout(
            stdout
        ):
            rc = push_device.main(
                [
                    "--source",
                    "codex",
                    "--file",
                    str(MOCK_DIR / CODEX_MOCK),
                    "--repeat",
                    "3",
                    "--interval",
                    "1.5",
                    "--workspace",
                    str(self.tmp),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(run_mock.call_count, 3)
        self.assertEqual(sleep_mock.call_count, 2)
        self.assertEqual([call.args[0] for call in sleep_mock.call_args_list], [1.5, 1.5])
        packets = []
        for call in run_mock.call_args_list:
            argv = call.args[0]
            hex_payload = argv[argv.index("--payload-hex") + 1]
            packets.append(bytes.fromhex(hex_payload))
        self.assertEqual([_u32(p, OFFSETS["sequence"]) for p in packets], [102, 103, 104])
        self.assertEqual(
            [_u32(p, OFFSETS["observed_unix"]) for p in packets],
            [1700000000, 1700000002, 1700000004],
        )
        for packet in packets:
            self.assertEqual(packet[6], 1)
            self.assertEqual(packet[7], 1)
            self.assertEqual(_i16(packet, OFFSETS["hero_left_pct"]), 52)
        self.assertEqual(stdout.getvalue().count("sent:"), 3)

    def test_repeat_zero_loops_until_ctrl_c_and_exits_cleanly(self):
        completed = subprocess.CompletedProcess(
            args=["mosaico.py"],
            returncode=0,
            stdout='{"ok": true, "command": "rpc"}\n',
            stderr="",
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_device.subprocess, "run", return_value=completed
        ) as run_mock, mock.patch.object(
            push_device, "_now_unix", return_value=1700000000
        ), mock.patch.object(
            push_device.time, "sleep", side_effect=KeyboardInterrupt
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = push_device.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(MOCK_DIR / CLAUDE_MOCK),
                    "--repeat",
                    "0",
                    "--interval",
                    "2",
                    "--workspace",
                    str(self.tmp),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(run_mock.call_count, 1)
        self.assertIn("interrupted", stderr.getvalue())

    def test_dry_run_never_spawns_device_cli(self):
        stdout = io.StringIO()
        with mock.patch.object(push_device.subprocess, "run") as run_mock, mock.patch.object(
            push_device, "_now_unix", return_value=1700000000
        ), contextlib.redirect_stdout(stdout):
            rc = push_device.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(MOCK_DIR / CLAUDE_MOCK),
                    "--dry-run",
                    "--hex",
                ]
            )
        self.assertEqual(rc, 0)
        run_mock.assert_not_called()
        self.assertRegex(stdout.getvalue().strip(), r"^[0-9a-f]{128}$")

    def test_send_failure_returns_nonzero_without_crashing(self):
        completed = subprocess.CompletedProcess(
            args=["mosaico.py"],
            returncode=3,
            stdout="",
            stderr="mosaico: device busy",
        )
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_device.subprocess, "run", return_value=completed
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = push_device.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(MOCK_DIR / CLAUDE_MOCK),
                    "--workspace",
                    str(self.tmp),
                ]
            )
        self.assertEqual(rc, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("send_failed", stderr.getvalue())
        self.assertIn("rpc_failed", stderr.getvalue())
        self.assertIn("exit=3", stderr.getvalue())

        # --json failure still emits one parseable JSON object and nonzero exit.
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_device.subprocess, "run", return_value=completed
        ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = push_device.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(MOCK_DIR / CLAUDE_MOCK),
                    "--json",
                    "--workspace",
                    str(self.tmp),
                ]
            )
        self.assertEqual(rc, 1)
        record = json.loads(stdout.getvalue().strip())
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])
        self.assertEqual(record["send"]["error"], "rpc_failed")
        self.assertEqual(record["send"]["returncode"], 3)

    def test_send_rpc_timeout_spawn_error_invalid_response_and_rejection(self):
        with mock.patch.object(
            push_device.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["mosaico.py"], 20),
        ):
            result = send_rpc("00" * 64, workspace=self.tmp, timeout=1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "timeout")
        self.assertIsNone(result["returncode"])

        with mock.patch.object(
            push_device.subprocess, "run", side_effect=OSError("no python")
        ):
            result = send_rpc("00" * 64, workspace=self.tmp)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "spawn_failed")

        invalid = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="not json\n", stderr=""
        )
        with mock.patch.object(push_device.subprocess, "run", return_value=invalid):
            result = send_rpc("00" * 64, workspace=self.tmp)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "invalid_response")

        rejected = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"ok": false, "error": "gateway_error"}\n',
            stderr="",
        )
        with mock.patch.object(push_device.subprocess, "run", return_value=rejected):
            result = send_rpc("00" * 64, workspace=self.tmp)
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "rpc_rejected")

        ok_proc = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"ok": true, "command": "rpc", "response": {"bytes": [0, 1]}}\n',
            stderr="",
        )
        with mock.patch.object(push_device.subprocess, "run", return_value=ok_proc) as run_mock:
            result = send_rpc(
                "ab" * 64,
                workspace=self.tmp,
                project="projects/token_dial",
                device_id="d1",
            )
        self.assertTrue(result["ok"])
        self.assertIsNone(result["error"])
        self.assertEqual(result["response"]["command"], "rpc")
        argv = run_mock.call_args.args[0]
        self.assertEqual(argv[argv.index("--device-id") + 1], "d1")
        self.assertEqual(argv[argv.index("--payload-hex") + 1], "ab" * 64)

    def test_build_reconcile_command_and_reconcile_device(self):
        cmd = build_reconcile_command(
            workspace=self.tmp,
            project="projects/token_dial",
            device_id="dev-1",
            python="py",
        )
        self.assertEqual(
            cmd[:5],
            ["py", str(self.tmp / "mosaico.py"), "iris", "reconcile", "--project"],
        )
        self.assertEqual(cmd[cmd.index("--project") + 1], "projects/token_dial")
        self.assertEqual(cmd[cmd.index("--device-id") + 1], "dev-1")
        self.assertIn("--json", cmd)
        self.assertNotIn("--device-id", build_reconcile_command(workspace=self.tmp))

        ok_proc = subprocess.CompletedProcess(
            args=[], returncode=0, stdout='{"reconciled": "device:dev-1"}\n', stderr=""
        )
        with mock.patch.object(
            push_device.subprocess, "run", return_value=ok_proc
        ) as run_mock:
            result = reconcile_device(workspace=self.tmp, device_id="dev-1")
        self.assertEqual(result, {"ok": True, "error": None})
        argv = run_mock.call_args.args[0]
        self.assertIn("reconcile", argv)
        kwargs = run_mock.call_args.kwargs
        self.assertEqual(kwargs["timeout"], push_device.DEFAULT_RECONCILE_TIMEOUT_S)
        if os.name == "nt":
            self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)

        with mock.patch.object(
            push_device.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(["mosaico.py"], 30),
        ):
            result = reconcile_device(workspace=self.tmp)
        self.assertEqual(result, {"ok": False, "error": "timeout"})
        with mock.patch.object(
            push_device.subprocess, "run", side_effect=OSError("no python")
        ):
            result = reconcile_device(workspace=self.tmp)
        self.assertEqual(result, {"ok": False, "error": "spawn_failed"})
        failed = subprocess.CompletedProcess(
            args=[], returncode=4, stdout="", stderr='{"ok": false}'
        )
        with mock.patch.object(push_device.subprocess, "run", return_value=failed):
            result = reconcile_device(workspace=self.tmp)
        self.assertEqual(result, {"ok": False, "error": "reconcile_failed"})

    def test_package_lazy_exports(self):
        import av_bridge

        self.assertIs(av_bridge.pack_snapshot, pack_snapshot)
        self.assertIs(av_bridge.unpack_packet, unpack_packet)
        self.assertIs(av_bridge.load_live_snapshot, load_live_snapshot)
        self.assertIs(av_bridge.LoadedSnapshot, LoadedSnapshot)
        self.assertIs(av_bridge.build_rpc_command, build_rpc_command)
        self.assertIs(av_bridge.send_rpc, send_rpc)
        self.assertEqual(av_bridge.PACKET_SIZE, 64)
        with self.assertRaises(AttributeError):
            getattr(av_bridge, "does_not_exist")


if __name__ == "__main__":
    unittest.main()
