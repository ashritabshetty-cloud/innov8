"""Carbon emissions calculator following exact energy × intensity / 1000 formula."""

from __future__ import annotations

from typing import Optional, Tuple


def calculate_emissions_kg(
    energy_kwh: float,
    carbon_intensity_gco2_kwh: float,
) -> float:
    """Compute estimated CO2e emissions in kg: Energy (kWh) * Carbon Intensity (gCO2e/kWh) / 1000."""
    if energy_kwh <= 0 or carbon_intensity_gco2_kwh < 0:
        return 0.0
    return round((float(energy_kwh) * float(carbon_intensity_gco2_kwh)) / 1000.0, 4)


def calculate_carbon_savings(
    baseline_emissions_kg: Optional[float],
    optimized_emissions_kg: Optional[float],
    baseline_valid: bool,
) -> Tuple[float, float, str]:
    """Return (savings_kg, savings_pct, explanation) without claiming savings unless baseline is valid."""
    if not baseline_valid or baseline_emissions_kg is None or optimized_emissions_kg is None:
        return (
            0.0,
            0.0,
            "No valid baseline execution plan exists; carbon savings cannot be claimed.",
        )

    if baseline_emissions_kg <= 0:
        return (0.0, 0.0, "Baseline emissions are zero; no measurable savings.")

    delta = round(baseline_emissions_kg - optimized_emissions_kg, 4)
    if delta <= 0:
        return (
            0.0,
            0.0,
            "Optimized plan does not reduce emissions below the valid baseline (moved or constrained for capacity/deadline).",
        )

    pct = round((100.0 * delta / baseline_emissions_kg), 2)
    return (
        delta,
        pct,
        f"Saves {delta:.2f} kg CO2e ({pct:.1f}%) compared against baseline immediate execution.",
    )
