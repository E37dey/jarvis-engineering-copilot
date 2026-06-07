"""
Tests for JARVIS's engineering analysis layer: stress_check, stackup, materials,
fasteners. Values are checked against closed-form mechanics and standard tables,
locking in the correctness these modules were validated against when built.

conftest.py puts backend/ on sys.path.
"""
import math
import pytest

import stress_check
import stackup
import materials
import fasteners


# ─────────────────────────── stress_check ───────────────────────────
class TestStressEngine:
    def test_axial(self):
        # 10 kN on a 10x10 rod (A=100mm^2) -> 100 MPa; AL6061 sy=276 -> FoS 2.76
        r = stress_check.analyze("axial", "aluminum 6061", "rect",
                                 force_n=10000, width_mm=10, height_mm=10)
        assert r["ok"]
        assert r["applied_stress_MPa"] == pytest.approx(100.0, rel=1e-3)
        assert r["safety_factor"] == pytest.approx(2.76, rel=1e-2)
        assert r["verdict"] == "PASS"

    def test_cantilever_bending(self):
        # F=100 L=100 rect 10x10 steel -> sigma 60 MPa, deflection 0.2 mm
        r = stress_check.analyze("bending_cantilever", "steel", "rect",
                                 force_n=100, length_mm=100, width_mm=10, height_mm=10)
        assert r["applied_stress_MPa"] == pytest.approx(60.0, rel=1e-3)
        assert r["max_deflection_mm"] == pytest.approx(0.2, rel=1e-2)

    def test_simply_supported_bending(self):
        # M=FL/4 -> sigma 15 MPa, deflection 0.0125 mm
        r = stress_check.analyze("bending_simply_supported", "steel", "rect",
                                 force_n=100, length_mm=100, width_mm=10, height_mm=10)
        assert r["applied_stress_MPa"] == pytest.approx(15.0, rel=1e-3)
        assert r["max_deflection_mm"] == pytest.approx(0.0125, rel=1e-2)

    def test_torsion_round_shaft(self):
        # d=10, T=10000 N*mm -> tau = T*c/J = 10000*5/(pi*10^4/32) ~ 50.93 MPa
        r = stress_check.analyze("torsion", "steel", "circle",
                                 torque_nmm=10000, diameter_mm=10, length_mm=100)
        assert r["applied_shear_MPa"] == pytest.approx(50.93, rel=1e-2)
        assert "twist_deg" in r

    def test_euler_buckling(self):
        # pinned-pinned, L=500, circle d=10, steel -> Pcr ~ 3876 N
        r = stress_check.analyze("buckling", "steel", "circle",
                                 force_n=1000, length_mm=500, diameter_mm=10)
        assert r["critical_load_N"] == pytest.approx(3876, rel=1e-2)

    def test_fdm_knockdown_and_fail(self):
        # printed PLA halves the allowable (50 -> 25 MPa); 50 MPa applied -> FAIL
        r = stress_check.analyze("axial", "pla", "rect",
                                 force_n=5000, width_mm=10, height_mm=10, printed=True)
        assert r["allowable_MPa"] == pytest.approx(25.0)
        assert r["verdict"] == "FAIL"

    def test_graceful_errors(self):
        assert stress_check.analyze("axial", "steel", "circle", force_n=100)["ok"] is False
        assert stress_check.analyze("bogus", "steel", "rect", force_n=1,
                                    width_mm=1, height_mm=1)["ok"] is False


# ─────────────────────────── stackup ───────────────────────────
class TestStackUp:
    THREE = [{"nominal": 10, "tol": 0.1}, {"nominal": 10, "tol": 0.1}, {"nominal": 10, "tol": 0.1}]

    def test_worst_case_and_rss(self):
        r = stackup.analyze_stack(self.THREE)
        assert r["nominal_gap"] == pytest.approx(30.0)
        assert r["worst_case"]["tolerance"] == pytest.approx(0.3)
        assert r["rss"]["tolerance"] == pytest.approx(math.sqrt(0.03), rel=1e-3)

    def test_monte_carlo(self):
        r = stackup.analyze_stack(self.THREE)
        mc = r["monte_carlo"]
        assert mc["mean"] == pytest.approx(30.0, abs=0.02)
        assert mc["std"] == pytest.approx(0.0577, abs=0.005)

    def test_requirement_verdicts(self):
        assert stackup.analyze_stack(self.THREE, requirement={"min": 29.6, "max": 30.4})["verdict"]["worst_case"] == "PASS"
        r = stackup.analyze_stack(self.THREE, requirement={"min": 29.8, "max": 30.2})
        assert r["verdict"]["worst_case"] == "FAIL"
        assert r["verdict"]["rss"] == "PASS"

    def test_direction_and_asymmetric(self):
        r = stackup.analyze_stack([{"nominal": 50, "tol": 0.1, "direction": 1},
                                   {"nominal": 20, "tol": 0.05, "direction": -1}])
        assert r["nominal_gap"] == pytest.approx(30.0)
        assert r["worst_case"]["tolerance"] == pytest.approx(0.15)
        r2 = stackup.analyze_stack([{"nominal": 10, "tol_plus": 0.2, "tol_minus": 0.0}])
        assert r2["worst_case"]["tolerance"] == pytest.approx(0.1)

    def test_graceful_errors(self):
        assert stackup.analyze_stack([])["ok"] is False
        assert stackup.analyze_stack([{"nope": 1}])["ok"] is False


# ─────────────────────────── materials ───────────────────────────
class TestMaterials:
    def test_resolution_and_aliases(self):
        assert materials.get_material("steel").name.startswith("Mild")
        assert materials.get_material("AL").name.startswith("Aluminum")
        assert materials.get_material("Ti-6Al-4V") is not None
        assert materials.get_material("unobtainium") is None

    def test_mass(self):
        # 1000 mm^3 (=1 cm^3) of aluminum 6061 (rho 2.70) -> 2.70 g
        assert materials.mass_grams(1000, "aluminum 6061") == pytest.approx(2.70, rel=1e-3)
        assert materials.mass_grams(1000, "nope") is None

    def test_report(self):
        r = materials.material_report("titanium", volume_mm3=1000)
        assert r["ok"] and r["yield_strength_MPa"] == 880
        assert r["mass_g"] == pytest.approx(4.43, rel=1e-3)
        assert materials.material_report("nope")["ok"] is False


# ─────────────────────────── fasteners ───────────────────────────
class TestFasteners:
    def test_normalization(self):
        for s in ("M3", "m3", "3", "M3x0.5"):
            assert fasteners.get_fastener(s)["size"] == "M3"
        assert fasteners.get_fastener("M7") is None

    def test_tap_and_clearance(self):
        assert fasteners.tap_drill("M3") == 2.5
        assert fasteners.tap_drill("M5") == 4.2
        assert fasteners.tap_drill("M6") == 5.0
        assert fasteners.clearance_hole("M3") == 3.4
        assert fasteners.clearance_hole("M3", "close") == 3.2
        assert fasteners.clearance_hole("M3", "loose") == 3.6

    def test_report(self):
        r = fasteners.fastener_report("M5")
        assert r["ok"] and r["thread_pitch_mm"] == 0.8 and r["hex_key_mm"] == 4.0
        assert r["hex_nut_width_af_mm"] == 8.0 and r["heat_set_insert_hole_mm"] == 6.4
        assert fasteners.fastener_report("M99")["ok"] is False
