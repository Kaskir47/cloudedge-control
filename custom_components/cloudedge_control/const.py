"""Konstanten für CloudEdge Control."""
from __future__ import annotations

DOMAIN = "cloudedge_control"
NAME = "CloudEdge Control"

PLATFORMS = [
    "camera",
    "sensor",
    "binary_sensor",
    "button",
    "switch",
    "number",
    "select",
    "time",
    "event",
]

# --- Konto (Config-Flow) --------------------------------------------------
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_COUNTRY_CODE = "country_code"
CONF_PHONE_CODE = "phone_code"
CONF_APP_PROFILE = "app_profile"
CONF_CAMERAS = "cameras"  # Liste der snNum, die HA übernehmen soll

DEFAULT_COUNTRY_CODE = "DE"
DEFAULT_PHONE_CODE = "49"
DEFAULT_APP_PROFILE = "cloudedge"
APP_PROFILES = {
    "cloudedge": "CloudEdge",
    "cloudplus": "CloudPlus / CloudHome",
    "anran": "ANRAN",
    "arenti": "Arenti",
    "boifun": "BoifunCam",
    "cooau": "COOAU Cam",
    "heimlife": "HeimLife",
    "iegeek": "ieGeek",
    "yesihome": "YesIHome",
}

# --- Konto-Optionen (Options-Flow) ----------------------------------------
OPT_EVENT_POLL_S = "event_poll_s"
OPT_STATUS_POLL_MIN = "status_poll_min"
OPT_USE_MQTT = "use_mqtt"
OPT_SAVE_IMAGES = "save_images"
OPT_RETENTION_DAYS = "retention_days"
OPT_VIDEO_PASSWORDS = "video_passwords"  # {snNum: "123456"}

DEFAULT_EVENT_POLL_S = 15
DEFAULT_STATUS_POLL_MIN = 10
DEFAULT_USE_MQTT = True
DEFAULT_SAVE_IMAGES = False
DEFAULT_RETENTION_DAYS = 7

# --- Kamera-Einstellungen (als Entitäten steuerbar, gespeichert) -----------
S_AUTO_WAKE = "auto_wake"
S_WAKE_ON_MOTION = "wake_on_motion"
S_LIVE_VIEW_WAKES = "live_view_wakes"
S_QUIET_ENABLED = "quiet_enabled"
S_QUIET_START = "quiet_start"
S_QUIET_END = "quiet_end"
S_MAX_WAKES_DAY = "max_wakes_day"
S_MIN_INTERVAL_MIN = "min_interval_min"
S_AUTO_BATTERY_MIN = "auto_battery_min"
S_HARD_BATTERY_MIN = "hard_battery_min"
S_LIVE_DURATION_S = "live_duration_s"
S_GRAB_TIMEOUT_S = "grab_timeout_s"
S_MOTION_HOLD_S = "motion_hold_s"
S_MAX_FAILURES = "max_failures"

DEFAULT_SETTINGS: dict[str, object] = {
    # Sicher ab Werk: die Integration weckt die Kamera NIE von selbst.
    S_AUTO_WAKE: False,
    S_WAKE_ON_MOTION: False,
    S_LIVE_VIEW_WAKES: False,
    S_QUIET_ENABLED: False,
    S_QUIET_START: "22:00:00",
    S_QUIET_END: "06:00:00",
    S_MAX_WAKES_DAY: 20,
    S_MIN_INTERVAL_MIN: 10,
    S_AUTO_BATTERY_MIN: 30,
    S_HARD_BATTERY_MIN: 10,
    S_LIVE_DURATION_S: 60,
    S_GRAB_TIMEOUT_S: 30,
    S_MOTION_HOLD_S: 60,
    S_MAX_FAILURES: 2,
}

# Meldungen pro Alarmart in HA an/aus (Filter, ändert nichts an der Kamera)
FILTER_PREFIX = "meldung_"


def filter_key(event_type: str) -> str:
    return f"{FILTER_PREFIX}{event_type}"


# --- Weckgründe -----------------------------------------------------------
REASON_MANUAL_SNAPSHOT = "manuelles_bild"
REASON_MANUAL_LIVE = "manuell_live"
REASON_MOTION = "bewegung"
REASON_LIVE_VIEW = "live_ansicht"
REASON_SERVICE = "dienst"

REASON_LABELS = {
    REASON_MANUAL_SNAPSHOT: "Bild geholt (Knopf)",
    REASON_MANUAL_LIVE: "Live gestartet (Knopf)",
    REASON_MOTION: "Bild nach Bewegung",
    REASON_LIVE_VIEW: "Live-Ansicht geöffnet",
    REASON_SERVICE: "Dienst/Automation",
}

# --- Bildquellen ----------------------------------------------------------
IMAGE_SOURCE_NONE = "keins"
IMAGE_SOURCE_CLOUD = "cloud_alarmbild"
IMAGE_SOURCE_GRAB = "weckbild"
IMAGE_SOURCE_LIVE = "live"

# --- Alarmarten -> Ereignistypen -----------------------------------------
EVENT_MOTION = "bewegung"
EVENT_PERSON = "person"
EVENT_PET = "tier"
EVENT_PACKAGE = "paket"
EVENT_SOUND = "geraeusch"
EVENT_DOORBELL = "klingel"
EVENT_TAMPER = "manipulation"
EVENT_FIRE = "feuer"
EVENT_SD_REMOVED = "sd_karte_entfernt"
EVENT_TYPES = [
    EVENT_MOTION, EVENT_PERSON, EVENT_PET, EVENT_PACKAGE, EVENT_SOUND, EVENT_DOORBELL,
    EVENT_TAMPER, EVENT_FIRE, EVENT_SD_REMOVED,
]
# Sondermeldungen: eigenes Ereignis, setzen weder Bewegung noch Geräusch
SPECIAL_EVENTS = {EVENT_TAMPER, EVENT_FIRE, EVENT_SD_REMOVED}

ALARM_NAME_TO_EVENT = {
    "Person": EVENT_PERSON,
    "Human body": EVENT_PERSON,
    "Face": EVENT_PERSON,
    "Face detected": EVENT_PERSON,
    "Pet": EVENT_PET,
    "Cat": EVENT_PET,
    "Dog bark": EVENT_PET,
    "Cat meow": EVENT_PET,
    "Package": EVENT_PACKAGE,
    "Tamper": EVENT_TAMPER,
    "Fire": EVENT_FIRE,
    "SD card removed": EVENT_SD_REMOVED,
}

# Meari-Gerätestatus (Cloud) -> eigener Status
STATUS_MAP = {
    "online": "wach",
    "dormancy": "schlaeft",
    "offline": "offline",
    "notfound": "offline",
}
STATUS_OPTIONS = ["wach", "schlaeft", "offline", "unbekannt"]

# IoT-Codes (Cloud-Kopie, Lesen weckt die Kamera nicht)
IOT_BATTERY_PERCENT = "154"
IOT_CHARGE_STATUS = "156"
IOT_WIFI_SIGNAL = "1007"
IOT_CLIENT_ID = "1"

SIGNAL_UPDATE = f"{DOMAIN}_update_{{}}"  # .format(entry_id + sn)

STORAGE_VERSION = 1
BATTERY_HISTORY_HOURS = 48
