from datetime import datetime, timedelta

from custom_components.cloudedge_control.const import DEFAULT_SETTINGS
from custom_components.cloudedge_control.policy import (
    ALLOWED, BLOCK_AUTO_OFF, BLOCK_BATTERY_AUTO, BLOCK_BATTERY_HARD, BLOCK_BUDGET,
    BLOCK_FAILURES, BLOCK_INTERVAL, BLOCK_OFFLINE, BLOCK_QUIET, WakeRequest, WakeStats,
    check_wake, in_window, parse_time,
)

NOW = datetime(2026, 12, 24, 12, 0)


def chk(req, settings=None, stats=None, battery=80, charging=False, online=True, busy=False, now=NOW):
    s = dict(DEFAULT_SETTINGS)
    s.update(settings or {})
    return check_wake(req, now=now, settings=s, stats=stats or WakeStats(), battery=battery,
                      charging=charging, online=online, busy=busy)


def test_default_never_wakes_automatically():
    assert chk(WakeRequest(automatic=True)) == BLOCK_AUTO_OFF


def test_manual_only_hard_floor():
    assert chk(WakeRequest(automatic=False), battery=15) == ALLOWED
    assert chk(WakeRequest(automatic=False), battery=5) == BLOCK_BATTERY_HARD
    assert chk(WakeRequest(automatic=False), battery=5, charging=True) == ALLOWED
    assert chk(WakeRequest(automatic=False, ignore_battery=True), battery=1) == ALLOWED


def test_auto_rules():
    on = {"auto_wake": True}
    assert chk(WakeRequest(True), on) == ALLOWED
    assert chk(WakeRequest(True), on, battery=25) == BLOCK_BATTERY_AUTO
    assert chk(WakeRequest(True), on, online=False) == BLOCK_OFFLINE
    st = WakeStats(); st.roll_day(NOW); st.auto_wakes_today = 20
    assert chk(WakeRequest(True), on, stats=st) == BLOCK_BUDGET
    st = WakeStats(last_auto_wake=(NOW - timedelta(minutes=5)).isoformat())
    assert chk(WakeRequest(True), on, stats=st) == BLOCK_INTERVAL
    st = WakeStats(failures_in_row=2)
    assert chk(WakeRequest(True), on, stats=st) == BLOCK_FAILURES
    assert chk(WakeRequest(True, force=True), on, stats=st) == ALLOWED


def test_quiet_hours_over_midnight():
    on = {"auto_wake": True, "quiet_enabled": True, "quiet_start": "22:00:00", "quiet_end": "06:00:00"}
    assert chk(WakeRequest(True), on, now=datetime(2026, 12, 24, 23, 30)) == BLOCK_QUIET
    assert chk(WakeRequest(True), on, now=datetime(2026, 12, 24, 5, 59)) == BLOCK_QUIET
    assert chk(WakeRequest(True), on, now=datetime(2026, 12, 24, 6, 0)) == ALLOWED
    assert in_window(parse_time("08:00", None), parse_time("07:00", None), parse_time("09:00", None))


def test_day_rollover_resets_budget():
    st = WakeStats(day="2026-12-23", auto_wakes_today=99, wakes_today=99)
    assert chk(WakeRequest(True), {"auto_wake": True}, stats=st) == ALLOWED
    assert st.wakes_today == 0


def test_drain_estimate():
    st = WakeStats()
    t0 = NOW - timedelta(hours=10)
    for h, pct in [(0, 60), (5, 55), (10, 50)]:
        st.add_battery(t0 + timedelta(hours=h), pct, False)
    assert st.drain_per_day(NOW) == 24.0
    st.add_battery(NOW + timedelta(minutes=1), 90, True)  # Laden
    assert st.drain_per_day(NOW + timedelta(minutes=2)) == 24.0
