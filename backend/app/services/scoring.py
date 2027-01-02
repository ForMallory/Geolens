from math import radians, sin, cos, sqrt, atan2, exp

def haversine_km(latitude: float, longitude: float, target_lat: float, target_lon: float) -> float:
    """Spherical great-circle distance with numerical clipping near antipodes."""
    a, b = radians(latitude), radians(target_lat)
    dlat, dlon = b-a, radians(target_lon-longitude)
    h = sin(dlat/2)**2 + cos(a)*cos(b)*sin(dlon/2)**2
    h = max(0., min(1., h))
    return 6371.0088 * 2 * atan2(sqrt(h), sqrt(1-h))

RANKED_DECAY_KM = 2000.0

def points(distance_km: float, ep: int, decay_km: float = RANKED_DECAY_KM) -> tuple[int, int]:
    if decay_km <= 0:
        raise ValueError("distance_decay_km must be positive")
    factor = exp(-max(0., distance_km) / decay_km)
    return round(900*factor), round(max(0,min(100,ep))*factor)
