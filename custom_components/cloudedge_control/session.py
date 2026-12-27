"""Blockierende Kamera-Sitzungen: Einzelbild holen und Live-Stream.

Beides läuft nur auf ausdrückliche Anforderung des Controllers. Es gibt
keine Hintergrund-Schleife, die die Kamera von selbst weckt, und keinen
endlosen Wiederholungsversuch: jede Sitzung hat ein festes Zeitlimit.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from .meari.media.ffmpeg_util import video_to_jpeg
from .meari.media.muxer import FfmpegMuxer
from .meari.media.stream_server import HTTP_STREAM_PATH, StreamServer
from .meari.p2p_streamer import P2PStreamer, parse_quality_setting
from .meari.p2p_streamer.codecs import (
    CodecName,
    CodecParameterCache,
    detect_codec,
    is_keyframe,
)

_LOGGER = logging.getLogger(__name__)

WAKE_RESEND_S = 8.0
STREAM_RESTART_S = 1.5


class _VideoGate:
    """Sammelt Codec-Parameter und lässt nur dekodierbare Frames durch."""

    def __init__(self) -> None:
        self.codec = CodecName.HEVC
        self._params = CodecParameterCache()
        self.started = False

    def feed(self, payload: bytes) -> tuple[bytes, bool] | None:
        detected = detect_codec(payload, default=self.codec)
        if detected != self.codec:
            self.codec = detected
            self._params.clear(detected)
            self.started = False
        self._params.update(self.codec, payload)
        if not self._params.ready(self.codec):
            return None
        keyframe = is_keyframe(self.codec, payload)
        if not self.started:
            if not keyframe:
                return None
            self.started = True
        return self._params.with_params(self.codec, payload), keyframe


class _StreamerRunner:
    """Startet den P2P-Streamer in einem Thread und startet ihn bei Abbruch neu."""

    def __init__(
        self,
        api: Any,
        device: dict[str, Any],
        *,
        on_video: Callable[[bytes, int | None], None],
        on_audio: Callable[[bytes], None] | None,
        video_password: str,
        client_id: Any,
        quality: str | None,
    ) -> None:
        self._api = api
        self._device = device
        self._on_video = on_video
        self._on_audio = on_audio
        self._video_password = video_password
        self._client_id = client_id
        self._quality = parse_quality_setting(device, quality)
        self._thread: threading.Thread | None = None
        self._streamer: P2PStreamer | None = None
        self.diagnostics: dict[str, Any] = {}

    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.alive():
            return

        def worker() -> None:
            streamer = P2PStreamer(
                api=self._api,
                device=self._device,
                on_video=self._on_video,
                on_audio=self._on_audio,
                vvp_quality=self._quality,
                video_password=self._video_password,
                client_id=self._client_id,
            )
            self._streamer = streamer
            try:
                streamer.run_session()
            except Exception:  # pylint: disable=broad-exception-caught
                _LOGGER.debug("P2P-Sitzung abgebrochen", exc_info=True)
            finally:
                self.diagnostics = dict(getattr(streamer, "diagnostics", {}) or {})
                self._streamer = None

        self._thread = threading.Thread(target=worker, name="cloudedge_control_p2p", daemon=True)
        self._thread.start()

    def stop(self, join_timeout: float = 4.0) -> None:
        streamer = self._streamer
        if streamer is not None:
            try:
                streamer.request_stop()
            except Exception:  # pylint: disable=broad-exception-caught
                pass
        if self._thread is not None:
            self._thread.join(timeout=join_timeout)
        self._thread = None


def grab_snapshot(
    api: Any,
    device: dict[str, Any],
    *,
    wake: Callable[[], None],
    timeout_s: float,
    video_password: str = "",
    client_id: Any = None,
    quality: str | None = None,
    cancel: threading.Event | None = None,
) -> bytes | None:
    """Weckt die Kamera, holt EIN Schlüsselbild und gibt es als JPEG zurück."""
    gate = _VideoGate()
    got = threading.Event()
    frame: dict[str, Any] = {}

    def on_video(payload: bytes, _ts: int | None = None) -> None:
        if got.is_set():
            return
        result = gate.feed(payload)
        if result is None:
            return
        data, keyframe = result
        if keyframe:
            frame["codec"] = gate.codec
            frame["data"] = data
            got.set()

    runner = _StreamerRunner(
        api,
        device,
        on_video=on_video,
        on_audio=None,
        video_password=video_password,
        client_id=client_id,
        quality=quality,
    )
    deadline = time.monotonic() + max(10.0, float(timeout_s))
    next_wake = 0.0
    next_stream = 0.0
    try:
        while time.monotonic() < deadline and not got.is_set():
            if cancel is not None and cancel.is_set():
                break
            now = time.monotonic()
            if now >= next_wake:
                wake()
                next_wake = now + WAKE_RESEND_S
            if not runner.alive() and now >= next_stream:
                runner.start()
                next_stream = now + STREAM_RESTART_S
            got.wait(0.2)
    finally:
        runner.stop()
    if not got.is_set():
        return None
    return video_to_jpeg(frame["codec"], frame["data"])


class LiveSession:
    """Live-Stream für eine begrenzte Zeit, als MPEG-TS über localhost."""

    def __init__(
        self,
        api: Any,
        device: dict[str, Any],
        *,
        wake: Callable[[], None],
        video_password: str = "",
        client_id: Any = None,
        quality: str | None = None,
        on_keyframe_jpeg: Callable[[bytes], None] | None = None,
    ) -> None:
        self._api = api
        self._device = device
        self._wake = wake
        self._on_keyframe_jpeg = on_keyframe_jpeg
        self._server = StreamServer(None, "127.0.0.1")
        self._muxer = FfmpegMuxer(self._server.broadcast)
        self._gate = _VideoGate()
        self._stop = threading.Event()
        self._deadline = 0.0
        self._lock = threading.Lock()
        self._last_keyframe: tuple[CodecName, bytes] | None = None
        self.got_video = False
        self._runner = _StreamerRunner(
            api,
            device,
            on_video=self._on_video,
            on_audio=self._on_audio,
            video_password=video_password,
            client_id=client_id,
            quality=quality,
        )

    @property
    def url(self) -> str | None:
        port = self._server.port
        if not port:
            return None
        return f"http://127.0.0.1:{port}{HTTP_STREAM_PATH}?token={self._server.token}"

    def extend(self, seconds: float) -> None:
        with self._lock:
            self._deadline = max(self._deadline, time.monotonic() + seconds)

    def stop(self) -> None:
        self._stop.set()

    def remaining(self) -> float:
        with self._lock:
            return max(0.0, self._deadline - time.monotonic())

    def _on_video(self, payload: bytes, _ts: int | None = None) -> None:
        if self._stop.is_set():
            return
        result = self._gate.feed(payload)
        if result is None:
            return
        data, keyframe = result
        self.got_video = True
        if keyframe:
            self._last_keyframe = (self._gate.codec, data)
        self._muxer.start(self._gate.codec)
        self._muxer.write_video(data)

    def _on_audio(self, payload: bytes) -> None:
        if not self._stop.is_set() and self._gate.started:
            self._muxer.write_audio(payload)

    def run(self, duration_s: float, first_video_timeout_s: float) -> bool:
        """Blockiert bis Ende/Abbruch. True, wenn Video ankam."""
        self.extend(duration_s)
        self._server.start()
        first_deadline = time.monotonic() + max(10.0, first_video_timeout_s)
        next_wake = 0.0
        next_stream = 0.0
        try:
            while not self._stop.is_set() and self.remaining() > 0:
                now = time.monotonic()
                if not self.got_video:
                    if now > first_deadline:
                        _LOGGER.info("Live: kein Video innerhalb des Zeitlimits")
                        break
                    if now >= next_wake:
                        self._wake()
                        next_wake = now + WAKE_RESEND_S
                if not self._runner.alive() and now >= next_stream:
                    self._runner.start()
                    next_stream = now + STREAM_RESTART_S
                self._stop.wait(0.3)
        finally:
            self._runner.stop()
            self._muxer.stop()
            self._server.stop()
            keyframe = self._last_keyframe
            if keyframe and self._on_keyframe_jpeg is not None:
                jpeg = video_to_jpeg(keyframe[0], keyframe[1])
                if jpeg:
                    self._on_keyframe_jpeg(jpeg)
        return self.got_video
