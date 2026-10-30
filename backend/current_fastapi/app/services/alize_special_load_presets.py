"""Scénarios de saisie pour charges spéciales.

Ces listes aident à remplir le tableau de roues. Elles ne sont pas lues
par le noyau Maina–Matsui et ne sont pas des constantes de dimensionnement.
"""

from __future__ import annotations

from typing import Any

from app.services.alize_special_load import GRID_SUGGESTIONS

PRESET_STATUS = "valeurs_projet_a_confirmer"
PRESET_NOTE = (
    "Valeurs projet / à confirmer. "
    "L'entraxe avant déduit d'environ 0,663 m est provisoire. "
    "Toutes les coordonnées, forces, pressions et rayons restent éditables."
)

_AV_X = (-1.8465, -1.1835, 1.1835, 1.8465)
_AR_X = (-1.400, 1.400)
_AV_Y = 0.0
_AR_Y = 7.50


def _wheel(wheel_id: str, x_m: float, y_m: float, force_kn: float, radius_m: float) -> dict[str, Any]:
    return {
        "id": wheel_id,
        "x_m": x_m,
        "y_m": y_m,
        "force_kn": force_kn,
        "pressure_mpa": 1.0,
        "radius_m": radius_m,
    }


def _av(force_kn: float, radius_m: float) -> list[dict[str, Any]]:
    return [_wheel(f"AV{i + 1}", x, _AV_Y, force_kn, radius_m) for i, x in enumerate(_AV_X)]


def _ar(force_kn: float, radius_m: float) -> list[dict[str, Any]]:
    return [_wheel(f"AR{i + 1}", x, _AR_Y, force_kn, radius_m) for i, x in enumerate(_AR_X)]


def kalmar_cases() -> dict[str, list[dict[str, Any]]]:
    av_charge = _av(190.3, 0.246)
    ar_charge = _ar(165.8, 0.230)
    av_vide = _av(112.8, 0.190)
    ar_vide = _ar(208.0, 0.257)
    return {
        "av_charge": av_charge,
        "ar_charge": ar_charge,
        "complet_charge": av_charge + ar_charge,
        "av_vide": av_vide,
        "ar_vide": ar_vide,
        "complet_vide": av_vide + ar_vide,
    }


def special_load_presets() -> list[dict[str, Any]]:
    cases = kalmar_cases()
    labels = (
        ("av_charge", "Avant chargé"),
        ("ar_charge", "Arrière chargé"),
        ("complet_charge", "Véhicule chargé complet"),
        ("av_vide", "Avant vide"),
        ("ar_vide", "Arrière vide"),
        ("complet_vide", "Véhicule vide complet"),
    )
    group = "KALMAR DRG450-75C5XS — Loire-sur-Rhône"
    return [
        {
            "id": f"kalmar_drg450_{key}",
            "group": group,
            "label": f"{group} — {label}",
            "case": key,
            "status": PRESET_STATUS,
            "note": PRESET_NOTE,
            "wheels": wheels,
        }
        for key, label in labels
        for wheels in [cases[key]]
    ]
