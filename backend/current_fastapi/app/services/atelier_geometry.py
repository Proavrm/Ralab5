"""Similitude du prototype V18.7.

monde = translation + échelle × rotation × local.
Le recadrage n'entre pas dans cette transformation.
"""
from __future__ import annotations

import math


def local_to_world(point: dict, layer: dict) -> dict:
    angle = float(layer["rotation"]) * math.pi / 180
    scale = float(layer["scale"])
    return {
        "x": float(layer["x"]) + scale * (math.cos(angle) * float(point["x"]) - math.sin(angle) * float(point["y"])),
        "y": float(layer["y"]) + scale * (math.sin(angle) * float(point["x"]) + math.cos(angle) * float(point["y"])),
    }


def world_to_local(point: dict, layer: dict) -> dict:
    angle = -float(layer["rotation"]) * math.pi / 180
    scale = float(layer["scale"])
    dx = (float(point["x"]) - float(layer["x"])) / scale
    dy = (float(point["y"]) - float(layer["y"])) / scale
    return {
        "x": math.cos(angle) * dx - math.sin(angle) * dy,
        "y": math.sin(angle) * dx + math.cos(angle) * dy,
    }


def compute_calage(pairs: list[dict]) -> dict:
    """Même calcul que computeCalage du HTML V18.7.

    Chaque paire fournit le point monde de référence `a` et le point natif
    du mobile `b`.
    """
    if len(pairs) < 2:
        raise ValueError("Deux paires au minimum.")
    count = len(pairs)
    ca = {
        "x": sum(float(pair["a"]["x"]) for pair in pairs) / count,
        "y": sum(float(pair["a"]["y"]) for pair in pairs) / count,
    }
    cb = {
        "x": sum(float(pair["b"]["x"]) for pair in pairs) / count,
        "y": sum(float(pair["b"]["y"]) for pair in pairs) / count,
    }
    horizontal = 0.0
    vertical = 0.0
    denominator = 0.0
    for pair in pairs:
        bx = float(pair["b"]["x"]) - cb["x"]
        by = float(pair["b"]["y"]) - cb["y"]
        ax = float(pair["a"]["x"]) - ca["x"]
        ay = float(pair["a"]["y"]) - ca["y"]
        horizontal += bx * ax + by * ay
        vertical += bx * ay - by * ax
        denominator += bx * bx + by * by
    if denominator < 1e-8:
        raise ValueError("Repères mobiles confondus.")
    slope_a = horizontal / denominator
    slope_b = vertical / denominator
    origin_x = ca["x"] - slope_a * cb["x"] + slope_b * cb["y"]
    origin_y = ca["y"] - slope_b * cb["x"] - slope_a * cb["y"]
    residual = math.sqrt(
        sum(
            (origin_x + slope_a * float(pair["b"]["x"]) - slope_b * float(pair["b"]["y"]) - float(pair["a"]["x"])) ** 2
            + (origin_y + slope_b * float(pair["b"]["x"]) + slope_a * float(pair["b"]["y"]) - float(pair["a"]["y"])) ** 2
            for pair in pairs
        )
        / count
    )
    scale = math.hypot(slope_a, slope_b)
    if not math.isfinite(residual) or scale < 1e-8:
        raise ValueError("Repères de référence confondus ou invalides.")
    return {
        "x": origin_x,
        "y": origin_y,
        "scale": scale,
        "rotation": math.atan2(slope_b, slope_a) * 180 / math.pi,
        "rms": residual,
    }


def transform_group(layers: list[dict], target_id: int, key: str, value: float) -> list[dict]:
    """Déplacement solidaire de transformSet, sans écrire les calques ancrés."""
    target = next(layer for layer in layers if int(layer["id"]) == int(target_id))
    component = target.get("composante")
    group = [layer for layer in layers if component and layer.get("composante") == component] or [target]
    updated = [dict(layer) for layer in layers]
    by_id = {int(layer["id"]): layer for layer in updated}
    origin_x = float(target["x"])
    origin_y = float(target["y"])
    if key in {"x", "y"}:
        delta = float(value) - float(target[key])
        for layer in group:
            by_id[int(layer["id"])][key] = float(layer[key]) + delta
        return updated
    if key == "rotation":
        angle = (float(value) - float(target["rotation"])) * math.pi / 180
        ratio = 1.0
    elif key == "scale":
        angle = 0.0
        ratio = max(0.01, float(value)) / float(target["scale"])
    else:
        raise ValueError("Transformation inconnue.")
    for layer in group:
        current = by_id[int(layer["id"])]
        dx = float(layer["x"]) - origin_x
        dy = float(layer["y"]) - origin_y
        current["x"] = origin_x + ratio * (math.cos(angle) * dx - math.sin(angle) * dy)
        current["y"] = origin_y + ratio * (math.sin(angle) * dx + math.cos(angle) * dy)
        current["rotation"] = float(layer["rotation"]) + angle * 180 / math.pi
        current["scale"] = float(layer["scale"]) * ratio
    return updated
