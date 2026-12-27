"""Weck-Wächter: entscheidet, ob die Kamera geweckt werden darf.

Reine Logik ohne Home-Assistant-Abhängigkeit, damit sie offline testbar ist.
Jeder Weckvorgang kostet Akku. Grundsatz: Automatik nur, wenn alle Regeln
passen; manuelle Aktionen nur gebremst durch die absolute Akku-Untergrenze.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from typing import Any

from .const import (
    BATTERY_HISTORY_HOURS,
    S_AUTO_BATTERY_MIN,
    S_AUTO_WAKE,
    S_HARD_BATTERY_MIN,
    S_MAX_FAILURES,
    S_MAX_WAKES_DAY,
    S_MIN_INTERVAL_MIN,
    S_QUIET_ENABLED,
    S_QUIET_END,
    S_QUIET_START,
)

ALLOWED = "erlaubt"
BLOCK_BUSY = "laeuft_bereits"
BLOCK_OFFLINE = "offline"
BLOCK_AUTO_OFF = "automatik_aus"
BLOCK_QUIET = "ruhezeit"
BLOCK_BUDGET = "tageslimit"
BLOCK_INTERVAL = "mindestabstand"
BLOCK_BATTERY_AUTO = "akku_automatik"
BLOCK_BATTERY_HARD = "akku_minimum"
BLOCK_FAILURES = "fehlversuche"

BLOCK_LABELS = {
    ALLOWED: "Erlaubt",
    BLOCK_BUSY: "Kamera ist gerade wach",
    BLOCK_OFFLINE: "Kamera offline",
    BLOCK_AUTO_OFF: "Automatisches Wecken aus",
    BLOCK_QUIET: "Ruhezeit",
    BLOCK_BUDGET: "Tageslimit erreicht",
    BLOCK_INTERVAL: "Mindestabstand noch nicht vorbei",
    BLOCK_BATTERY_AUTO: "Akku unter Automatik-Grenze",
    BLOCK_BATTERY_HARD: "Akku unter absoluter Untergrenze",
    BLOCK_FAILURES: "Pausiert nach Fehlversuchen",
}


def parse_time(value: Any, default: time) -> time:
    if isinstance(value, time):
        return value
    try:
        parts = [int(p) for p in str(value).split(":")]
        return time(parts[0], parts[1] if len(parts) > 1 else 0)
    except (ValueError, IndexError):
        return default


def in_window(now: time, start: time, end: time) -> bool:
    """True, wenn *now* im Fenster liegt; Fenster über Mitternacht erlaubt."""
    if start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end


@dataclass
class WakeStats:
    """Zähler und Verlauf pro Kamera (wird gespeichert)."""

    day: str = ""
    wakes_today: int = 0
    auto_wakes_today: int = 0
    awake_seconds_today: float = 0.0
    last_wake: str | None = None  # ISO
    last_auto_wake: str | None = None  # ISO
    last_wake_reason: str | None = None
    last_wake_ok: bool | None = None
    failures_in_row: int = 0
    total_wakes: int = 0
    battery_history: list[list[Any]] = field(default_factory=list)  # [[iso, pct, charging]]

    def roll_day(self, now: datetime) -> None:
        today = now.date().isoformat()
        if self.day != today:
            self.day = today
            self.wakes_today = 0
            self.auto_wakes_today = 0
            self.awake_seconds_today = 0.0

    def record_wake(self, now: datetime, reason: str, automatic: bool) -> None:
        self.roll_day(now)
        self.wakes_today += 1
        self.total_wakes += 1
        if automatic:
            self.auto_wakes_today += 1
            self.last_auto_wake = now.isoformat()
        self.last_wake = now.isoformat()
        self.last_wake_reason = reason

    def record_result(self, ok: bool, awake_seconds: float, now: datetime) -> None:
        self.roll_day(now)
        self.last_wake_ok = ok
        self.awake_seconds_today += max(0.0, awake_seconds)
        self.failures_in_row = 0 if ok else self.failures_in_row + 1

    def add_battery(self, now: datetime, percent: int | None, charging: bool) -> None:
        if percent is None:
            return
        hist = self.battery_history
        if hist and hist[-1][1] == percent and bool(hist[-1][2]) == charging:
            return
        hist.append([now.isoformat(), int(percent), bool(charging)])
        cutoff = now - timedelta(hours=BATTERY_HISTORY_HOURS)
        self.battery_history = [
            h for h in hist if _parse_iso(h[0]) is not None and _parse_iso(h[0]) >= cutoff
        ]

    def drain_per_day(self, now: datetime) -> float | None:
        """Akkuverbrauch in %/Tag aus den letzten 24 h ohne Laden (mind. 3 h Daten)."""
        cutoff = now - timedelta(hours=24)
        points = [
            (_parse_iso(h[0]), h[1])
            for h in self.battery_history
            if not h[2] and _parse_iso(h[0]) is not None and _parse_iso(h[0]) >= cutoff
        ]
        # Nur das letzte zusammenhängende Stück ohne Anstieg (Laden/Akkutausch)
        segment: list[tuple[datetime, int]] = []
        for ts, pct in points:
            if segment and pct > segment[-1][1]:
                segment = []
            segment.append((ts, pct))
        if len(segment) < 2:
            return None
        hours = (segment[-1][0] - segment[0][0]).total_seconds() / 3600
        if hours < 3:
            return None
        return round((segment[0][1] - segment[-1][1]) / hours * 24, 1)


def _parse_iso(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


@dataclass
class WakeRequest:
    automatic: bool
    force: bool = False  # ignoriert Automatik-Schalter, Ruhezeit, Limit, Abstand, Fehlversuche
    ignore_battery: bool = False  # ignoriert auch beide Akku-Grenzen


def check_wake(
    request: WakeRequest,
    *,
    now: datetime,
    settings: dict[str, Any],
    stats: WakeStats,
    battery: int | None,
    charging: bool,
    online: bool | None,
    busy: bool,
) -> str:
    """Gibt ALLOWED oder den Sperrgrund zurück."""
    stats.roll_day(now)
    if busy:
        return BLOCK_BUSY
    if online is False:
        return BLOCK_OFFLINE

    if not request.ignore_battery and not charging and battery is not None:
        if battery < int(settings[S_HARD_BATTERY_MIN]):
            return BLOCK_BATTERY_HARD
        if request.automatic and not request.force and battery < int(settings[S_AUTO_BATTERY_MIN]):
            return BLOCK_BATTERY_AUTO

    if not request.automatic or request.force:
        return ALLOWED

    if not settings[S_AUTO_WAKE]:
        return BLOCK_AUTO_OFF
    if stats.failures_in_row >= int(settings[S_MAX_FAILURES]) > 0:
        return BLOCK_FAILURES
    if settings[S_QUIET_ENABLED] and in_window(
        now.time(),
        parse_time(settings[S_QUIET_START], time(22, 0)),
        parse_time(settings[S_QUIET_END], time(6, 0)),
    ):
        return BLOCK_QUIET
    if stats.auto_wakes_today >= int(settings[S_MAX_WAKES_DAY]):
        return BLOCK_BUDGET
    last_auto = _parse_iso(stats.last_auto_wake)
    if last_auto is not None and now - last_auto < timedelta(minutes=float(settings[S_MIN_INTERVAL_MIN])):
        return BLOCK_INTERVAL
    return ALLOWED
