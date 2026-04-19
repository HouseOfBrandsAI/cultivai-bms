"""VPD helper — Magnus formula. Hardware-independent; shared by virtual drivers."""
from __future__ import annotations

import math


def calculate_vpd(temp_f: float, rh_pct: float) -> float:
    """Saturation deficit in kPa via the Magnus/Tetens approximation.

    temp_f: air temperature in °F.
    rh_pct: relative humidity percent (0-100).
    Returns: VPD in kPa (clamped >= 0).
    """
    temp_c = (temp_f - 32.0) * 5.0 / 9.0
    a, b = 17.27, 237.7
    svp = 0.6108 * math.exp((a * temp_c) / (b + temp_c))
    vpd = svp * (1.0 - (rh_pct / 100.0))
    return max(0.0, vpd)
