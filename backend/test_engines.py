"""
test_engines.py — correctness tests for JARVIS's engineering engines.

The engines (stress / stackup / materials / fasteners) ARE the product: their
numbers must be trustworthy, because an engineer acts on them. These tests pin
each engine to textbook / ISO-standard values so a future edit can't silently
break the physics.

Run:  pytest test_engines.py -q      (from the backend/ directory)
"""
import math
import pytest

import stress_check
import materials
import fasteners
import stackup


def approx(a, b, rel=0.02):
    return a == pytest.approx(b, rel=rel)


# ── section properties (closed-form) ─────────────────────────────────────────
def test_rect_section_properties():
    p = stress_check.section_properties("rect", width_mm=20, height_mm=5)
    assert approx(p["A"], 100)
    assert approx(p["I"], 20 * 5 ** 3 / 12)        # b·h³/12 = 208.33 mm⁴
    assert approx(p["c"], 2.5)


def test_circle_section_properties():
    p = stress_check.section_properties("circle", diameter_mm=10)
    assert approx(p["A"], math.pi * 100 / 4)
    assert approx(p["I"], math.pi * 10 ** 4 / 64)
    assert approx(p["J"], math.pi * 10 ** 4 / 32)


def test_tube_rejects_inner_ge_outer():
    with pytest.raises(ValueError):
        stress_check.section_properties("tube", diameter_mm=10, inner_diameter_mm=10)


# ── stress (textbook hand-calcs) ─────────────────────────────────────────────
def test_axial_stress_and_fos():
    # 27600 N over A = 100 mm² → 276 MPa = sy of 6061-T6 → FoS ≈ 1.0
    r = stress_check.analyze("axial", "aluminum 6061", "rect",
                             force_n=27600, width_mm=10, height_mm=10)
    assert r["ok"]
    assert approx(r["applied_stress_MPa"], 276)
    assert approx(r["safety_factor"], 1.0, rel=0.03)


def test_cantilever_bending_matches_hand_calc():
    # F=200N, L=60mm, rect b=20 h=5 → I=208.33, c=2.5, M=12000, σ=144 MPa
    r = stress_check.analyze("bending_cantilever", "aluminum 6061", "rect",
                             force_n=200, length_mm=60, width_mm=20, height_mm=5)
    assert r["ok"]
    assert approx(r["applied_stress_MPa"], 144)
    assert approx(r["safety_factor"], 276 / 144, rel=0.03)   # ≈ 1.92
    assert r["verdict"] == "MARGINAL"
    # Traceability must be present so the engineer can verify the number.
    assert "method" in r and "reference" in r and "assumptions" in r


def test_buckling_short_column_governed_by_yield():
    # A short, stubby steel column must be governed by YIELD (squash), not Euler —
    # this is the short-column guard. Without it the FoS would be wildly over-rated.
    r = stress_check.analyze("buckling", "steel", "circle",
                             force_n=1000, length_mm=20, diameter_mm=30)
    assert r["ok"]
    assert r["governing_mode"].startswith("yield")
    assert r["governing_load_N"] == pytest.approx(
        min(r["euler_critical_load_N"], r["squash_yield_load_N"]), rel=1e-6)


def test_buckling_long_column_governed_by_euler():
    # A long, slender column should be governed by Euler buckling.
    r = stress_check.analyze("buckling", "steel", "circle",
                             force_n=1000, length_mm=2000, diameter_mm=10)
    assert r["ok"]
    assert r["governing_mode"] == "buckling"


def test_brittle_material_demands_more_margin():
    # The verdict bar is stricter for brittle / printed parts than for ductile metal.
    assert stress_check._verdict(2.2, brittle=False) == "PASS"
    assert stress_check._verdict(2.2, brittle=True) == "MARGINAL"


# ── materials ────────────────────────────────────────────────────────────────
def test_material_lookup_and_mass():
    m = materials.get_material("aluminum 6061")
    assert m and "6061" in m.name
    # 1000 mm³ (= 1 cm³) of aluminium ≈ 2.70 g
    assert approx(materials.mass_grams(1000, "aluminum 6061"), 2.70, rel=0.01)


def test_material_lookup_does_not_false_match():
    # The whole-token alias fix: 'material' must NOT resolve via the 'al' alias.
    assert materials.get_material("material") is None
    assert materials.get_material("aluminium") is not None  # real alias still works


# ── fasteners (ISO metric) ───────────────────────────────────────────────────
@pytest.mark.parametrize("size,major,pitch,clear_normal", [
    ("M3", 3.0, 0.5, 3.4),
    ("M5", 5.0, 0.8, 5.5),
    ("M6", 6.0, 1.0, 6.6),
])
def test_fastener_tap_and_clearance(size, major, pitch, clear_normal):
    r = fasteners.fastener_report(size)
    assert r["ok"]
    assert approx(r["thread_pitch_mm"], pitch, rel=0.001)
    # Tap drill ≈ major − pitch (≈75% thread rule).
    assert approx(r["tap_drill_mm"], major - pitch, rel=0.05)
    assert approx(r["clearance_hole_mm"], clear_normal, rel=0.02)


# ── tolerance stack-up ───────────────────────────────────────────────────────
def test_stackup_worst_case_and_rss():
    # Two +tol contributors of ±0.1: WC tol = 0.2, RSS = √(0.1²+0.1²) = 0.1414.
    r = stackup.analyze_stack([
        {"nominal": 50, "tol": 0.1, "direction": 1},
        {"nominal": 50, "tol": 0.1, "direction": 1},
    ])
    assert r["ok"]
    assert approx(r["nominal_gap"], 100, rel=1e-6)
    assert approx(r["worst_case"]["tolerance"], 0.2, rel=0.001)
    assert approx(r["rss"]["tolerance"], math.hypot(0.1, 0.1), rel=0.01)
    # The 3σ-labelling fix: parametric band present and ordered around the mean.
    mc = r["monte_carlo"]
    assert mc["minus_3sigma"] < mc["mean"] < mc["plus_3sigma"]
