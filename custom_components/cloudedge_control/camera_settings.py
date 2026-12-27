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
)

# Wertebereiche je nach Modell unterschiedlich; die App zeigt meist 3 Stufen.
CAM_NUMBERS: tuple[CamNumberSpec, ...] = (
    CamNumberSpec("cam_motion_sens", "motion_det", mc.MOTION_DET_SENSITIVITY, 0, 2, "mdi:tune-variant"),
    CamNumberSpec("cam_pir_sens", "pir", mc.PIR_DET_SENSITIVITY, 1, 10, "mdi:tune-variant"),
    CamNumberSpec("cam_person_sens", "person_det", mc.HUMAN_SENSITIVITY_LEVEL, 1, 5, "mdi:tune-variant"),
    CamNumberSpec("cam_sound_sens", "noise_det", mc.SOUND_DET_SENSITIVITY, 0, 100, "mdi:tune-variant"),
)
