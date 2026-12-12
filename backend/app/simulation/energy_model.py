"""Energy and carbon accounting helpers. Inputs may be forecast or fallback data."""

def energy_kwh(power_kw: float, hours: float, pue: float) -> float:
    return max(0.0, power_kw * hours * pue)

def emissions_kg(power_kw: float, hours: float, pue: float, carbon_gco2_kwh: float,
                 renewable_pct: float = 0.0) -> float:
    grid_factor = max(0.0, 1.0 - min(100.0, max(0.0, renewable_pct)) / 100.0)
    return energy_kwh(power_kw, hours, pue) * max(0.0, carbon_gco2_kwh) * grid_factor / 1000.0
