"""Check the reported risk comparisons and displayed text without patient files."""
import csv
import hashlib
import json
import math
import re
from pathlib import Path

from transport_checks import DIGESTS, EXPECTED, NAMES

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "results" / "frozen"


def table(name):
    with (FROZEN / "tables" / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(condition, label):
    if not condition:
        raise ValueError(label)


def followup_bounds(b):
    """Intersection bounds for the hour-six and left-truncation criteria."""
    total, observed, truncated, eligible = (b[key] for key in
        ("raw_patients", "observed_at_landmark", "onset_left_truncated", "eligible_patients"))
    check(b["prevalent_sepsis"] == 0 and 0 < eligible <= observed <= total
          and 0 <= truncated <= total, "Review cohort definitions")
    lower = max(eligible, observed - truncated)
    upper = min(observed, total - truncated)
    check(lower <= upper, "Incompatible cohort margins")
    return [(n - eligible, (n - eligible) / n) for n in (lower, upper)]


def local_constant(n, events):
    """Use the other four folds' prevalence for each held-out patient."""
    rows = [r for r in table("system_b_recalibration_parameters") if r["model"] == "LightGBM"]
    check(sorted(int(r["fold"]) for r in rows) == list(range(1, 6)), "Calibration folds")
    seen = cases = brier = loss = 0
    for row in rows:
        train, pos = int(row["training_patients"]), int(row["training_events"])
        count, y = n - train, events - pos
        check(0 < pos < train < n and 0 <= y <= count, "Training fold counts")
        p = pos / train
        seen += count
        cases += y
        brier += y * (1 - p)**2 + (count - y) * p**2
        loss -= y * math.log(p) + (count - y) * math.log1p(-p)
    check((seen, cases) == (n, events), "Held-out totals")
    return brier / n, loss / n


def compare():
    b = {r["metric"]: float(r["value"]) for r in table("system_b_cohort_summary")}
    check((b["eligible_patients"], b["positive_events"]) == EXPECTED[1][:2], "System B cohort")
    bounds = followup_bounds(b)
    check([(n, round(100 * f, 2)) for n, f in bounds] == [(1736, 8.80), (1795, 9.08)],
          "Follow-up bounds")
    print("System B follow-up exclusions:", *(f"{n:,.0f} ({f:.2%})" for n, f in bounds))
    local = local_constant(b["eligible_patients"], b["positive_events"])
    a_rate = EXPECTED[0][1] / EXPECTED[0][0]
    b_rate = b["positive_events"] / b["eligible_patients"]
    constant = (a_rate**2 + b_rate * (1 - 2 * a_rate),
                -b_rate * math.log(a_rate) - (1 - b_rate) * math.log1p(-a_rate))
    pairs = [("Training prevalence", constant)]
    internal = table("internal_validation_summary")
    external = table("system_b_external_validation_summary")
    check(len(internal) == len(external) == 3, "Model count")
    for i, (a, b) in enumerate(zip(internal, external)):
        check(a["model"] == b["model"], "Model mismatch")
        for j, row in enumerate((a, b)):
            check(abs(float(row["Brier_score"]) - EXPECTED[j][2][i]) < 1e-9, "Brier score")
        print(a["model"], "B minus A AUROC", round(float(b["AUROC"]) - float(a["AUROC"]), 4))
        path = FROZEN / "models" / (NAMES[i] + "_system_a.joblib")
        check(hashlib.sha256(path.read_bytes()).hexdigest() == DIGESTS[i], "Frozen model changed")
    for r in table("system_b_recalibration_performance"):
        if r["model"] == "LightGBM":
            pairs.append((r["strategy"], (float(r["Brier_score"]), float(r["log_loss"]))))
    pairs.insert(2, ("Cross-fitted prevalence", local))
    rounded = [(round(x, 6), round(y, 6)) for _, (x, y) in pairs]
    check(rounded == [(0.009739, 0.057995), (0.009670, 0.054843),
                      (0.009637, 0.054766), (0.009605, 0.053152), (0.009607, 0.053166)], "Comparison table")
    names = ("Constant risk from System A", "Original LightGBM",
             "System B rate, cross-fitted", "Intercept only", "Intercept and slope")
    readme = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    for idx, (name, (x, y)) in enumerate(zip(names, rounded)):
        fitted = "Yes" if idx >= 2 else "No"
        check(f"| {name} | {fitted} | {x:.6f} | {y:.6f} |" in readme, "Review README score table")
    print("Relative loss reductions vs local constant:",
          *(f"{1 - new / base:.2%}" for new, base in zip(pairs[3][1], local)))
    for label, (x, y) in pairs:
        print(f"{label:24} Brier {x:.6f}  log loss {y:.6f}")


def check_updates():
    """Recompute signed score differences from the full-precision aggregate table."""
    models = ("Ridge Logistic Regression", "Elastic-Net Logistic Regression", "LightGBM")
    strategies = ("Original", "Intercept only", "Intercept + slope")
    rows = table("system_b_recalibration_performance")
    scores = {(r["model"], r["strategy"]): r for r in rows}
    check(len(rows) == len(scores) == 9 and set(scores) == {
        (m, s) for m in models for s in strategies}, "Recalibration grid")
    fields = {"delta_Brier": "Brier_score", "delta_log_loss": "log_loss"}
    seen = set()
    changes = {}
    for r in table("system_b_slope_incremental_value"):
        m, metric = r["model"], r["metric"]
        check(m in models and metric in fields and (m, metric) not in seen, "Contrast grid")
        seen.add((m, metric))
        field = fields[metric]
        original, single, both = (float(scores[m, s][field]) for s in strategies)
        check(all(math.isfinite(v) and v >= 0 for v in (original, single, both))
              and max(both, single) < original, "Loss after recalibration")
        delta = both - single
        lo, hi = float(r["lower_95_ci"]), float(r["upper_95_ci"])
        check(math.isclose(delta, float(r["estimate"]), abs_tol=1e-12, rel_tol=0)
              and math.isfinite(lo) and math.isfinite(hi) and lo <= delta <= hi,
              "Inconsistent paired difference or interval")
        crosses = m == "LightGBM" or (m == models[1] and metric == "delta_log_loss")
        check((delta > 0 if m == "LightGBM" else delta < 0)
              and (lo < 0 < hi if crosses else hi < 0), "Review reported direction and interval")
        changes[m, metric] = delta
        print(m, metric, f"{delta:+.8f}", f"[{lo:+.8f}, {hi:+.8f}]")
    check(len(seen) == 6, "Missing paired comparison")
    manuscript = (ROOT / "docs" / "manuscript.md").read_text(encoding="utf-8").splitlines()
    for m, short in zip(models, ("Ridge", "Elastic Net", "LightGBM")):
        brier, loss = (f"{changes[m, metric]:+.8f}".replace("-", "−") for metric in fields)
        check(f"| {short} | {brier} | {loss} |" in manuscript, "Review manuscript differences")


def check_displays():
    # Textual safeguards only. Figures and free-form output still need human review.
    paths = sorted((ROOT / "notebooks").glob("*.ipynb"))
    check(len(paths) == 7, "Notebook count")
    for path in paths:
        for i, cell in enumerate(json.loads(path.read_bytes())["cells"]):
            loc = f"{path.name}, cell {i}"
            code = "".join(cell["source"])
            check("example.head(" not in code, "Individual history preview in " + loc)
            for out in cell.get("outputs", []):
                parts = [out.get("text", ""), out.get("traceback", [])]
                parts.extend(v for k, v in out.get("data", {}).items() if not k.startswith("image/"))
                check(not re.search(r"(?i)p[0-9]{6}(?![a-z0-9])", json.dumps(parts)),
                      "Check output in " + loc)
    print("Checked seven notebooks for displayed record codes.")


if __name__ == "__main__":
    compare()
    check_updates()
    check_displays()
