"""Sitzungen mit einem nachgebauten P2P-Streamer und echtem ffmpeg-Bitstrom."""
import threading
import time

import pytest

from custom_components.cloudedge_control import session as sess
from custom_components.cloudedge_control.meari.p2p_streamer.codecs import annexb_units


def make_fake(path, delay=0.0, deliver=True):
    data = open(path, "rb").read()
    hevc = path.endswith("hevc")
    units, frame = [], b""
    for u in annexb_units(data):
        off = 4 if u[2] == 0 else 3
        nal = (u[off] >> 1) & 0x3F if hevc else u[off] & 0x1F
        frame += u
        if (hevc and nal < 32) or (not hevc and nal in (1, 5)):
            units.append(frame)  # ein Frame = ein Access Unit, wie von der Kamera
            frame = b""

    class FakeStreamer:
        instances = 0

        def __init__(self, api, device, on_video=None, on_audio=None, **kw):
            FakeStreamer.instances += 1
            self.on_video = on_video
            self.stop = threading.Event()
            self.diagnostics = {}

        def request_stop(self):
            self.stop.set()

        def run_session(self):
            time.sleep(delay)
            if not deliver:
                self.stop.wait(1.0)
                return 0, 0
            for u in units:
                if self.stop.is_set():
                    break
                self.on_video(u, None)
            return 0, 0

    return FakeStreamer


@pytest.mark.parametrize("path", ["/tmp/test.h264", "/tmp/test.hevc"])
def test_grab_snapshot_real_bitstream(monkeypatch, path):
    monkeypatch.setattr(sess, "P2PStreamer", make_fake(path))
    monkeypatch.setattr(sess, "parse_quality_setting", lambda d, q: None)
    wakes = []
    jpeg = sess.grab_snapshot(object(), {"snNum": "x"}, wake=lambda: wakes.append(1), timeout_s=10)
    assert jpeg and jpeg.startswith(b"\xff\xd8")
    assert len(wakes) == 1


def test_grab_snapshot_gives_up(monkeypatch):
    fake = make_fake("/tmp/test.h264", deliver=False)
    monkeypatch.setattr(sess, "P2PStreamer", fake)
    monkeypatch.setattr(sess, "parse_quality_setting", lambda d, q: None)
    monkeypatch.setattr(sess, "WAKE_RESEND_S", 3.0)
    wakes = []
    t0 = time.monotonic()
    assert sess.grab_snapshot(object(), {"snNum": "x"}, wake=lambda: wakes.append(1), timeout_s=10) is None
    took = time.monotonic() - t0
    assert 9.5 < took < 16
    assert 3 <= len(wakes) <= 5  # begrenzt, keine Endlosschleife


def test_live_session_streams_and_returns_still(monkeypatch, socket_enabled):
    monkeypatch.setattr(sess, "P2PStreamer", make_fake("/tmp/test.h264", delay=0.2))
    monkeypatch.setattr(sess, "parse_quality_setting", lambda d, q: None)
    stills = []
    live = sess.LiveSession(object(), {"snNum": "x"}, wake=lambda: None, on_keyframe_jpeg=stills.append)
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("ok", live.run(3, 10)))
    t.start()
    for _ in range(50):
        if live.url:
            break
        time.sleep(0.05)
    assert live.url and live.url.startswith("http://127.0.0.1:")
    import urllib.request
    with urllib.request.urlopen(live.url, timeout=5) as resp:
        chunk = resp.read(188 * 20)
    assert chunk[:1] == b"\x47"  # MPEG-TS Sync-Byte
    t.join(15)
    assert result["ok"] is True
    assert stills and stills[0].startswith(b"\xff\xd8")
    assert live.url is None  # Server nach Ende gestoppt
    for _ in range(50):  # Muxer-Hilfsthreads laufen nach stop() kurz aus
        if not any("_write_video" in th.name or "_read_" in th.name for th in threading.enumerate()):
            break
        time.sleep(0.1)
    assert not any("_write_video" in th.name for th in threading.enumerate())
