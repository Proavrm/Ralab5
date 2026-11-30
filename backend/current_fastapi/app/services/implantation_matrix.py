"""Contrôle commun des matrices affines de l'implantation.

Les mêmes seuils sont repris par PostgreSQL et par l'atelier.
Le déterminant seul ne suffit pas.
"""
from __future__ import annotations

import math

MIN_DETERMINANT = 1e-6
MIN_SCALE = 0.01
MAX_SCALE = 1e6
MAX_TRANSLATION = 1e12
MAX_CONDITION_SQUARED = 1e12


def matrix_is_stable(a, b, c, d, e, f) -> bool:
    values = (a, b, c, d, e, f)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        return False
    if not all(math.isfinite(float(value)) for value in values):
        return False
    a, b, c, d, e, f = (float(value) for value in values)
    if abs(e) > MAX_TRANSLATION or abs(f) > MAX_TRANSLATION:
        return False
    det = a * d - b * c
    if det < MIN_DETERMINANT:
        return False
    column_x = math.hypot(a, b)
    column_y = math.hypot(c, d)
    if column_x < MIN_SCALE or column_x > MAX_SCALE or column_y < MIN_SCALE or column_y > MAX_SCALE:
        return False
    frobenius_squared = a * a + b * b + c * c + d * d
    discriminant = frobenius_squared * frobenius_squared - 4 * det * det
    if discriminant < 0:
        discriminant = 0.0
    root = math.sqrt(discriminant)
    largest = (frobenius_squared + root) / 2
    smallest = (frobenius_squared - root) / 2
    if smallest <= 1e-12 or largest / smallest > MAX_CONDITION_SQUARED:
        return False
    return True


def assert_stable_matrix(a, b, c, d, e, f) -> None:
    if not matrix_is_stable(a, b, c, d, e, f):
        raise ValueError("matrice instable")
