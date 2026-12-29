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


def compare():
    b = {r["metric"]: float(r["value"]) for r in table("system_b_cohort_summary")}
    check((b["eligible_patients"], b["positive_events"]) == EXPECTED[1][:2], "System B cohort")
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
    rounded = [(round(x, 6), round(y, 6)) for _, (x, y) in pairs]
    check(rounded == [(0.009739, 0.057995), (0.009670, 0.054843),
                      (0.009605, 0.053152), (0.009607, 0.053166)], "Comparison table")
    for label, (x, y) in pairs:
        print(f"{label:24} Brier {x:.6f}  log loss {y:.6f}")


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
    check_displays()
