"""
Interaction-scale normalization (the PVAEH SPATIAL_DOMAIN_SCALING_TRANSFORM).

Normalizes raw timing/interaction metrics across scenarios of different difficulty so a
slow agent on a hard scenario isn't confused with a slow agent on an easy one. Coefficients
are the spec's `configured_initial` values; they remain calibration_required until tuned
against a real early-call corpus.

PVAEH v1.0  -  CollTech / Andre Collier
"""
from __future__ import annotations

from dataclasses import dataclass

EPSILON = 1e-9

# Reference scales (ms) and weights — spec: configured_initial.
LATENCY_REFERENCE_MS = 1500.0
SILENCE_REFERENCE_MS = 2200.0
OVERLAP_REFERENCE_MS = 750.0

LATENCY_WEIGHT = 0.30
SILENCE_WEIGHT = 0.20
OVERLAP_WEIGHT = 0.20
DURATION_WEIGHT = 0.15
EDGE_PRESSURE_WEIGHT = 0.15

# EDGE_PRESSURE -> numeric (configured_initial / calibration_required).
EDGE_PRESSURE_NUMERIC = {"low": 0.25, "medium": 0.50, "high": 0.75, "very_high": 1.00}


@dataclass
class RawInteraction:
    response_latency_ms: float
    silence_duration_ms: float
    turn_overlap_ms: float
    call_duration_seconds: float
    scenario_target_duration_seconds: float
    edge_pressure: str


def normalized_interaction_pressure(r: RawInteraction) -> float:
    edge = EDGE_PRESSURE_NUMERIC.get(r.edge_pressure, 0.5)
    return (
        LATENCY_WEIGHT * r.response_latency_ms / max(LATENCY_REFERENCE_MS, EPSILON)
        + SILENCE_WEIGHT * r.silence_duration_ms / max(SILENCE_REFERENCE_MS, EPSILON)
        + OVERLAP_WEIGHT * r.turn_overlap_ms / max(OVERLAP_REFERENCE_MS, EPSILON)
        + DURATION_WEIGHT * r.call_duration_seconds / max(r.scenario_target_duration_seconds, EPSILON)
        + EDGE_PRESSURE_WEIGHT * edge
    )
