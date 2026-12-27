"""Erkennungs-Einstellungen der Kamera selbst (IoT-Codes).

Geschrieben wird in die Cloud-Kopie (target=server). Das weckt die Kamera
NICHT: sie übernimmt die Werte beim nächsten Aufwachen (Bewegung, Bild holen,
Live). Angezeigt werden nur Einstellungen, die die Kamera laut ihren
Fähigkeiten oder ihrer gespeicherten Konfiguration auch kennt.
"""
from __future__ import annotations

from dataclasses import dataclass

from .meari import meari_commands as mc


@dataclass(frozen=True)
class CamSwitchSpec:
    key: str
    feature: str
    code: int
    icon: str


@dataclass(frozen=True)
class CamSelectSpec:
    key: str
    feature: str | None
    code: int
    options: dict[int, str]
    icon: str


@dataclass(frozen=True)
class CamNumberSpec:
    key: str
    feature: str
    code: int
    min_value: float
    max_value: float
    icon: str


CAM_SWITCHES: tuple[CamSwitchSpec, ...] = (
    CamSwitchSpec("cam_motion_det", "motion_det", mc.MOTION_DET_ENABLE, "mdi:motion-sensor"),
    CamSwitchSpec("cam_pir", "pir", mc.PIR_DET_ENABLE, "mdi:leak"),
    CamSwitchSpec("cam_person_det", "person_det", mc.HUMAN_DET_ENABLE, "mdi:account-search"),
    CamSwitchSpec("cam_face_det", "face_det", mc.FACE_RECOGNITION_SWITCH, "mdi:face-recognition"),
    CamSwitchSpec("cam_pet_alarm", "pet_alarm", mc.PET_ALARM_ENABLE, "mdi:dog"),
    CamSwitchSpec("cam_sound_det", "noise_det", mc.SOUND_DET_ENABLE, "mdi:ear-hearing"),
    CamSwitchSpec("cam_cry_det", "cry_det", mc.CRY_DET_ENABLE, "mdi:baby-face-outline"),
    CamSwitchSpec("cam_status_led", "status_led", mc.LED_ENABLE, "mdi:led-on"),
    CamSwitchSpec("cam_sd_recording", "sd_card", mc.RECORD_SWITCH, "mdi:sd"),
    CamSwitchSpec("cam_floodlight_link", "floodlight", mc.FLIGHT_LINK_LIGHTING_ENABLE, "mdi:car-light-high"),
    CamSwitchSpec("cam_siren_link", "siren", mc.FLIGHT_LINK_SIREN_ENABLE, "mdi:alarm-light"),
    CamSwitchSpec("cam_osd", "", mc.OSD_ENABLE, "mdi:clock-time-four-outline"),
    CamSwitchSpec("cam_logo", "", mc.LOGO_SWITCH, "mdi:watermark"),
)

CAM_SELECTS: tuple[CamSelectSpec, ...] = (
    CamSelectSpec("cam_sd_record_type", None, mc.SD_RECORD_TYPE, {0: "dauer", 1: "ereignis"}, "mdi:sd"),
    CamSelectSpec(
        "cam_alarm_interval", "alarm_frequency", mc.ALARM_FREQUENCY,
        {0: "aus", 6: "30s", 1: "1min", 2: "2min", 3: "3min", 4: "5min", 5: "10min"},
        "mdi:bell-ring",
    ),
    CamSelectSpec(
        "cam_siren_type", "siren_alarm", mc.SOUND_LIGHT_TYPE,
        {0: "ton", 1: "licht", 2: "ton_blitz"}, "mdi:alarm-light",
    ),
    CamSelectSpec("cam_anti_flicker", None, mc.NO_FLK, {0: "hz50", 1: "hz60"}, "mdi:sine-wave"),
    CamSelectSpec(
        "cam_night_vision", "full_color", mc.FULL_COLOR_MODE,
        {0: "intelligent", 1: "farbe", 2: "schwarzweiss", 3: "restlicht", 5: "licht_aus", 6: "intelligent_farbe"},
        "mdi:weather-night",
    ),
)

# Wertebereiche je nach Modell unterschiedlich; die App zeigt meist 3 Stufen.
CAM_NUMBERS: tuple[CamNumberSpec, ...] = (
    CamNumberSpec("cam_motion_sens", "motion_det", mc.MOTION_DET_SENSITIVITY, 0, 2, "mdi:tune-variant"),
    CamNumberSpec("cam_pir_sens", "pir", mc.PIR_DET_SENSITIVITY, 1, 10, "mdi:tune-variant"),
    CamNumberSpec("cam_person_sens", "person_det", mc.HUMAN_SENSITIVITY_LEVEL, 1, 5, "mdi:tune-variant"),
    CamNumberSpec("cam_sound_sens", "noise_det", mc.SOUND_DET_SENSITIVITY, 0, 100, "mdi:tune-variant"),
    CamNumberSpec("cam_floodlight_brightness", "floodlight", mc.FLIGHT_BRIGHTNESS, 1, 100, "mdi:brightness-6"),
    CamNumberSpec("cam_speaker_volume", "", mc.SPEAK_VOLUME, 0, 100, "mdi:volume-high"),
)
