"""Data centre resource model helpers used by the SimPy twin."""
from app.simulation.engine import SimDataCenterSpec

CITY_COORDINATES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
}

def rack_count(dc: SimDataCenterSpec, units_per_rack: int = 48) -> int:
    return max(1, (dc.total_compute_units + units_per_rack - 1) // units_per_rack)
