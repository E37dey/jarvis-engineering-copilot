"""
stackup.py — 1-D tolerance stack-up analysis for JARVIS.

Executes the methods described in references/tolerance_stackup.md instead of
just citing them: given a chain of dimensions (each with a nominal and a
tolerance and a +/- direction around a target gap), it computes the resulting
gap by Worst-Case, statistical RSS, and Monte-Carlo, and judges it against a
requirement. Pure stdlib (math + random); no dependencies.

Conventions: all lengths/tolerances in the same unit (mm by convention).
Each contributor closes (-) or opens (+) the measured gap as you traverse the
dimension loop. Tolerances are treated as ± half-tolerances about a mean.
"""

import math
import random


def _half_tol(c):
    """Return (mean_offset, half_tol) for a contributor, supporting either a
    symmetric 'tol' or asymmetric 'tol_plus'/'tol_minus' (about the nominal)."""
    if "tol" in c and c["tol"] is not None:
        return 0.0, abs(float(c["tol"]))
    tp = abs(float(c.get("tol_plus", 0.0)))
    tm = abs(float(c.get("tol_minus", 0.0)))
    mean_offset = (tp - tm) / 2.0      # shift of the mean from nominal
    half = (tp + tm) / 2.0             # half the total band
    return mean_offset, half


def analyze_stack(contributors, requirement=None, samples=10000,
                  sigma_per_tol=3.0, distribution="normal", seed=42):
    """Analyze a 1-D tolerance stack.

    contributors: list of dicts, each:
        name        (str, optional)
        nominal     (float)              nominal dimension
        tol         (float)              symmetric ± half-tolerance
          -- or --  tol_plus / tol_minus (asymmetric, about nominal)
        direction   (+1 opens gap / -1 closes gap; default +1)
    requirement: optional dict {min: float, max: float} the gap must satisfy.
    samples: Monte-Carlo sample count.
    sigma_per_tol: how many sigma the half-tolerance represents (±3σ default).
    distribution: 'normal' or 'uniform' for the Monte-Carlo model.

    Returns a structured report with nominal gap, Worst-Case, RSS, Monte-Carlo
    stats, and (if a requirement is given) a fit verdict per method.
    Never raises — returns {'ok': False, 'error': ...} on bad input."""
    try:
        if not contributors:
            return {"ok": False, "error": "no contributors given"}

        nominal_gap = 0.0
        wc_tol = 0.0
        rss_var = 0.0
        mean_gap = 0.0
        items = []
        for c in contributors:
            nom = float(c["nominal"])
            direction = 1 if c.get("direction", 1) >= 0 else -1
            mean_off, half = _half_tol(c)
            nominal_gap += direction * nom
            mean_gap += direction * (nom + mean_off)
            wc_tol += half                      # worst-case: tolerances add linearly
            rss_var += half ** 2                # RSS: variances add
            items.append({"name": c.get("name", f"dim{len(items)+1}"),
                          "nominal": nom, "direction": direction,
                          "half_tol": round(half, 4)})

        rss_tol = math.sqrt(rss_var)

        report = {
            "ok": True,
            "contributors": items,
            "nominal_gap": round(nominal_gap, 4),
            "worst_case": {
                "tolerance": round(wc_tol, 4),
                "min": round(nominal_gap - wc_tol, 4),
                "max": round(nominal_gap + wc_tol, 4),
            },
            "rss": {
                "tolerance": round(rss_tol, 4),   # = combined ±(sigma_per_tol)·σ band
                "min": round(nominal_gap - rss_tol, 4),
                "max": round(nominal_gap + rss_tol, 4),
            },
        }

        # Monte-Carlo
        rng = random.Random(seed)
        results = []
        for _ in range(int(samples)):
            g = 0.0
            for c in contributors:
                nom = float(c["nominal"])
                direction = 1 if c.get("direction", 1) >= 0 else -1
                mean_off, half = _half_tol(c)
                center = nom + mean_off
                if distribution == "uniform":
                    val = center + rng.uniform(-half, half)
                else:
                    sd = half / sigma_per_tol if sigma_per_tol else 0.0
                    val = rng.gauss(center, sd)
                g += direction * val
            results.append(g)
        results.sort()
        n = len(results)
        mc_mean = sum(results) / n
        mc_std = math.sqrt(sum((x - mc_mean) ** 2 for x in results) / n)
        report["monte_carlo"] = {
            "samples": n,
            "distribution": distribution,
            "mean": round(mc_mean, 4),
            "std": round(mc_std, 4),
            "min": round(results[0], 4),
            "max": round(results[-1], 4),
            # Parametric ±3σ band (mean ± 3·std) — the conventional statistical bounds.
            "minus_3sigma": round(mc_mean - 3 * mc_std, 4),
            "plus_3sigma": round(mc_mean + 3 * mc_std, 4),
            # Empirical sample quantiles (order statistics) — a diagnostic, NOT σ bounds.
            "empirical_p0_135": round(results[int(0.00135 * n)], 4),
            "empirical_p99_865": round(results[min(int(0.99865 * n), n - 1)], 4),
        }

        if requirement:
            lo = requirement.get("min", float("-inf"))
            hi = requirement.get("max", float("inf"))
            out = sum(1 for x in results if x < lo or x > hi)
            report["requirement"] = {"min": lo, "max": hi}
            report["verdict"] = {
                "worst_case": "PASS" if (report["worst_case"]["min"] >= lo and
                                         report["worst_case"]["max"] <= hi) else "FAIL",
                "rss": "PASS" if (report["rss"]["min"] >= lo and
                                  report["rss"]["max"] <= hi) else "FAIL",
                "monte_carlo_fallout_ppm": round(out / n * 1_000_000, 1),
            }
            report["recommendation"] = _recommend(report)
        return report
    except (KeyError, TypeError, ValueError) as e:
        return {"ok": False, "error": f"bad contributor data: {e}"}
    except Exception as e:
        return {"ok": False, "error": f"stack-up failed: {e}"}


def _recommend(report):
    wc = report["verdict"]["worst_case"]
    rss = report["verdict"]["rss"]
    ppm = report["verdict"]["monte_carlo_fallout_ppm"]
    if wc == "PASS":
        return ("Worst-case passes: 100% of assemblies fit even at all extremes. "
                "You may be able to loosen the tightest tolerance to cut cost.")
    if rss == "PASS":
        return (f"Worst-case fails but RSS passes (~{ppm:.0f} ppm fallout). Acceptable "
                "for volume production with process control; risky for low-volume/no-sort. "
                "Tighten the highest-leverage contributor or reduce part count in the loop.")
    return ("Both worst-case and RSS fail. Tighten the few largest contributors, "
            "reduce the number of parts in the loop, change the datum scheme, or add "
            "an adjustment feature (shim/slot) to absorb the stack.")
