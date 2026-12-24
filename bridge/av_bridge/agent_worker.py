"""Token Dial v1.0 Agent Deck background worker.

Polls the device (method 6 ``AGP1``), pushes top-level OpenCode session
snapshots (method 5 ``AGS1``) when they change, handles device-side interrupt
actions, fetches recorded voice clips (method 7 ``AUD1``), transcribes them
locally, prompts the selected OpenCode session, and reports voice status
(method 8 ``AVS1``).

All collaborators are injectable for deterministic tests::

    rpc(service_id, method_id, payload, deadline_ms) -> bytes
    sessions_client.list_sessions()/interrupt(session_id)
    transcriber(wav_bytes) -> str
    prompt_sender(session_id, text) -> bool
    renderer(title, max_w=320, h=20) -> (w, h, bytes) | None
    strip_renderer(text, max_w=320, h=20) -> (w, h, bytes) | None
    now() -> unix seconds

Sensitive data (transcript text, prompt text, audio PCM, credentials) is
never logged; only safe event codes, counts and durations are recorded.
"""

from __future__ import annotations

import io
import json
import math
import os
import re
import struct
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Mapping

try:  # package import
    from . import agent_protocol as proto
    from .opencode_agents import OpenCodeSessions, render_text_strip, render_title_strip
except ImportError:  # pragma: no cover - direct script execution fallback
    import agent_protocol as proto  # type: ignore[no-redef]
    from opencode_agents import (  # type: ignore[no-redef]
        OpenCodeSessions,
        render_text_strip,
        render_title_strip,
    )

SERVICE_ID = proto.AGENT_SERVICE_ID
SYNC_DEADLINE_MS = 1300
POLL_DEADLINE_MS = 1200
VOICE_DEADLINE_MS = 1300
DEFAULT_POLL_INTERVAL_S = 0.2
DEFAULT_SYNC_INTERVAL_S = 2.0
MAX_VOICE_BYTES = 1_000_000
MAX_FETCH_CHUNKS = 512
WAV_SAMPLE_RATE = 16000
WAV_CHANNELS = 1
WAV_SAMPLE_WIDTH = 2

_CODE_RE = re.compile(r"^[a-z0-9_]{1,48}$")


def _clean_code(value: Any, fallback: str = "worker_error") -> str:
    if isinstance(value, str) and _CODE_RE.match(value):
        return value
    return fallback if _CODE_RE.match(fallback) else "worker_error"


def _error_code(exc: Any, fallback: str = "worker_error") -> str:
    code = getattr(exc, "code", None)
    if isinstance(code, str) and _CODE_RE.match(code):
        return code
    return _clean_code(None, fallback)


def _sessions_signature(sessions: list[dict[str, Any]]) -> tuple[Any, ...]:
    return tuple(
        (
            s.get("id"),
            s.get("title"),
            s.get("status"),
            s.get("children_running"),
            s.get("children_total"),
            s.get("updated_ms"),
            s.get("parent_id"),
        )
        for s in sessions
    )


def _build_wav(pcm: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(WAV_CHANNELS)
        writer.setsampwidth(WAV_SAMPLE_WIDTH)
        writer.setframerate(WAV_SAMPLE_RATE)
        writer.writeframes(pcm)
    return buffer.getvalue()


class AgentWorker:
    """Background/agent-deck worker with an injectable, synchronous tick."""

    def __init__(
        self,
        rpc: Callable[..., Any] | None = None,
        *,
        sessions_client: Any = None,
        session_client: Any = None,
        transcriber: Callable[[bytes], Any] | None = None,
        prompt_sender: Callable[[str, str], Any] | None = None,
        renderer: Callable[..., Any] | None = None,
        strip_renderer: Callable[..., Any] | None = None,
        now: Callable[[], Any] | None = None,
        logger: Any = None,
        poll_interval: float = DEFAULT_POLL_INTERVAL_S,
        sync_interval: float = DEFAULT_SYNC_INTERVAL_S,
        status_path: str | os.PathLike[str] | None = None,
    ) -> None:
        self._owned_gateway = None
        if rpc is None:
            try:
                from .gateway_raw_rpc import GatewayRawRpc
            except ImportError:  # pragma: no cover
                from gateway_raw_rpc import GatewayRawRpc  # type: ignore[no-redef]
            gateway = GatewayRawRpc()
            self._owned_gateway = gateway
            rpc = gateway.call
        if not callable(rpc):
            raise TypeError("rpc must be callable")
        self._rpc = rpc
        if sessions_client is None and session_client is not None:
            sessions_client = session_client
        if sessions_client is None:
            sessions_client = OpenCodeSessions()
        self._sessions = sessions_client
        if transcriber is None:
            transcriber = lambda wav: sessions_client.transcribe(wav)
        if prompt_sender is None:
            prompt_sender = lambda sid, text: sessions_client.prompt(sid, text)
        self._transcriber = transcriber
        self._prompt_sender = prompt_sender
        self._renderer = renderer if renderer is not None else render_title_strip
        self._strip_renderer = (
            strip_renderer if strip_renderer is not None else render_text_strip
        )
        self._now = now if callable(now) else (lambda: int(time.time()))
        self._logger = logger
        try:
            poll_value = float(poll_interval)
        except (TypeError, ValueError):
            poll_value = DEFAULT_POLL_INTERVAL_S
        if not math.isfinite(poll_value) or poll_value <= 0:
            poll_value = DEFAULT_POLL_INTERVAL_S
        self.poll_interval = poll_value
        try:
            sync_value = float(sync_interval)
        except (TypeError, ValueError):
            sync_value = DEFAULT_SYNC_INTERVAL_S
        if not math.isfinite(sync_value) or sync_value <= 0:
            sync_value = DEFAULT_SYNC_INTERVAL_S
        self.sync_interval = sync_value

        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._started = False

        self._last_refresh: float | None = None
        self._desired_sessions: list[dict[str, Any]] = []
        self._desired_ready = False
        self._pushed_sessions: list[dict[str, Any]] = []
        self._pushed_sig: tuple[Any, ...] | None = None
        self._pending_sync = False
        self._next_sync_retry_at: float | None = None
        self._last_sync_sent_seq = 0
        self._last_sync_ts: Any = None
        self._selected_index = 0
        self._last_action_seq = 0
        self._last_voice_seq = 0
        self._voice_flags = 0
        self._last_voice_target: dict[str, Any] | None = None
        self._status_path = Path(status_path) if status_path is not None else None
        self._last_poll: dict[str, Any] | None = None
        self._last_event = "init"
        self._error: str | None = None
        self._error_source: str | None = None
        self._consecutive_poll_failures = 0
        self._suppress_first_poll_events = False

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> threading.Thread:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self._thread
            self._stop_event.clear()
            self._started = True
            # A background worker starts against a device that may retain
            # action_seq / voice_seq from a previous host process. Baseline
            # them from the first valid poll so stale events are not replayed.
            self._suppress_first_poll_events = True
            thread = threading.Thread(
                target=self._run,
                name="token-dial-agent-worker",
                daemon=True,
            )
            self._thread = thread
            thread.start()
            return thread

    def stop(self, timeout: float = 2.0) -> bool:
        try:
            budget = max(0.0, float(timeout))
        except (TypeError, ValueError):
            budget = 2.0
        deadline = time.monotonic() + budget
        self._stop_event.set()
        acquired = self._lock.acquire(timeout=budget)
        if acquired:
            try:
                self._started = False
                thread = self._thread
            finally:
                self._lock.release()
        else:
            # A long tick (HTTP timeout / voice transcription) still holds
            # the lock; do not let shutdown hang past the caller's timeout.
            self._started = False
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            try:
                thread.join(timeout=max(0.0, deadline - time.monotonic()))
            except Exception:
                pass
        alive = bool(thread is not None and thread.is_alive())
        if not alive:
            try:
                with self._lock:
                    if self._thread is thread:
                        self._thread = None
                    if self._owned_gateway is not None:
                        gateway = self._owned_gateway
                        self._owned_gateway = None
                        try:
                            gateway.close()
                        except Exception:
                            pass
            except Exception:
                pass
        return not alive

    def _run(self) -> None:
        backoff = 0.5
        while not self._stop_event.is_set():
            try:
                snapshot = self.tick_once()
                if snapshot.get("error") and self._consecutive_poll_failures > 0:
                    delay = backoff
                    backoff = min(2.0, backoff * 2.0)
                else:
                    delay = self.poll_interval
                    backoff = 0.5
            except Exception as exc:  # defensive: thread never dies on error
                with self._lock:
                    self._set_error(
                        _error_code(exc, "worker_internal_error"), "worker"
                    )
                    self._log(f"event=worker_error error={self._error}")
                delay = backoff
                backoff = min(2.0, backoff * 2.0)
            if self._stop_event.wait(delay):
                break

    # -- logging / status --------------------------------------------------

    def _log(self, message: str) -> None:
        logger = self._logger
        if logger is None:
            return
        try:
            if callable(logger):
                logger(message)
            elif hasattr(logger, "info"):
                logger.info(message)
        except Exception:
            pass

    def _write_status_file(self) -> None:
        """Publish non-sensitive worker status for the local console (best effort).

        The payload carries only selection index, session id/title already shown
        by the local agents API, safe event/state codes and timestamps. No
        transcript text, PCM audio or credentials are ever written.
        """
        path = self._status_path
        if path is None:
            return
        try:
            now = self._now()
            if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(float(now)):
                now = time.time()
            payload = {
                "ok": True,
                "updated_at": int(now),
                "selected": self._selected_index,
                "last_event": self._last_event,
                "voice_target": dict(self._last_voice_target) if self._last_voice_target else None,
            }
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            tmp = path.with_name(path.name + ".tmp")
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(raw)
            os.replace(tmp, path)
        except Exception:
            pass

    def _snapshot_locked(self) -> dict[str, Any]:
        thread = self._thread
        running = bool(thread is not None and thread.is_alive())
        error = self._error
        sessions = len(self._pushed_sessions)
        return {
            "running": running,
            "started": self._started,
            "last_sync": self._last_sync_ts,
            "last_refresh": self._last_refresh,
            "selected": self._selected_index,
            "sessions": sessions,
            "session_count": sessions,
            "session_ids": [
                s.get("id") for s in self._pushed_sessions if isinstance(s.get("id"), str)
            ],
            "sync_seq": self._last_sync_sent_seq,
            "last_event": self._last_event,
            "error": error,
            "last_error": error,
            "voice_flags": self._voice_flags,
            "recording": bool(self._voice_flags & 0x01),
            "clip_ready": bool(self._voice_flags & 0x02),
            "voice_seq": self._last_voice_seq,
            "voice_target": (
                dict(self._last_voice_target)
                if self._last_voice_target is not None
                else None
            ),
            "last_action_seq": self._last_action_seq,
        }

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_locked()

    def _set_error(self, code: str, source: str = "worker") -> None:
        self._error = _clean_code(code, "worker_error")
        self._error_source = source

    def _clear_error(self) -> None:
        self._error = None
        self._error_source = None

    # -- synchronous tick --------------------------------------------------

    def _prime_from_device(self, now: float) -> bool:
        """Read the device's retained seq numbers before the first sync.

        The device rejects any sync_seq that is not strictly greater than the
        one it already holds, and the host must not start its own sequence at
        1 after a restart. This passive poll adopts sync/action/voice baselines
        before ``_attempt_push`` runs. A pending voice clip keeps its sequence
        one below the reported value so the normal poll pass handles it after
        the session snapshot is available. Returns False on any poll error so
        the regular tick can retry later.
        """
        try:
            response = self._rpc(
                SERVICE_ID, proto.AGENT_METHOD_POLL, b"", POLL_DEADLINE_MS
            )
        except Exception as exc:
            code = _error_code(exc, "gateway_error")
            self._set_error(code, "poll")
            self._log(f"event=poll_error error={code}")
            return False
        try:
            poll = proto.parse_poll(bytes(response))
        except Exception:
            return False
        self._suppress_first_poll_events = False
        device_sync_seq = int(poll["last_sync_seq"])
        if device_sync_seq > self._last_sync_sent_seq:
            self._last_sync_sent_seq = device_sync_seq
        self._last_action_seq = int(poll["action_seq"])
        voice_seq = int(poll["voice_seq"])
        has_pending_clip = bool(poll.get("clip_ready")) and int(poll["voice_len"]) > 0
        self._last_voice_seq = voice_seq - 1 if has_pending_clip else voice_seq
        self._last_poll = poll
        self._voice_flags = poll["voice_flags"]
        return True

    def tick_once(self) -> dict[str, Any]:
        """Run one refresh/push + poll/action/voice iteration synchronously."""
        with self._lock:
            try:
                raw_now = self._now()
                if (
                    isinstance(raw_now, bool)
                    or not isinstance(raw_now, (int, float))
                    or not math.isfinite(float(raw_now))
                ):
                    now = time.time()
                else:
                    now = float(raw_now)
                if self._suppress_first_poll_events:
                    self._prime_from_device(now)
                self._tick_sync(now)
                self._tick_poll(now)
            except Exception as exc:
                self._set_error(
                    _error_code(exc, "worker_internal_error"), "worker"
                )
                self._log(f"event=worker_error error={self._error}")
            return self._snapshot_locked()

    # -- session sync / AGS1 push -----------------------------------------

    def _tick_sync(self, now: float) -> None:
        refresh_due = (
            self._last_refresh is None
            or (now - self._last_refresh) >= self.sync_interval
        )
        if refresh_due:
            self._last_refresh = now
            raw: Any = None
            try:
                raw = self._sessions.list_sessions()
            except Exception as exc:
                code = _error_code(exc, "sessions_error")
                self._set_error(code, "sync")
                self._log(f"event=sessions_error error={code}")
                raw = None
            if raw is not None:
                if isinstance(raw, Mapping) and isinstance(raw.get("sessions"), list):
                    raw_list: Any = raw["sessions"]
                elif isinstance(raw, (list, tuple)):
                    raw_list = list(raw)
                else:
                    raw_list = None
                if raw_list is None:
                    self._set_error("invalid_sessions", "sync")
                    self._log("event=sessions_error error=invalid_sessions")
                else:
                    normalized = []
                    for item in raw_list:
                        entry = proto.normalize_agent_session(item)
                        if entry is not None:
                            normalized.append(entry)
                    desired = proto.select_agent_sessions(
                        normalized, proto.AGENT_MAX_SESSIONS
                    )
                    self._desired_sessions = desired
                    self._desired_ready = True
                    sig = _sessions_signature(desired)
                    if self._pushed_sig is None or sig != self._pushed_sig:
                        self._pending_sync = True
                    else:
                        self._pending_sync = False
                    if self._pushed_sessions:
                        self._selected_index = min(
                            self._selected_index, len(self._pushed_sessions) - 1
                        )
                    else:
                        self._selected_index = 0
        if (
            self._pending_sync
            and self._desired_ready
            and (
                self._next_sync_retry_at is None
                or now >= self._next_sync_retry_at
            )
        ):
            self._attempt_push(now)

    def _attempt_push(self, now: float) -> None:
        seq = self._last_sync_sent_seq + 1
        if seq > 0xFFFFFFFF:
            self._set_error("sync_seq_exhausted", "sync")
            self._log("event=sync_failed error=sync_seq_exhausted")
            return
        updated = int(now)
        if updated < 0 or updated > 0xFFFFFFFF:
            self._set_error("invalid_sync_time", "sync")
            self._log("event=sync_failed error=invalid_sync_time")
            return
        try:
            packet = proto.pack_agent_sync(
                self._desired_sessions,
                seq,
                updated,
                renderer=self._renderer,
            )
        except Exception as exc:
            code = _error_code(exc, "pack_failed")
            self._set_error(code, "sync")
            self._next_sync_retry_at = now + self.sync_interval
            self._log(f"event=sync_failed error={code}")
            return

        failure: str | None = None
        try:
            requests = proto.split_sync_request(packet)
            for request in requests:
                response = self._rpc(
                    SERVICE_ID, proto.AGENT_METHOD_SYNC, request, SYNC_DEADLINE_MS
                )
                if not isinstance(response, (bytes, bytearray, memoryview)):
                    failure = "sync_bad_response"
                    break
                raw = bytes(response)
                if len(raw) < 1:
                    failure = "sync_bad_response"
                    break
                if raw[0] != 0x00:
                    failure = "sync_rejected" if raw[0] == 0x01 else "sync_status_error"
                    break
        except Exception as exc:
            failure = _error_code(exc, "gateway_error")
        if failure is not None:
            self._set_error(failure, "sync")
            self._next_sync_retry_at = now + self.sync_interval
            self._log(f"event=sync_failed error={failure}")
            return

        self._last_sync_sent_seq = seq
        self._pushed_sessions = [dict(item) for item in self._desired_sessions]
        self._pushed_sig = _sessions_signature(self._pushed_sessions)
        self._pending_sync = False
        self._next_sync_retry_at = None
        self._last_sync_ts = int(now) if float(now).is_integer() else now
        if self._pushed_sessions:
            self._selected_index = max(
                0, min(self._selected_index, len(self._pushed_sessions) - 1)
            )
        else:
            self._selected_index = 0
        self._clear_error()
        self._last_event = "sync"
        self._log(
            f"event=sync seq={seq} sessions={len(self._pushed_sessions)}"
        )

    # -- poll / actions / voice -------------------------------------------

    def _tick_poll(self, now: float) -> None:
        try:
            response = self._rpc(
                SERVICE_ID, proto.AGENT_METHOD_POLL, b"", POLL_DEADLINE_MS
            )
        except Exception as exc:
            self._consecutive_poll_failures += 1
            code = _error_code(exc, "gateway_error")
            self._set_error(code, "poll")
            self._log(f"event=poll_error error={code}")
            return
        if not isinstance(response, (bytes, bytearray, memoryview)):
            self._consecutive_poll_failures += 1
            self._set_error("invalid_poll_response", "poll")
            return
        try:
            poll = proto.parse_poll(bytes(response))
        except Exception:
            # Malformed/short AGP1 is ignored without touching state.
            self._consecutive_poll_failures = 0
            self._log("event=poll_ignored")
            return

        self._consecutive_poll_failures = 0
        self._last_poll = poll
        self._voice_flags = poll["voice_flags"]
        if self._error_source == "poll":
            self._clear_error()
        # Device sync_seq survives host restarts; continue strictly above it.
        device_sync_seq = int(poll["last_sync_seq"])
        if device_sync_seq > self._last_sync_sent_seq:
            self._last_sync_sent_seq = device_sync_seq
        if self._suppress_first_poll_events:
            self._suppress_first_poll_events = False
            # Never replay a retained interrupt action from before this
            # process started. A retained voice clip, however, is an
            # unprocessed user request (the device keeps it visible as
            # CLIP READY); keep its sequence one below the reported value so
            # the normal voice path below handles it on this same poll.
            self._last_action_seq = int(poll["action_seq"])
            voice_seq = int(poll["voice_seq"])
            has_pending_clip = bool(poll.get("clip_ready")) and int(poll["voice_len"]) > 0
            self._last_voice_seq = voice_seq - 1 if has_pending_clip else voice_seq
        count = poll["count"]
        raw_selected = poll["selected_index"]
        pushed_count = len(self._pushed_sessions)
        if raw_selected == 0xFF or count == 0 or pushed_count == 0:
            self._selected_index = 0
        else:
            upper = max(0, min(count, pushed_count) - 1)
            self._selected_index = min(int(raw_selected), upper)

        # Action handling (interrupt).
        if poll["action_seq"] > self._last_action_seq:
            self._last_action_seq = poll["action_seq"]
            if poll["action_code"] == 1:
                index = poll["action_index"]
                if 0 <= index < len(self._pushed_sessions):
                    session = self._pushed_sessions[index]
                    session_id = session.get("id")
                    if isinstance(session_id, str) and session_id:
                        try:
                            self._sessions.interrupt(session_id)
                        except Exception as exc:
                            code = _error_code(exc, "interrupt_failed")
                            self._set_error(code, "action")
                            self._last_event = "interrupt_error"
                            self._log(
                                f"event=interrupt_error idx={index} error={code}"
                            )
                        else:
                            self._last_event = "interrupt"
                            self._log(f"event=interrupt idx={index}")
                    else:
                        self._set_error("invalid_action_index", "action")
                        self._last_event = "action_invalid"
                else:
                    self._set_error("invalid_action_index", "action")
                    self._last_event = "action_invalid"
                    self._log("event=action_invalid")

        # Voice clip handling.
        voice_seq = poll["voice_seq"]
        if voice_seq > self._last_voice_seq:
            self._last_voice_seq = voice_seq
            if poll["voice_len"] > 0:
                self._handle_voice(poll)

    def _render_transcript_strip(self, transcript: str) -> tuple[int, int, bytes] | None:
        renderer = self._strip_renderer
        if not callable(renderer):
            return None
        try:
            try:
                candidate = renderer(transcript, 320, 20)
            except TypeError:
                candidate = renderer(transcript)
            if candidate is None:
                return None
            return proto._normalize_strip(candidate, 320, 20)
        except Exception:
            return None

    def _send_voice_status(
        self, state: int, strip: Any = None
    ) -> tuple[bool, str | None]:
        try:
            payload = proto.build_voice_status(state, strip)
        except Exception:
            return False, "voice_status_payload"
        try:
            response = self._rpc(
                SERVICE_ID,
                proto.AGENT_METHOD_VOICE_STATUS,
                payload,
                VOICE_DEADLINE_MS,
            )
        except Exception as exc:
            code = _error_code(exc, "voice_status_failed")
            self._log(f"event=voice_status_error state={state} error={code}")
            return False, code
        if not isinstance(response, (bytes, bytearray, memoryview)):
            self._log(f"event=voice_status_error state={state} error=bad_response")
            return False, "voice_status_bad_response"
        raw = bytes(response)
        if len(raw) < 1:
            self._log(f"event=voice_status_error state={state} error=bad_response")
            return False, "voice_status_bad_response"
        if raw[0] != proto.VOICE_REPLY_ACCEPTED:
            self._log(f"event=voice_status_error state={state} error=rejected")
            return False, "voice_status_rejected"
        return True, None

    def _voice_fail(self, code: str) -> None:
        safe = _clean_code(code, "voice_error")
        self._set_error(safe, "voice")
        if self._last_voice_target is not None:
            self._last_voice_target["state"] = "error"
            self._last_voice_target["error"] = safe
        self._last_event = "voice_error"
        slot = None
        if self._last_voice_target is not None:
            candidate = self._last_voice_target.get("slot")
            if isinstance(candidate, int):
                slot = candidate
        if slot is not None:
            self._log(f"event=voice_error target=s{slot} error={safe}")
        else:
            self._log(f"event=voice_error error={safe}")
        self._write_status_file()
        try:
            self._send_voice_status(proto.VOICE_STATE_ERROR, None)
        except Exception:
            pass

    def _set_voice_target(
        self, index: int, session: Mapping[str, Any], state: str
    ) -> None:
        """Record which visible session a voice prompt is being sent to."""
        title = session.get("title")
        self._last_voice_target = {
            "index": int(index),
            "slot": int(index) + 1,
            "session_id": session.get("id") if isinstance(session.get("id"), str) else "",
            "title": title if isinstance(title, str) else "",
            "state": state,
            "error": None,
        }
        self._write_status_file()

    def _handle_voice(self, poll: Mapping[str, Any]) -> None:
        count = int(poll.get("count", 0))
        selected = poll.get("selected_index", 0xFF)
        voice_len = int(poll.get("voice_len", 0))
        pushed = self._pushed_sessions
        if (
            count <= 0
            or selected == 0xFF
            or selected < 0
            or selected >= count
            or selected >= len(pushed)
            or not isinstance(pushed[selected].get("id"), str)
            or not pushed[selected].get("id")
        ):
            self._voice_fail("invalid_selection")
            return
        session_id = pushed[selected]["id"]
        self._set_voice_target(selected, pushed[selected], "transcribing")
        if voice_len <= 0 or voice_len > MAX_VOICE_BYTES:
            self._voice_fail("invalid_voice_len")
            return

        # Fetch the clip in AUD1 chunks (offset u32 LE requests).
        chunks: list[bytes] = []
        offset = 0
        iterations = 0
        while offset < voice_len:
            iterations += 1
            if iterations > MAX_FETCH_CHUNKS:
                self._voice_fail("voice_too_many_chunks")
                return
            request = struct.pack("<I", offset)
            try:
                response = self._rpc(
                    SERVICE_ID,
                    proto.AGENT_METHOD_VOICE_CHUNK,
                    request,
                    VOICE_DEADLINE_MS,
                )
            except Exception as exc:
                self._voice_fail(_error_code(exc, "voice_fetch_failed"))
                return
            data, error = proto.parse_voice_chunk(response)
            if error is not None:
                self._voice_fail(f"voice_{error}")
                return
            if not data:
                self._voice_fail("voice_truncated")
                return
            if offset + len(data) > voice_len:
                self._voice_fail("voice_length_mismatch")
                return
            chunks.append(data)
            offset += len(data)
        pcm = b"".join(chunks)
        if len(pcm) != voice_len or not pcm or len(pcm) % 2 != 0:
            self._voice_fail("voice_invalid_pcm")
            return

        try:
            wav_bytes = _build_wav(pcm)
        except Exception:
            self._voice_fail("wav_build_failed")
            return

        # state 1: clear device clip / transcribing.
        ok, code = self._send_voice_status(proto.VOICE_STATE_TRANSCRIBING, None)
        if not ok:
            self._voice_fail(code or "voice_status_failed")
            return

        try:
            text = self._transcriber(wav_bytes)
        except Exception as exc:
            self._voice_fail(_error_code(exc, "transcription_failed"))
            return
        if not isinstance(text, str) or not text.strip():
            self._voice_fail("no_speech")
            return
        transcript = text.strip()

        # state 2: sending.
        if self._last_voice_target is not None:
            self._last_voice_target["state"] = "sending"
            self._write_status_file()
        ok, code = self._send_voice_status(proto.VOICE_STATE_SENDING, None)
        if not ok:
            self._voice_fail(code or "voice_status_failed")
            return

        try:
            result = self._prompt_sender(session_id, transcript)
        except Exception as exc:
            self._voice_fail(_error_code(exc, "prompt_failed"))
            return
        if result is False or (
            isinstance(result, Mapping) and result.get("ok") is False
        ):
            self._voice_fail("prompt_failed")
            return

        # state 3: sent + optional transcript strip.
        if self._last_voice_target is not None:
            self._last_voice_target["state"] = "sent"
        strip = self._render_transcript_strip(transcript)
        ok, code = self._send_voice_status(proto.VOICE_STATE_SENT, strip)
        if not ok:
            if self._last_voice_target is not None:
                self._last_voice_target["state"] = "error"
                self._last_voice_target["error"] = _clean_code(code, "voice_status_failed")
                self._write_status_file()
            self._set_error(code or "voice_status_failed", "voice")
            self._last_event = "voice_sent"
            self._log(
                f"event=voice_sent target=s{selected + 1} error={self._error} "
                f"chars={len(transcript)}"
            )
            return
        self._clear_error()
        self._last_event = "voice_sent"
        self._write_status_file()
        self._log(
            f"event=voice_sent target=s{selected + 1} chars={len(transcript)} "
            f"strip={'yes' if strip else 'no'}"
        )


__all__ = [
    "AgentWorker",
    "SERVICE_ID",
    "SYNC_DEADLINE_MS",
    "POLL_DEADLINE_MS",
    "VOICE_DEADLINE_MS",
    "DEFAULT_POLL_INTERVAL_S",
    "DEFAULT_SYNC_INTERVAL_S",
    "MAX_VOICE_BYTES",
]
