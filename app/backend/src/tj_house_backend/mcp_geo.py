from __future__ import annotations

import math


def haversine_distance_meters(
    *,
    lon1: float,
    lat1: float,
    lon2: float,
    lat2: float,
) -> float:
    """Compute distance between two WGS84/GCJ02-like coordinates.

    Accuracy is sufficient for shortlisting/sorting at city scale.
    """

    radius_meters = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return radius_meters * c

