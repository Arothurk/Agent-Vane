"""Token Dial v1.0 OpenCode Agent Deck host helpers (stdlib + optional Pillow).

Provides:

  * :class:`OpenCodeSessions` -- read-only local OpenCode v2 API client for
    session listing/active state/messages, interrupt, prompt, and speech
    transcription. Credentials live only in request headers (service.json
    ``url``/``password`` with Basic user ``opencode``) and are never logged,
    returned, or embedded in exception messages. Errors carry fixed codes.
  * :func:`render_title_strip` / :func:`render_text_strip` -- lazy optional
    Pillow 1bpp MSB-left title/transcript bitmaps (returns ``None`` when
    Pillow/fonts are unavailable; never crashes the worker).
  * Agent Deck wire-protocol codecs re-exported from ``agent_protocol``:
    ``pack_agent_sync`` (AGS1), ``parse_poll`` (AGP1),
    ``build_voice_status`` (AVS1), ``parse_voice_chunk`` (AUD1).

Speech transcription priority (zero cloud calls by default):
  1. Local offline Hex Qwen3-ASR CLI (``hex transcribe <wav> --language zh
     --json``), discovered via ``TOKEN_DIAL_HEX_BIN``, ``PATH`` (``hex``), or
     ``%APPDATA%/hex/versions/<ver>/hex.exe`` (highest version) with
     ``%LOCALAPPDATA%/Programs/Hex/hex.exe`` fallback.
  2. Local Windows offline ``zh-CN`` SAPI (``System.Speech``
     ``SpeechRecognitionEngine`` + DictationGrammar via PowerShell reading a
     temporary WAV and writing a UTF-8 result file).
  3. Cloud OpenCode ``POST /api/experimental/generate/transcription`` is
     strictly opt-in: attempted only when ``TOKEN_DIAL_ASR_MODEL`` is
     explicitly set to ``providerID/modelID``. With the variable unset no
     transcription HTTP request is ever made.

No request/response/body/audio/credential logging.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Mapping

from .agent_protocol import (  # re-exported public codec API
    AGENT_FLAG_DEMO,
    AGENT_FLAG_HOST_LIVE,
    AGENT_MAX_SESSIONS,
    AGENT_MAX_TITLE_H,
    AGENT_MAX_TITLE_W,
    AGENT_MAX_TOTAL_BYTES,
    AGENT_METHOD_POLL,
    AGENT_METHOD_SYNC,
    AGENT_METHOD_VOICE_CHUNK,
    AGENT_METHOD_VOICE_STATUS,
    AGENT_PROTOCOL_VERSION,
    AGENT_SERVICE_ID,
    AGP1_MAGIC,
    AGP1_SIZE,
    AGS1_MAGIC,
    AUD1_MAGIC,
    AUD1_MAX_CHUNK,
    AVS1_MAGIC,
    ProtocolError,
    build_poll,
    build_voice_chunk,
    build_voice_status,
    normalize_agent_session,
    pack_agent_sync,
    parse_poll,
    parse_voice_chunk,
    select_agent_sessions,
)

DEFAULT_OPENCODE_STATE_ENV = "TOKEN_DIAL_OPENCODE_STATE"
DEFAULT_OPENCODE_STATE_REL = Path(".local") / "state" / "opencode" / "service.json"
DEFAULT_OPENCODE_USER = "opencode"
DEFAULT_HTTP_TIMEOUT_S = 5.0
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
DEFAULT_SAPI_TIMEOUT_S = 30.0

ASR_MODEL_ENV = "TOKEN_DIAL_ASR_MODEL"
CLI_ENV = "TOKEN_DIAL_OPENCODE_CLI"
FONT_ENV = "TOKEN_DIAL_FONT"
HEX_BIN_ENV = "TOKEN_DIAL_HEX_BIN"
DEFAULT_HEX_LANGUAGE = "zh"
DEFAULT_HEX_TIMEOUT_S = 30.0

_CODE_RE = re.compile(r"^[a-z0-9_]{1,48}$")
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_MAX_PROMPT_CHARS = 8000
_MAX_AUDIO_BYTES = 4_000_000
_TRANSCRIPTION_PROMPT = "Transcribe the speech. Output only the transcript text."


class OpenCodeAgentsError(ValueError):
    """Fixed-code OpenCode Agents error (never contains credentials/bodies)."""

    def __init__(self, code: str = "opencode_error") -> None:
        if not isinstance(code, str) or not _CODE_RE.match(code):
            code = "opencode_error"
        self.code = code
        super().__init__(code)


class TranscriptionError(OpenCodeAgentsError):
    """Fixed-code speech transcription failure."""

    def __init__(self, code: str = "transcription_failed") -> None:
        super().__init__(code)


# ---------------------------------------------------------------------------
# State discovery / low-level HTTP
# ---------------------------------------------------------------------------


def default_state_path(environ: Mapping[str, str] | None = None) -> Path:
    env = os.environ if environ is None else environ
    raw = env.get(DEFAULT_OPENCODE_STATE_ENV)
    if isinstance(raw, str) and raw.strip():
        return Path(raw.strip()).expanduser()
    return Path.home() / DEFAULT_OPENCODE_STATE_REL


def state_file_exists(environ: Mapping[str, str] | None = None) -> bool:
    try:
        return default_state_path(environ).is_file()
    except (OSError, ValueError):
        return False


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def _validate_service_url(value: Any) -> str:
    if not isinstance(value, str):
        raise OpenCodeAgentsError("state_invalid")
    text = value.strip()
    if not text or any(ord(ch) < 0x20 or ch.isspace() for ch in text):
        raise OpenCodeAgentsError("state_invalid")
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError:
        raise OpenCodeAgentsError("state_invalid") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise OpenCodeAgentsError("state_invalid")
    if parts.username is not None or parts.password is not None:
        raise OpenCodeAgentsError("state_invalid")
    if parts.scheme == "http" and parts.hostname.lower() not in (
        "127.0.0.1",
        "localhost",
        "::1",
    ):
        raise OpenCodeAgentsError("state_invalid")
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, (parts.path or "").rstrip("/"), parts.query, "")
    )


def _status_code(status: Any) -> str:
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status == 404:
        return "not_found"
    if status == 409:
        return "conflict"
    if status == 422:
        return "unprocessable"
    if status == 429:
        return "rate_limited"
    if isinstance(status, int) and not isinstance(status, bool):
        return f"http_{status}"
    return "http_error"


def _validate_session_id(session_id: Any) -> str:
    if not isinstance(session_id, str):
        raise OpenCodeAgentsError("invalid_session_id")
    text = session_id.strip()
    if not _SESSION_ID_RE.match(text):
        raise OpenCodeAgentsError("invalid_session_id")
    return text


def _validate_timeout(timeout: Any) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise OpenCodeAgentsError("invalid_timeout")
    value = float(timeout)
    if not math.isfinite(value) or value <= 0 or value > 120:
        raise OpenCodeAgentsError("invalid_timeout")
    return value


class OpenCodeSessions:
    """Local OpenCode v2 API client with injectable transport/runner hooks."""

    def __init__(
        self,
        state_file: str | os.PathLike[str] | None = None,
        *,
        state_path: str | os.PathLike[str] | None = None,
        timeout: float = DEFAULT_HTTP_TIMEOUT_S,
        environ: Mapping[str, str] | None = None,
        http_request: Callable[..., Any] | None = None,
        runner: Callable[..., Any] | None = None,
        prompt_runner: Callable[..., Any] | None = None,
        sapi_runner: Callable[..., Any] | None = None,
        hex_runner: Callable[..., Any] | None = None,
        asr_model: str | None = None,
        cli_command_builder: Callable[[str, str], list[str]] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if state_file is None and state_path is not None:
            state_file = state_path
        self._state_file = Path(state_file).expanduser() if state_file else None
        self.timeout = _validate_timeout(timeout)
        self._environ = environ
        self._http_request = http_request
        self._prompt_runner = prompt_runner if prompt_runner is not None else runner
        self._sapi_runner = sapi_runner
        self._hex_runner = hex_runner
        self._asr_model = asr_model
        self._cli_command_builder = cli_command_builder
        self._clock = clock or time.time

    # -- credentials / transport -------------------------------------------

    def _env(self) -> Mapping[str, str]:
        return os.environ if self._environ is None else self._environ

    def _state_path(self) -> Path:
        if self._state_file is not None:
            return self._state_file
        return default_state_path(self._env())

    def state_available(self) -> bool:
        try:
            return self._state_path().is_file()
        except (OSError, ValueError):
            return False

    def _load_service(self) -> tuple[str, str]:
        path = self._state_path()
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise OpenCodeAgentsError("state_unavailable") from None
        except (OSError, UnicodeDecodeError):
            raise OpenCodeAgentsError("state_unavailable") from None
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            raise OpenCodeAgentsError("state_invalid") from None
        if not isinstance(data, Mapping):
            raise OpenCodeAgentsError("state_invalid")
        url = _validate_service_url(data.get("url"))
        password = data.get("password")
        if not isinstance(password, str) or not password:
            raise OpenCodeAgentsError("state_invalid")
        if any(ch in password for ch in ("\r", "\n", "\x00")):
            raise OpenCodeAgentsError("state_invalid")
        return url, password

    @staticmethod
    def _urllib_request(
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | None,
        timeout: float,
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(
            url, data=body, headers=dict(headers), method=method
        )
        opener = urllib.request.build_opener(_NoRedirectHandler())
        try:
            with opener.open(request, timeout=timeout) as response:
                status = getattr(response, "status", None) or response.getcode()
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            status = getattr(exc, "code", 0)
            try:
                raw = exc.read(MAX_RESPONSE_BYTES + 1)
            except Exception:  # pragma: no cover - defensive
                raw = b""
            try:
                exc.close()
            except Exception:  # pragma: no cover
                pass
        except (socket.timeout, TimeoutError):
            raise OpenCodeAgentsError("timeout") from None
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise OpenCodeAgentsError("timeout") from None
            raise OpenCodeAgentsError("network_error") from None
        except Exception:
            raise OpenCodeAgentsError("network_error") from None
        if not isinstance(status, int) or isinstance(status, bool):
            raise OpenCodeAgentsError("invalid_response")
        if len(raw) > MAX_RESPONSE_BYTES:
            raise OpenCodeAgentsError("response_too_large")
        return status, bytes(raw)

    def _raw_request(
        self,
        method: str,
        path: str,
        body_obj: Any = None,
    ) -> tuple[int, bytes]:
        base_url, password = self._load_service()
        token = base64.b64encode(
            f"{DEFAULT_OPENCODE_USER}:{password}".encode("utf-8")
        ).decode("ascii")
        headers = {
            "Authorization": "Basic " + token,
            "Accept": "application/json",
            "User-Agent": "token-dial-bridge/1.0",
        }
        body: bytes | None = None
        if body_obj is not None:
            try:
                body = json.dumps(
                    body_obj, ensure_ascii=False, separators=(",", ":")
                ).encode("utf-8")
            except (TypeError, ValueError):
                raise OpenCodeAgentsError("invalid_request") from None
            headers["Content-Type"] = "application/json"
        elif method in ("POST", "PUT", "PATCH"):
            body = b""
        url = base_url + path
        requester = self._http_request or self._urllib_request
        try:
            result = requester(method, url, headers, body, self.timeout)
        except OpenCodeAgentsError:
            raise
        except (socket.timeout, TimeoutError):
            raise OpenCodeAgentsError("timeout") from None
        except Exception:
            raise OpenCodeAgentsError("network_error") from None
        if not isinstance(result, (tuple, list)) or len(result) != 2:
            raise OpenCodeAgentsError("invalid_response")
        status, raw = result
        if not isinstance(status, int) or isinstance(status, bool):
            raise OpenCodeAgentsError("invalid_response")
        if isinstance(raw, str):
            raw = raw.encode("utf-8", "replace")
        if not isinstance(raw, (bytes, bytearray)):
            raise OpenCodeAgentsError("invalid_response")
        raw_bytes = bytes(raw)
        if len(raw_bytes) > MAX_RESPONSE_BYTES:
            raise OpenCodeAgentsError("response_too_large")
        return status, raw_bytes

    def _request_json(self, method: str, path: str, body_obj: Any = None) -> Any:
        status, raw = self._raw_request(method, path, body_obj)
        if not (200 <= status < 300):
            raise OpenCodeAgentsError(_status_code(status))
        if not raw.strip():
            return {}
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise OpenCodeAgentsError("invalid_json") from None
        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            raise OpenCodeAgentsError("invalid_json") from None

    # -- session API -------------------------------------------------------

    @staticmethod
    def _active_map(data: Any) -> dict[str, str]:
        if not isinstance(data, Mapping):
            raise OpenCodeAgentsError("invalid_payload")
        container = data.get("data", data)
        if not isinstance(container, Mapping):
            raise OpenCodeAgentsError("invalid_payload")
        result: dict[str, str] = {}
        for key, value in container.items():
            if not isinstance(key, str):
                continue
            if isinstance(value, Mapping) and isinstance(value.get("type"), str):
                result[key] = value["type"]
        return result

    def active_ids(self) -> set[str]:
        """Return ids whose active-map type is ``running``."""
        payload = self._request_json("GET", "/api/session/active")
        active = self._active_map(payload)
        return {key for key, kind in active.items() if kind == "running"}

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise OpenCodeAgentsError("invalid_limit")
        status, raw = self._raw_request("GET", "/api/session")
        if not (200 <= status < 300):
            raise OpenCodeAgentsError(_status_code(status))
        sessions_payload = self._parse_json(raw)
        items = self._extract_session_items(sessions_payload)

        active_payload = self._request_json("GET", "/api/session/active")
        active = self._active_map(active_payload)

        normalized: list[dict[str, Any]] = []
        raw_children: dict[str, dict[str, int]] = {}
        raw_parents: dict[str, str | None] = {}
        for raw_item in items:
            if not isinstance(raw_item, Mapping):
                continue
            raw_id = raw_item.get("id")
            if not isinstance(raw_id, str) or not raw_id.strip():
                continue
            parent_raw = raw_item.get("parentID")
            if parent_raw is None:
                parent_raw = raw_item.get("parent_id")
            parent = parent_raw if isinstance(parent_raw, str) and parent_raw else None
            raw_parents[raw_id] = parent
            model = raw_item.get("model")
            if isinstance(model, Mapping):
                provider = model.get("providerID") if isinstance(model.get("providerID"), str) else ""
                model_id = model.get("id") if isinstance(model.get("id"), str) else ""
                variant = model.get("variant") if isinstance(model.get("variant"), str) else ""
                model_text = f"{provider}/{model_id}" if provider and model_id else (model_id or provider)
                if model_text and variant:
                    model_text += f"#{variant}"
            elif isinstance(model, str):
                model_text = model
            else:
                model_text = ""
            time_map = raw_item.get("time")
            updated_ms = 0
            if isinstance(time_map, Mapping):
                value = time_map.get("updated")
                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                    updated_ms = max(0, int(value))
            location = raw_item.get("location")
            directory = ""
            if isinstance(location, Mapping) and isinstance(location.get("directory"), str):
                directory = location["directory"]
            kind = active.get(raw_id, "idle")
            status_value = "running" if kind == "running" else "idle"
            normalized.append(
                {
                    "id": raw_id,
                    "title": " ".join(str(raw_item.get("title") or "").split())[:300],
                    "parent_id": parent,
                    "status": status_value,
                    "agent": raw_item.get("agent") if isinstance(raw_item.get("agent"), str) else "",
                    "model": model_text,
                    "updated_ms": updated_ms,
                    "directory": directory,
                    "children_running": 0,
                    "children_total": 0,
                }
            )

        by_id = {item["id"]: item for item in normalized}
        for raw_id, parent in raw_parents.items():
            if parent and parent in by_id:
                entry = raw_children.setdefault(parent, {"running": 0, "total": 0})
                entry["total"] += 1
                # Direct child running state from active map; grandchildren are
                # not counted toward the parent's direct summary.
                if active.get(raw_id, "idle") == "running":
                    entry["running"] += 1

        roots: list[dict[str, Any]] = []
        for item in normalized:
            if item["parent_id"]:
                continue
            counts = raw_children.get(item["id"], {"running": 0, "total": 0})
            item["children_running"] = max(0, min(255, int(counts["running"])))
            item["children_total"] = max(0, min(255, int(counts["total"])))
            roots.append(item)
        roots.sort(key=lambda s: (-int(s["updated_ms"]), s["id"]))
        return roots[:limit]

    @staticmethod
    def _parse_json(raw: bytes) -> Any:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise OpenCodeAgentsError("invalid_json") from None
        if not text.strip():
            raise OpenCodeAgentsError("invalid_json")
        try:
            return json.loads(text)
        except (json.JSONDecodeError, ValueError):
            raise OpenCodeAgentsError("invalid_json") from None

    @staticmethod
    def _extract_session_items(payload: Any) -> list[Any]:
        if isinstance(payload, Mapping):
            data = payload.get("data")
            if isinstance(data, list):
                return data
            raise OpenCodeAgentsError("invalid_payload")
        if isinstance(payload, list):
            return payload
        raise OpenCodeAgentsError("invalid_payload")

    def interrupt(self, session_id: str) -> bool:
        sid = _validate_session_id(session_id)
        quoted = urllib.parse.quote(sid, safe="")
        payload = self._request_json("POST", f"/api/session/{quoted}/interrupt", {})
        if isinstance(payload, Mapping):
            interrupted = payload.get("interrupted", True)
            return bool(interrupted)
        return True

    def prompt(self, session_id: str, text: str) -> bool:
        sid = _validate_session_id(session_id)
        if not isinstance(text, str) or not text.strip():
            raise OpenCodeAgentsError("invalid_prompt")
        if len(text) > _MAX_PROMPT_CHARS:
            raise OpenCodeAgentsError("prompt_too_long")
        quoted = urllib.parse.quote(sid, safe="")
        message_id = "msg_" + uuid.uuid4().hex
        body = {"id": message_id, "text": text}
        primary_error: str | None = None
        try:
            status, raw = self._raw_request(
                "POST", f"/api/session/{quoted}/prompt", body
            )
            if not (200 <= status < 300):
                primary_error = _status_code(status)
            else:
                if raw.strip():
                    self._parse_json(raw)
                return True
        except OpenCodeAgentsError as exc:
            primary_error = exc.code
        runner = self._prompt_runner
        if runner is None:
            if sys.platform != "win32" and not (
                shutil.which("opencode") or shutil.which("opencode-cli")
            ):
                raise OpenCodeAgentsError("prompt_failed") from None
            try:
                success = self._run_default_prompt_cli(sid, text)
            except OpenCodeAgentsError:
                raise OpenCodeAgentsError("prompt_failed") from None
        else:
            try:
                result = runner(sid, text)
            except Exception:
                raise OpenCodeAgentsError("prompt_failed") from None
            if isinstance(result, Mapping) and result.get("ok") is False:
                success = False
            else:
                success = result is not False
        if success:
            return True
        raise OpenCodeAgentsError("prompt_failed")

    # -- prompt CLI fallback (only when HTTP API is unavailable) -----------

    def _find_cli(self) -> str | None:
        env = self._env()
        explicit = env.get(CLI_ENV)
        if isinstance(explicit, str) and explicit.strip():
            candidate = explicit.strip()
            if Path(candidate).expanduser().is_file() or shutil.which(candidate):
                return str(Path(candidate).expanduser()) if Path(candidate).expanduser().is_file() else shutil.which(candidate)
            return None
        for name in ("opencode-cli", "opencode"):
            found = shutil.which(name)
            if found:
                return found
        if sys.platform == "win32":
            local = self._env().get("LOCALAPPDATA")
            if local:
                candidate = (
                    Path(local)
                    / "Programs"
                    / "@opencode-aidesktop"
                    / "opencode-cli.exe"
                )
                if candidate.is_file():
                    return str(candidate)
        return None

    def _build_prompt_cli_command(self, cli: str, session_id: str, text: str) -> list[str]:
        if self._cli_command_builder is not None:
            return list(self._cli_command_builder(session_id, text))
        return [cli, "run", "--session", session_id, "--format", "json", text]

    def _run_default_prompt_cli(self, session_id: str, text: str) -> bool:
        cli = self._find_cli()
        if not cli:
            raise OpenCodeAgentsError("cli_unavailable")
        command = self._build_prompt_cli_command(cli, session_id, text)
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "close_fds": True,
        }
        if sys.platform == "win32":
            # CREATE_NO_WINDOW (not DETACHED_PROCESS): a detached console app
            # gets a visible Windows Terminal window on Windows 11.
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            kwargs["start_new_session"] = True
        try:
            subprocess.Popen(command, **kwargs)
        except OSError:
            raise OpenCodeAgentsError("cli_unavailable") from None
        return True

    # -- messages (read-only convenience) ----------------------------------

    def messages(self, session_id: str, limit: int = 3) -> list[dict[str, Any]]:
        sid = _validate_session_id(session_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 50):
            raise OpenCodeAgentsError("invalid_limit")
        quoted = urllib.parse.quote(sid, safe="")
        payload = self._request_json(
            "GET", f"/api/session/{quoted}/message?limit={limit}"
        )
        if isinstance(payload, Mapping):
            items = payload.get("data")
        else:
            items = payload
        if not isinstance(items, list):
            raise OpenCodeAgentsError("invalid_payload")
        result: list[dict[str, Any]] = []
        for item in items[:limit]:
            if not isinstance(item, Mapping):
                continue
            texts: list[str] = []
            tools: list[str] = []
            content = item.get("content")
            if isinstance(content, list):
                for block in content:
                    if not isinstance(block, Mapping):
                        continue
                    kind = block.get("type")
                    if kind == "text" and isinstance(block.get("text"), str):
                        cleaned = " ".join(block["text"].split())
                        if cleaned:
                            texts.append(cleaned[:2000])
                    elif kind == "tool" and isinstance(block.get("name"), str):
                        name = block["name"].strip()[:80]
                        if name:
                            tools.append(name)
            result.append(
                {
                    "id": item.get("id") if isinstance(item.get("id"), str) else "",
                    "type": item.get("type") if isinstance(item.get("type"), str) else "",
                    "text": " ".join(texts)[:2000],
                    "tools": tools,
                }
            )
        return result

    # -- transcription (local SAPI default; cloud strictly opt-in) ---------

    def _asr_model_spec(self) -> tuple[str, str] | None:
        spec = self._asr_model
        if spec is None:
            raw = self._env().get(ASR_MODEL_ENV)
            spec = raw if isinstance(raw, str) else None
        if not isinstance(spec, str):
            return None
        text = spec.strip()
        if not text or "/" not in text:
            return None
        provider, model_id = text.split("/", 1)
        provider = provider.strip()
        model_id = model_id.strip()
        if not provider or not model_id:
            return None
        if len(provider) > 80 or len(model_id) > 120:
            return None
        return provider, model_id

    def _cloud_transcribe(
        self, wav_bytes: bytes, language: str, provider: str, model_id: str
    ) -> str | None:
        body = {
            "model": {"id": model_id, "providerID": provider},
            "audio": {
                "data": base64.b64encode(wav_bytes).decode("ascii"),
                "mime": "audio/wav",
                "name": "clip.wav",
            },
            "language": language,
            "prompt": _TRANSCRIPTION_PROMPT,
        }
        try:
            payload = self._request_json(
                "POST", "/api/experimental/generate/transcription", body
            )
        except OpenCodeAgentsError:
            return None
        data = payload.get("data") if isinstance(payload, Mapping) else None
        text = data.get("text") if isinstance(data, Mapping) else None
        if not isinstance(text, str) and isinstance(payload, Mapping):
            fallback = payload.get("text")
            if isinstance(fallback, str):
                text = fallback
        if not isinstance(text, str):
            return None
        cleaned = text.strip()
        return cleaned or None

    def transcribe(self, wav_bytes: bytes, language: str = "zh") -> str:
        """Transcribe WAV audio offline: local Hex Qwen3-ASR, then SAPI, then opt-in cloud.

        Cloud OpenCode transcription is only attempted when
        ``TOKEN_DIAL_ASR_MODEL`` (or ``asr_model``) is explicitly configured.
        """
        if not isinstance(wav_bytes, (bytes, bytearray, memoryview)):
            raise TranscriptionError("invalid_audio")
        raw = bytes(wav_bytes)
        if not raw or len(raw) > _MAX_AUDIO_BYTES:
            raise TranscriptionError("invalid_audio")
        if not isinstance(language, str) or not language.strip():
            language = "zh"
        language = language.strip()[:16]

        # 1) Local offline Hex Qwen3-ASR CLI (default, zero cloud calls).
        hex_runner = self._hex_runner or _default_hex_transcribe
        try:
            hex_text = hex_runner(raw, language)
        except Exception:
            hex_text = None
        if isinstance(hex_text, str):
            cleaned = hex_text.strip()
            if cleaned:
                return cleaned

        # 2) Local Windows SAPI zh-CN fallback (zero cloud calls).
        sapi = self._sapi_runner or _default_sapi_transcribe
        try:
            local_text = sapi(raw, language)
        except Exception:
            local_text = None
        if isinstance(local_text, str):
            cleaned = local_text.strip()
            if cleaned:
                return cleaned

        # 3) Cloud is strictly opt-in via explicit model configuration.
        model = self._asr_model_spec()
        if model is not None:
            cloud_text = self._cloud_transcribe(raw, language, model[0], model[1])
            if cloud_text:
                return cloud_text
        raise TranscriptionError("transcription_failed")


# ---------------------------------------------------------------------------
# Local offline Hex Qwen3-ASR CLI helpers (default transcription path)
# ---------------------------------------------------------------------------


def _version_key(name: str) -> tuple[int, ...]:
    parts = tuple(int(part) for part in re.findall(r"\d+", name))
    return parts or (0,)


def find_hex_binary(environ: Mapping[str, str] | None = None) -> str | None:
    """Locate the local Hex CLI executable (no cloud/service calls)."""
    env = os.environ if environ is None else environ
    explicit = env.get(HEX_BIN_ENV)
    if isinstance(explicit, str) and explicit.strip():
        raw = explicit.strip()
        candidate = Path(raw).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(raw)
        return found or None
    found = shutil.which("hex")
    if found:
        return found
    if sys.platform == "win32":
        appdata = env.get("APPDATA")
        if isinstance(appdata, str) and appdata.strip():
            versions = Path(appdata) / "hex" / "versions"
            if versions.is_dir():
                candidates: list[tuple[tuple[int, ...], str]] = []
                try:
                    entries = list(versions.iterdir())
                except OSError:
                    entries = []
                for entry in entries:
                    try:
                        exe = entry / "hex.exe"
                        if entry.is_dir() and exe.is_file():
                            candidates.append((_version_key(entry.name), str(exe)))
                    except OSError:
                        continue
                if candidates:
                    candidates.sort(key=lambda item: (item[0], item[1]))
                    return candidates[-1][1]
        localappdata = env.get("LOCALAPPDATA")
        if isinstance(localappdata, str) and localappdata.strip():
            fallback = Path(localappdata) / "Programs" / "Hex" / "hex.exe"
            if fallback.is_file():
                return str(fallback)
    return None


def build_hex_transcribe_command(
    hex_binary: str | os.PathLike[str],
    wav_path: str | os.PathLike[str],
    language: str = "zh",
) -> list[str]:
    lang = (language or "zh").strip()[:16] or "zh"
    return [
        str(hex_binary),
        "transcribe",
        str(wav_path),
        "--language",
        lang,
        "--json",
    ]


def _parse_hex_transcript(stdout: Any) -> str | None:
    if not isinstance(stdout, str):
        return None
    text = stdout.strip()
    if not text:
        return None
    payload = None
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                payload = json.loads(text[start : end + 1])
            except (json.JSONDecodeError, ValueError):
                payload = None
    if not isinstance(payload, Mapping):
        return None
    value = payload.get("text")
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _default_hex_transcribe(wav_bytes: bytes, language: str = "zh") -> str | None:
    binary = find_hex_binary()
    if not binary:
        return None
    wav_path: str | None = None
    try:
        fd, wav_path = tempfile.mkstemp(prefix="td_hex_", suffix=".wav")
        with os.fdopen(fd, "wb") as handle:
            handle.write(wav_bytes)
        command = build_hex_transcribe_command(binary, wav_path, language)
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "timeout": DEFAULT_HEX_TIMEOUT_S,
            "check": False,
        }
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW")
        try:
            proc = subprocess.run(command, **kwargs)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return None
        if proc.returncode != 0:
            return None
        return _parse_hex_transcript(proc.stdout)
    except OSError:
        return None
    finally:
        if wav_path:
            try:
                Path(wav_path).unlink()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Windows SAPI offline transcription helpers (testable command builder)
# ---------------------------------------------------------------------------


def _sapi_culture(language: str = "zh") -> str:
    value = (language or "zh").strip()
    lowered = value.lower().replace("_", "-")
    if lowered in ("zh", "zh-cn", "zh-hans", "zh-hans-cn"):
        return "zh-CN"
    if lowered in ("zh-tw", "zh-hant", "zh-hant-tw"):
        return "zh-TW"
    if lowered in ("en", "en-us"):
        return "en-US"
    if re.match(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$", value):
        return value
    return "zh-CN"


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def build_sapi_script(
    wav_path: str | os.PathLike[str],
    result_path: str | os.PathLike[str],
    language: str = "zh",
) -> str:
    """Build the PowerShell script that runs offline System.Speech recognition."""
    culture = _sapi_culture(language)
    return (
        "$ErrorActionPreference = 'Stop'\n"
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n"
        "Add-Type -AssemblyName System.Speech\n"
        f"$culture = [System.Globalization.CultureInfo]::new({_ps_quote(culture)})\n"
        "$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)\n"
        "try {\n"
        "  $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))\n"
        f"  $engine.SetInputToWaveFile({_ps_quote(str(wav_path))})\n"
        "  $result = $engine.Recognize()\n"
        "  if ($null -ne $result) {\n"
        f"    $text = [string]$result.Text\n"
        f"    [System.IO.File]::WriteAllText({_ps_quote(str(result_path))}, $text, (New-Object System.Text.UTF8Encoding($false)))\n"
        "  }\n"
        "} finally {\n"
        "  $engine.Dispose()\n"
        "}\n"
    )


def build_sapi_command(
    wav_path: str | os.PathLike[str],
    result_path: str | os.PathLike[str],
    language: str = "zh",
    powershell: str | None = None,
) -> list[str]:
    """Build argv for PowerShell offline SAPI recognition (no shell=True)."""
    exe = powershell or os.environ.get("TOKEN_DIAL_POWERSHELL") or "powershell.exe"
    script = build_sapi_script(wav_path, result_path, language)
    return [
        exe,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]


def _default_sapi_transcribe(wav_bytes: bytes, language: str = "zh") -> str | None:
    if sys.platform != "win32":
        return None
    wav_path: str | None = None
    result_path: str | None = None
    try:
        fd, wav_path = tempfile.mkstemp(prefix="td_sapi_", suffix=".wav")
        with os.fdopen(fd, "wb") as handle:
            handle.write(wav_bytes)
        fd2, result_path = tempfile.mkstemp(prefix="td_sapi_", suffix=".txt")
        os.close(fd2)
        command = build_sapi_command(wav_path, result_path, language)
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "timeout": DEFAULT_SAPI_TIMEOUT_S,
            "check": False,
        }
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW")
        try:
            proc = subprocess.run(command, **kwargs)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return None
        if proc.returncode != 0:
            return None
        try:
            text = Path(result_path).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return None
        return text or None
    except OSError:
        return None
    finally:
        for target in (wav_path, result_path):
            if target:
                try:
                    Path(target).unlink()
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# 1bpp title / text strip rendering (Pillow optional, lazy import)
# ---------------------------------------------------------------------------

_STRIP_CACHE_LOCK = threading.Lock()
_STRIP_CACHE: "OrderedDict[tuple[str, int, int], tuple[int, int, bytes] | None]" = OrderedDict()
_STRIP_CACHE_MAX = 64


def _squash_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = "".join(
        " " if (ch.isspace() or ord(ch) < 0x20) else ch for ch in value
    )
    return " ".join(cleaned.split())


def _font_candidates() -> list[str]:
    candidates: list[str] = []
    env_font = os.environ.get(FONT_ENV)
    if isinstance(env_font, str) and env_font.strip():
        candidates.append(env_font.strip())
    if sys.platform == "win32":
        fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for name in (
            "msyh.ttc",
            "msyhbd.ttc",
            "simhei.ttf",
            "simsun.ttc",
            "segoeui.ttf",
            "arial.ttf",
        ):
            candidates.append(str(fonts_dir / name))
    elif sys.platform == "darwin":
        for path in (
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/Library/Fonts/Arial Unicode.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ):
            candidates.append(path)
    else:
        for path in (
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ):
            candidates.append(path)
    return candidates


def _pack_1bpp_lsb_mask(width: int, height: int, pixels: Any) -> bytes:
    row_bytes = (width + 7) // 8
    out = bytearray(row_bytes * height)
    for y in range(height):
        base = y * row_bytes
        for x in range(width):
            if pixels[x, y] >= 96:
                out[base + (x >> 3)] |= 0x80 >> (x & 7)
    return bytes(out)


@lru_cache(maxsize=_STRIP_CACHE_MAX)
def _render_strip_cached(text: str, max_w: int, height: int) -> tuple[int, int, bytes] | None:
    try:
        from PIL import Image, ImageDraw, ImageFont  # lazy optional dependency
    except Exception:
        return None
    font = None
    size = max(6, height)
    for candidate in _font_candidates():
        if not candidate or not os.path.isfile(candidate):
            continue
        try:
            font = ImageFont.truetype(candidate, size)
            break
        except Exception:
            font = None
    if font is None:
        return None

    def measure(value: str) -> int:
        try:
            bbox = font.getbbox(value)
            return max(0, int(math.ceil(bbox[2] - bbox[0])))
        except Exception:
            try:
                return max(0, int(math.ceil(font.getlength(value))))
            except Exception:
                return max_w + 1

    display = text
    if measure(display) > max_w:
        ellipsis = "..."
        if measure(ellipsis) > max_w:
            ellipsis = "."
        low, high = 0, len(text)
        best = ""
        while low <= high:
            mid = (low + high) // 2
            candidate = text[:mid].rstrip() + ellipsis
            if measure(candidate) <= max_w:
                best = candidate
                low = mid + 1
            else:
                high = mid - 1
        display = best or (text[:1] if measure(text[:1]) <= max_w else "")
    if not display:
        return None
    width = max(1, min(max_w, measure(display) + 1))
    try:
        image = Image.new("L", (width, height), 0)
        draw = ImageDraw.Draw(image)
        try:
            draw.text((0, height // 2), display, font=font, fill=255, anchor="lm")
        except Exception:
            draw.text((0, 0), display, font=font, fill=255)
        pixels = image.load()
        packed = _pack_1bpp_lsb_mask(width, height, pixels)
    except Exception:
        return None
    return width, height, packed


def _render_strip(text: Any, max_w: int = 320, h: int = 20) -> tuple[int, int, bytes] | None:
    try:
        if isinstance(max_w, bool) or not isinstance(max_w, int):
            max_w = 320
        max_w = max(1, min(AGENT_MAX_TITLE_W, max_w))
        if isinstance(h, bool) or not isinstance(h, int):
            h = 20
        height = max(1, min(AGENT_MAX_TITLE_H, h))
        cleaned = _squash_text(text)
        if not cleaned:
            return None
        key = (cleaned, max_w, height)
        with _STRIP_CACHE_LOCK:
            if key in _STRIP_CACHE:
                cached = _STRIP_CACHE[key]
                _STRIP_CACHE.move_to_end(key)
                return cached
        value = _render_strip_cached(cleaned, max_w, height)
        with _STRIP_CACHE_LOCK:
            _STRIP_CACHE[key] = value
            _STRIP_CACHE.move_to_end(key)
            while len(_STRIP_CACHE) > _STRIP_CACHE_MAX:
                _STRIP_CACHE.popitem(last=False)
        return value
    except Exception:
        return None


def render_title_strip(
    title: str, max_w: int = 320, h: int = 20
) -> tuple[int, int, bytes] | None:
    """Render a title into a 1bpp MSB-left bitmap ``(w,h,bytes)`` or ``None``."""
    return _render_strip(title, max_w, h)


def render_text_strip(
    text: str, max_w: int = 320, h: int = 20
) -> tuple[int, int, bytes] | None:
    """Render whitespace-normalized text into the same strip format or ``None``."""
    return _render_strip(text, max_w, h)


def clear_strip_cache() -> None:
    """Clear the in-memory strip cache (tests / font changes)."""
    with _STRIP_CACHE_LOCK:
        _STRIP_CACHE.clear()
    _render_strip_cached.cache_clear()


__all__ = [
    "OpenCodeAgentsError",
    "TranscriptionError",
    "OpenCodeSessions",
    "default_state_path",
    "state_file_exists",
    "build_sapi_script",
    "build_sapi_command",
    "find_hex_binary",
    "build_hex_transcribe_command",
    "render_title_strip",
    "render_text_strip",
    "clear_strip_cache",
    "pack_agent_sync",
    "parse_poll",
    "build_poll",
    "build_voice_status",
    "parse_voice_chunk",
    "build_voice_chunk",
    "normalize_agent_session",
    "select_agent_sessions",
    "ProtocolError",
    "AGENT_SERVICE_ID",
    "AGENT_METHOD_SYNC",
    "AGENT_METHOD_POLL",
    "AGENT_METHOD_VOICE_CHUNK",
    "AGENT_METHOD_VOICE_STATUS",
    "AGENT_PROTOCOL_VERSION",
    "AGENT_MAX_SESSIONS",
    "AGENT_MAX_TOTAL_BYTES",
    "AGENT_MAX_TITLE_W",
    "AGENT_MAX_TITLE_H",
    "AGS1_MAGIC",
    "AGP1_MAGIC",
    "AVS1_MAGIC",
    "AUD1_MAGIC",
    "AGP1_SIZE",
    "AUD1_MAX_CHUNK",
    "AGENT_FLAG_HOST_LIVE",
    "AGENT_FLAG_DEMO",
    "ASR_MODEL_ENV",
    "DEFAULT_SAPI_TIMEOUT_S",
]
