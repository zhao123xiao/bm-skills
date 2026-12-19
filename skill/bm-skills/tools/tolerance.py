"""Shared numeric tolerance arithmetic for whitebox measurement gates."""
from __future__ import annotations
import math


def relative_error_pct(reference_value: float, model_value: float) -> float:
    if not math.isfinite(float(reference_value)) or not math.isfinite(float(model_value)):
        raise ValueError("measurement values must be finite")
    if float(reference_value) == 0:
        raise ValueError("relative error is undefined for a zero reference")
    return abs(float(model_value) - float(reference_value)) / abs(float(reference_value)) * 100.0


def within_tolerance(error_pct: float, tolerance_pct: float) -> bool:
    """The boundary is inclusive; only meaningful floating point roundoff is softened."""
    error, tolerance = float(error_pct), float(tolerance_pct)
    if not math.isfinite(error) or not math.isfinite(tolerance) or error < 0 or tolerance < 0:
        raise ValueError("error and tolerance must be finite non-negative percentages")
    return error <= tolerance or math.isclose(error, tolerance, rel_tol=1e-12, abs_tol=1e-12)


def valid_scene_limit(limit: float | None) -> bool:
    """Ceiling for declared relative Q0 comparisons, independent of Q1."""
    return type(limit) in (int, float) and 0 <= limit <= 5.0
