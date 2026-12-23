"""Low-level thread-safe WebSocket RPC client for the local Mineflayer Bot Bridge."""

from __future__ import annotations

import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable
from urllib.parse import urlencode, urlparse, urlunparse

import websocket


class BridgeError(RuntimeError):
    """Raised when the Bot Bridge returns an error or cannot be reached."""


class BridgeClient:
    def __init__(
        self,
        bridge_url: str,
        token: str = "",
        on_event: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.ws_url = self._normalize_url(bridge_url, token)
        self._on_event = on_event
        self._ws_app: websocket.WebSocketApp | None = None
        self._thread: threading.Thread | None = None
        self._connected_event = threading.Event()
        self._closed_event = threading.Event()
        self._connect_error: str | None = None
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[threading.Event, dict[str, Any]]] = {}
        self._executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="mcbot-event")

    @staticmethod
    def _normalize_url(raw_url: str, token: str) -> str:
        url = raw_url.strip()
        if url.startswith("http://"):
            url = "ws://" + url[len("http://"):]
        elif url.startswith("https://"):
            url = "wss://" + url[len("https://"):]
        elif not url.startswith(("ws://", "wss://")):
            url = "ws://" + url

        parsed = urlparse(url)
        path = parsed.path if parsed.path and parsed.path != "/" else "/ws"
        query = parsed.query
        if token:
            extra = urlencode({"token": token})
            query = f"{query}&{extra}" if query else extra
        return urlunparse((parsed.scheme, parsed.netloc, path, "", query, ""))

    def connect(self, timeout: float = 10.0) -> None:
        self._connected_event.clear()
        self._closed_event.clear()
        self._connect_error = None

        self._ws_app = websocket.WebSocketApp(
            self.ws_url,
            on_open=self._handle_open,
            on_message=self._handle_message,
            on_error=self._handle_error,
            on_close=self._handle_close,
        )
        self._thread = threading.Thread(
            target=self._ws_app.run_forever,
            kwargs={"ping_interval": 20, "ping_timeout": 10},
            daemon=True,
            name="mcbot-ws",
        )
        self._thread.start()

        if not self._connected_event.wait(timeout=timeout):
            self.close()
            reason = self._connect_error or f"Timed out connecting to Bot Bridge at {self.ws_url}"
            raise BridgeError(
                f"{reason}\n"
                "Make sure the Bot Bridge is running on the server PC (./scripts/start-bridge.sh or ./scripts/start-all.sh) "
                "and BRIDGE_URL in .env points to the server's IP."
            )

        if self._connect_error and self._closed_event.is_set():
            raise BridgeError(self._connect_error)

    def _handle_open(self, _ws: Any) -> None:
        self._connected_event.set()

    def _handle_error(self, _ws: Any, error: Any) -> None:
        self._connect_error = str(error)
        if not self._connected_event.is_set():
            self._connected_event.set()

    def _handle_close(self, _ws: Any, _code: Any, _msg: Any) -> None:
        self._closed_event.set()
        with self._lock:
            for ev, box in self._pending.values():
                box["ok"] = False
                box["error"] = "Connection to Bot Bridge closed"
                ev.set()
            self._pending.clear()
        if self._on_event:
            self._executor.submit(self._safe_emit, "bridge_closed", {})

    def _handle_message(self, _ws: Any, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError:
            return

        msg_type = msg.get("type")
        if msg_type == "rpc_result":
            req_id = msg.get("id")
            with self._lock:
                entry = self._pending.pop(req_id, None)
            if entry:
                ev, box = entry
                box["ok"] = bool(msg.get("ok"))
                box["data"] = msg.get("data")
                box["error"] = msg.get("error")
                ev.set()
        elif msg_type == "event" and self._on_event:
            event_name = str(msg.get("event", ""))
            event_data = msg.get("data") or {}
            self._executor.submit(self._safe_emit, event_name, event_data)

    def _safe_emit(self, event_name: str, data: dict[str, Any]) -> None:
        try:
            if self._on_event:
                self._on_event(event_name, data)
        except Exception as exc:  # noqa: BLE001
            print(f"[mcbot] Error inside '{event_name}' handler: {exc}")

    def call(self, action: str, params: dict[str, Any] | None = None, timeout: float = 120.0) -> Any:
        if not self._ws_app or self._closed_event.is_set():
            raise BridgeError("Not connected to the Bot Bridge")

        req_id = uuid.uuid4().hex
        ev = threading.Event()
        box: dict[str, Any] = {}
        with self._lock:
            self._pending[req_id] = (ev, box)

        payload = json.dumps({
            "type": "rpc",
            "id": req_id,
            "action": action,
            "params": params or {},
        })
        try:
            self._ws_app.send(payload)
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                self._pending.pop(req_id, None)
            raise BridgeError(f"Failed sending '{action}' to bridge: {exc}") from exc

        if not ev.wait(timeout=timeout):
            with self._lock:
                self._pending.pop(req_id, None)
            raise BridgeError(f"Action '{action}' timed out after {timeout:.0f}s")

        if not box.get("ok"):
            raise BridgeError(str(box.get("error") or f"Action '{action}' failed"))
        return box.get("data")

    @property
    def is_closed(self) -> bool:
        return self._closed_event.is_set()

    def close(self) -> None:
        self._closed_event.set()
        if self._ws_app:
            try:
                self._ws_app.close()
            except Exception:  # noqa: BLE001
                pass
        self._executor.shutdown(wait=False)
