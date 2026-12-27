"""Steuerung einer Kamera: Zustand, Regeln, Bilder, Live-Sitzungen."""
from __future__ import annotations

import asyncio
import dataclasses
import logging
import os
import threading
import time
from datetime import datetime
from typing import Any, Callable

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ALARM_NAME_TO_EVENT,
    DEFAULT_RETENTION_DAYS,
    DEFAULT_SAVE_IMAGES,
    DEFAULT_SETTINGS,
    DOMAIN,
    EVENT_DOORBELL,
    EVENT_MOTION,
    EVENT_PERSON,
    EVENT_SOUND,
    EVENT_TAMPER,
    EVENT_TYPES,
    SPECIAL_EVENTS,
    filter_key,
    IMAGE_SOURCE_CLOUD,
    IMAGE_SOURCE_GRAB,
    IMAGE_SOURCE_LIVE,
    IMAGE_SOURCE_NONE,
    IOT_BATTERY_PERCENT,
    IOT_CHARGE_STATUS,
    IOT_CLIENT_ID,
    IOT_WIFI_SIGNAL,
    OPT_RETENTION_DAYS,
    OPT_SAVE_IMAGES,
    OPT_VIDEO_PASSWORDS,
    REASON_LABELS,
    REASON_MOTION,
    S_GRAB_TIMEOUT_S,
    S_LIVE_DURATION_S,
    S_MOTION_HOLD_S,
    S_WAKE_ON_MOTION,
    STATUS_MAP,
    STORAGE_VERSION,
)
from .meari.media.iot import normalize_iot_values, parse_capabilities, supports_feature
from .policy import ALLOWED, BLOCK_LABELS, WakeRequest, WakeStats, check_wake
from .session import LiveSession, grab_snapshot

_LOGGER = logging.getLogger(__name__)
SOUND_HOLD_S = 30
TAMPER_HOLD_S = 300


def _as_int(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


class CameraController:
    """Hält alles zu einer Kamera zusammen."""

    def __init__(self, hass: HomeAssistant, hub: Any, device: dict[str, Any]) -> None:
        self.hass = hass
        self.hub = hub
        self.device = device
        self.sn = str(device.get("snNum"))
        self.device_id = int(device.get("deviceID", 0) or 0)
        self.name = str(device.get("deviceName") or self.sn)
        self.model = str(device.get("deviceTypeName") or device.get("tp") or "CloudEdge-Kamera")
        self.firmware = str(device.get("firmwareVersion") or device.get("devVersion") or "") or None
        self.is_battery = str(device.get("_category", "")).lower() == "snap"
        self.unsub_listener: Callable[[], None] | None = None

        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.settings.update({filter_key(t): True for t in EVENT_TYPES})
        self.caps: dict[str, Any] = parse_capabilities(device)
        self.iot: dict[Any, Any] = {}
        self.stats = WakeStats()
        self._store: Store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{hub.entry.entry_id}.{self.sn}"
        )

        # Zustand aus der Cloud
        self.battery: int | None = None
        self.charging = False
        self.wifi: int | None = None
        self.status = "unbekannt"
        self.client_id: Any = None
        self.status_updated: datetime | None = None

        # Ereignisse
        self.motion = False
        self.motion_type: str | None = None
        self.person = False
        self.sound = False
        self.tamper = False
        self._tamper_off: CALLBACK_TYPE | None = None
        self.last_event: datetime | None = None
        self._motion_off: CALLBACK_TYPE | None = None
        self._person_off: CALLBACK_TYPE | None = None
        self._sound_off: CALLBACK_TYPE | None = None

        # Bild
        self.image: bytes | None = None
        self.image_source = IMAGE_SOURCE_NONE
        self.image_time: datetime | None = None

        # Sitzungen
        self.busy = False
        self.live: LiveSession | None = None
        self.last_block: str = ALLOWED
        self.last_block_time: datetime | None = None
        self._cancel = threading.Event()

        self._listeners: list[Callable[[], None]] = []
        self._event_listeners: list[Callable[[str, dict[str, Any]], None]] = []

    # ------------------------------------------------------------------
    # Persistenz
    # ------------------------------------------------------------------
    @property
    def _image_dir(self) -> str:
        return self.hass.config.path(DOMAIN, self.sn)

    async def async_setup(self) -> None:
        data = await self._store.async_load() or {}
        saved = data.get("settings") or {}
        defaults = {**DEFAULT_SETTINGS, **{filter_key(t): True for t in EVENT_TYPES}}
        for key, default in defaults.items():
            if key in saved and isinstance(saved[key], type(default)):
                self.settings[key] = saved[key]
            elif key in saved and isinstance(default, int) and isinstance(saved[key], (int, float)):
                self.settings[key] = int(saved[key])
        fields = {f.name for f in dataclasses.fields(WakeStats)}
        self.stats = WakeStats(**{k: v for k, v in (data.get("stats") or {}).items() if k in fields})
        self.image_source = data.get("image_source", IMAGE_SOURCE_NONE)
        if data.get("image_time"):
            self.image_time = dt_util.parse_datetime(data["image_time"])
        self.image = await self.hass.async_add_executor_job(self._load_latest_image)
        if self.image is None:
            self.image_source = IMAGE_SOURCE_NONE

    def _load_latest_image(self) -> bytes | None:
        path = os.path.join(self._image_dir, "latest.jpg")
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except OSError:
            return None

    def _save_data(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "stats": dataclasses.asdict(self.stats),
            "image_source": self.image_source,
            "image_time": self.image_time.isoformat() if self.image_time else None,
        }

    @callback
    def _schedule_save(self) -> None:
        self._store.async_delay_save(self._save_data, 5)

    async def async_shutdown(self) -> None:
        self._cancel.set()
        if self.live is not None:
            self.live.stop()
        if self.unsub_listener:
            self.unsub_listener()
        await self._store.async_save(self._save_data())

    # ------------------------------------------------------------------
    # Listener für Entitäten
    # ------------------------------------------------------------------
    @callback
    def async_add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    @callback
    def async_add_event_listener(
        self, cb: Callable[[str, dict[str, Any]], None]
    ) -> Callable[[], None]:
        self._event_listeners.append(cb)
        return lambda: self._event_listeners.remove(cb)

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    @callback
    def _fire_event(self, event_type: str, data: dict[str, Any]) -> None:
        for cb in list(self._event_listeners):
            cb(event_type, data)

    # ------------------------------------------------------------------
    # Einstellungen
    # ------------------------------------------------------------------
    @callback
    def set_setting(self, key: str, value: Any) -> None:
        self.settings[key] = value
        self._schedule_save()
        self._notify()

    @callback
    def reset_failures(self) -> None:
        self.stats.failures_in_row = 0
        self._schedule_save()
        self._notify()

    # ------------------------------------------------------------------
    # Status aus der Cloud
    # ------------------------------------------------------------------
    @callback
    def apply_status(self, iot: dict[str, Any], status: str) -> None:
        if iot:
            self.iot.update(normalize_iot_values(iot))

        def val(code: str) -> Any:
            return self.iot.get(int(code))

        pct = _as_int(val(IOT_BATTERY_PERCENT))
        if pct is not None and 0 <= pct <= 100:
            self.battery = pct
        charge = _as_int(val(IOT_CHARGE_STATUS))
        if charge is not None:
            self.charging = charge == 1
        wifi = _as_int(val(IOT_WIFI_SIGNAL))
        if wifi is not None and 0 <= wifi <= 100:
            self.wifi = wifi
        if val(IOT_CLIENT_ID) is not None:
            self.client_id = val(IOT_CLIENT_ID)
        if status and status != "unknown":
            self.status = "wach" if (self.busy and status == "online") else STATUS_MAP.get(status, "unbekannt")
        now = dt_util.now()
        self.status_updated = now
        self.stats.add_battery(now, self.battery, self.charging)
        self._schedule_save()
        self._notify()

    @property
    def online(self) -> bool | None:
        if self.status == "offline":
            return False
        if self.status in ("wach", "schlaeft"):
            return True
        return None

    # ------------------------------------------------------------------
    # Ereignisse (kommen aus dem Listener-Thread)
    # ------------------------------------------------------------------
    def on_motion_threadsafe(self, motion_type: str, image: bytes | None) -> None:
        self.hass.loop.call_soon_threadsafe(self._handle_motion, motion_type, image)

    def on_sound_threadsafe(self, name: str) -> None:
        self.hass.loop.call_soon_threadsafe(self._handle_sound, name)

    def on_image_threadsafe(self, image: bytes) -> None:
        self.hass.loop.call_soon_threadsafe(self._set_image, image, IMAGE_SOURCE_CLOUD, True)

    def on_ring_threadsafe(self) -> None:
        self.hass.loop.call_soon_threadsafe(self._handle_ring)

    @callback
    def _handle_motion(self, motion_type: str, image: bytes | None) -> None:
        event_type = ALARM_NAME_TO_EVENT.get(motion_type, EVENT_MOTION)
        if not self.settings.get(filter_key(event_type), True):
            _LOGGER.debug("%s: Meldung %s ausgefiltert", self.name, event_type)
            return
        now = dt_util.now()
        self.last_event = now
        self.motion = True
        self.motion_type = motion_type
        hold = int(self.settings[S_MOTION_HOLD_S])
        if self._motion_off:
            self._motion_off()
        self._motion_off = async_call_later(self.hass, hold, self._clear_motion)
        if event_type == EVENT_PERSON:
            self.person = True
            if self._person_off:
                self._person_off()
            self._person_off = async_call_later(self.hass, hold, self._clear_person)
        if image:
            self._set_image(image, IMAGE_SOURCE_CLOUD, True)
        self._fire_event(event_type, {"alarmart": motion_type, "mit_bild": bool(image)})
        self._notify()
        if self.settings[S_WAKE_ON_MOTION]:
            self.hass.async_create_task(
                self.async_request_snapshot(REASON_MOTION, automatic=True)
            )

    @callback
    def _clear_motion(self, _now: Any) -> None:
        self._motion_off = None
        self.motion = False
        self._notify()

    @callback
    def _clear_person(self, _now: Any) -> None:
        self._person_off = None
        self.person = False
        self._notify()

    @callback
    def _handle_sound(self, name: str) -> None:
        """Geräusche und Sondermeldungen (Manipulation, Feuer, SD-Karte)."""
        event_type = ALARM_NAME_TO_EVENT.get(name, EVENT_SOUND)
        if not self.settings.get(filter_key(event_type), True):
            _LOGGER.debug("%s: Meldung %s ausgefiltert", self.name, event_type)
            return
        self.last_event = dt_util.now()
        if event_type == EVENT_TAMPER:
            self.tamper = True
            if self._tamper_off:
                self._tamper_off()
            self._tamper_off = async_call_later(self.hass, TAMPER_HOLD_S, self._clear_tamper)
        elif event_type not in SPECIAL_EVENTS:
            self.sound = True
            if self._sound_off:
                self._sound_off()
            self._sound_off = async_call_later(self.hass, SOUND_HOLD_S, self._clear_sound)
        self._fire_event(event_type, {"alarmart": name})
        self._notify()

    @callback
    def _clear_tamper(self, _now: Any) -> None:
        self._tamper_off = None
        self.tamper = False
        self._notify()

    @callback
    def _clear_sound(self, _now: Any) -> None:
        self._sound_off = None
        self.sound = False
        self._notify()

    @callback
    def _handle_ring(self) -> None:
        if not self.settings.get(filter_key(EVENT_DOORBELL), True):
            return
        self.last_event = dt_util.now()
        self._fire_event(EVENT_DOORBELL, {})
        self._notify()

    # ------------------------------------------------------------------
    # Bilder
    # ------------------------------------------------------------------
    @callback
    def _set_image(self, image: bytes, source: str, archive: bool = False) -> None:
        if not image:
            return
        self.image = image
        self.image_source = source
        self.image_time = dt_util.now()
        save_archive = archive and bool(
            self.hub.opt(OPT_SAVE_IMAGES, DEFAULT_SAVE_IMAGES)
        )
        self.hass.async_add_executor_job(self._write_image, image, save_archive, self.image_time)
        self._schedule_save()
        self._notify()

    def _write_image(self, image: bytes, archive: bool, when: datetime) -> None:
        os.makedirs(self._image_dir, exist_ok=True)
        # Eigener Name pro Schreibvorgang: zwei Bilder können gleichzeitig kommen.
        tmp = os.path.join(self._image_dir, f"latest.{threading.get_ident()}.{time.monotonic_ns()}.tmp")
        with open(tmp, "wb") as fh:
            fh.write(image)
        os.replace(tmp, os.path.join(self._image_dir, "latest.jpg"))
        if archive:
            folder = self.archive_dir
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, when.strftime("%Y-%m-%d_%H-%M-%S") + ".jpg"), "wb") as fh:
                fh.write(image)

    @property
    def archive_dir(self) -> str:
        base = self.hass.config.media_dirs.get("local") or self.hass.config.path("media")
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in self.name)
        return os.path.join(base, "cloudedge", safe)

    def cleanup_archive_blocking(self) -> int:
        days = int(self.hub.opt(OPT_RETENTION_DAYS, DEFAULT_RETENTION_DAYS))
        cutoff = time.time() - days * 86400
        removed = 0
        try:
            for name in os.listdir(self.archive_dir):
                path = os.path.join(self.archive_dir, name)
                if name.endswith(".jpg") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError:
            pass
        return removed

    # ------------------------------------------------------------------
    # Weck-Regeln
    # ------------------------------------------------------------------
    def check(self, request: WakeRequest) -> str:
        return check_wake(
            request,
            now=dt_util.now(),
            settings=self.settings,
            stats=self.stats,
            battery=self.battery if self.is_battery else None,
            charging=self.charging,
            online=self.online,
            busy=self.busy and self.live is None,
        )

    @property
    def auto_state(self) -> str:
        """Was würde eine automatische Anfrage jetzt ergeben?"""
        return self.check(WakeRequest(automatic=True))

    @callback
    def _blocked(self, reason: str, label: str) -> str:
        self.last_block = reason
        self.last_block_time = dt_util.now()
        _LOGGER.info("%s: %s nicht ausgeführt – %s", self.name, label, BLOCK_LABELS.get(reason, reason))
        self._notify()
        return reason

    @property
    def video_password(self) -> str:
        return str((self.hub.opt(OPT_VIDEO_PASSWORDS, {}) or {}).get(self.sn, "") or "")

    def _wake(self) -> None:
        self.hub.wake_blocking(self.sn, self.device_id)

    @callback
    def _begin(self, reason: str, automatic: bool) -> float:
        self.busy = True
        self.status = "wach"
        self.stats.record_wake(dt_util.now(), reason, automatic)
        self._schedule_save()
        self._notify()
        return time.monotonic()

    @callback
    def _end(self, started: float, ok: bool) -> None:
        self.busy = False
        self.stats.record_result(ok, time.monotonic() - started, dt_util.now())
        if self.status == "wach":
            self.status = "schlaeft" if self.is_battery else "wach"
        self._schedule_save()
        self._notify()

    # ------------------------------------------------------------------
    # Aktionen
    # ------------------------------------------------------------------
    async def async_request_snapshot(
        self,
        reason: str,
        *,
        automatic: bool,
        force: bool = False,
        ignore_battery: bool = False,
        background: bool = False,
    ) -> str:
        if self.live is not None:
            return ALLOWED  # Live läuft: das Bild kommt am Ende der Sitzung
        verdict = self.check(WakeRequest(automatic, force, ignore_battery))
        if verdict != ALLOWED:
            return self._blocked(verdict, REASON_LABELS.get(reason, reason))
        started = self._begin(reason, automatic)
        if background:
            # Knopf: sofort zurückkehren, das Bild kommt nach ein paar Sekunden.
            self.hass.async_create_background_task(
                self._async_grab(reason, started), f"{DOMAIN}_snapshot_{self.sn}"
            )
            return ALLOWED
        await self._async_grab(reason, started)
        return ALLOWED

    async def _async_grab(self, reason: str, started: float) -> None:
        jpeg: bytes | None = None
        try:
            jpeg = await self.hass.async_add_executor_job(
                lambda: grab_snapshot(
                    self.hub.api,
                    self.device,
                    wake=self._wake,
                    timeout_s=float(self.settings[S_GRAB_TIMEOUT_S]),
                    video_password=self.video_password,
                    client_id=self.client_id,
                    cancel=self._cancel,
                )
            )
        except Exception:  # pylint: disable=broad-exception-caught
            _LOGGER.exception("%s: Bild holen fehlgeschlagen", self.name)
        finally:
            self._end(started, jpeg is not None)
        if jpeg:
            self._set_image(jpeg, IMAGE_SOURCE_GRAB, archive=True)
        else:
            _LOGGER.warning("%s: kein Bild erhalten (%s)", self.name, REASON_LABELS.get(reason, reason))

    async def async_start_live(
        self,
        reason: str,
        *,
        automatic: bool,
        duration_s: float | None = None,
        force: bool = False,
        ignore_battery: bool = False,
    ) -> str:
        duration = float(duration_s or self.settings[S_LIVE_DURATION_S])
        if self.live is not None:
            self.live.extend(duration)
            return ALLOWED
        verdict = self.check(WakeRequest(automatic, force, ignore_battery))
        if verdict != ALLOWED:
            return self._blocked(verdict, REASON_LABELS.get(reason, reason))
        started = self._begin(reason, automatic)
        session = LiveSession(
            self.hub.api,
            self.device,
            wake=self._wake,
            video_password=self.video_password,
            client_id=self.client_id,
            on_keyframe_jpeg=lambda jpg: self.hass.loop.call_soon_threadsafe(
                self._set_image, jpg, IMAGE_SOURCE_LIVE, False
            ),
        )
        self.live = session

        async def runner() -> None:
            ok = False
            try:
                ok = await self.hass.async_add_executor_job(
                    session.run, duration, float(self.settings[S_GRAB_TIMEOUT_S])
                )
            except Exception:  # pylint: disable=broad-exception-caught
                _LOGGER.exception("%s: Live-Sitzung fehlgeschlagen", self.name)
            finally:
                self.live = None
                self._end(started, ok)

        self.hass.async_create_background_task(runner(), f"{DOMAIN}_live_{self.sn}")
        # Kurz warten, bis der lokale Stream-Server lauscht
        for _ in range(20):
            if session.url:
                break
            await asyncio.sleep(0.1)
        self._notify()
        return ALLOWED

    @callback
    def stop_live(self) -> None:
        if self.live is not None:
            self.live.stop()

    @property
    def live_url(self) -> str | None:
        return self.live.url if self.live is not None else None

    # ------------------------------------------------------------------
    # Kamera-Einstellungen (Cloud-Kopie, weckt nicht)
    # ------------------------------------------------------------------
    def supports(self, feature: str, code: int) -> bool:
        return supports_feature(self.caps, self.device, feature) or code in self.iot

    def iot_value(self, code: int) -> Any:
        return self.iot.get(code)

    async def async_set_iot(self, code: int, value: int) -> None:
        from homeassistant.exceptions import HomeAssistantError

        ok = await self.hass.async_add_executor_job(
            self.hub.api.set_device_iot_value, self.sn, str(code), int(value)
        )
        if not ok:
            raise HomeAssistantError(f"{self.name}: Einstellung {code} wurde nicht übernommen")
        self.iot[code] = int(value)
        self._notify()

    # ------------------------------------------------------------------
    # Auswertungen
    # ------------------------------------------------------------------
    @property
    def drain_per_day(self) -> float | None:
        return self.stats.drain_per_day(dt_util.now())

    @property
    def remaining_days(self) -> float | None:
        drain = self.drain_per_day
        if not drain or drain <= 0 or self.battery is None or self.charging:
            return None
        return round(self.battery / drain, 1)

    @property
    def last_wake_dt(self) -> datetime | None:
        return dt_util.parse_datetime(self.stats.last_wake) if self.stats.last_wake else None

    def diagnostics(self) -> dict[str, Any]:
        return {
            "sn": self.sn[-4:],
            "is_battery": self.is_battery,
            "status": self.status,
            "battery": self.battery,
            "charging": self.charging,
            "wifi": self.wifi,
            "settings": self.settings,
            "stats": {k: v for k, v in dataclasses.asdict(self.stats).items() if k != "battery_history"},
            "battery_points": len(self.stats.battery_history),
            "auto_state": self.auto_state,
            "last_block": self.last_block,
            "image_source": self.image_source,
            "live": self.live is not None,
        }
