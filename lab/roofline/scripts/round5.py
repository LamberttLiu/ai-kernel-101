"""Round 5: immutable predictions and paired analysis. No device dependencies."""
import csv
import json
import math
from pathlib import Path
from statistics import mean, median

from plan import ROUND5, ROUND5_R, cases

# Exact values recorded before round 4 validation (report/analyze_deviation.py).
B = 975.3445802759975
P = 1211.1786049178186
CONTROLS = (1, 64)


def forecast(case):
    d = case.describe()
    memory = d["logical_bytes"] / (1000 * B)
    compute = d["flops"] / (1000 * P)
    model = max(memory, compute)
    return dict(rounds=case.rounds, role="control" if case.rounds in CONTROLS else "new",
                input_mib=384, intensity=case.rounds / 12, logical_bytes=d["logical_bytes"],
                flops=d["flops"], bandwidth_gb_s=B, peak_gflop_s=P,
                memory_us=memory, compute_us=compute, model_us=model,
                serial_us=memory + compute, model_gflop_s=d["flops"] / (1000 * model),
                dominant="memory" if memory > compute else "compute")


def write_csv(path, rows):
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def checked_sweep(directory, points, order):
    records = list(map(json.loads, (directory / "run.jsonl").read_text().splitlines()))
    plan = list(cases(ROUND5, 40))
    if order == "desc":
        plan.reverse()
    predictions = [forecast(c) for c in plan]
    if records[0].get("stage") != ROUND5 or records[1] != dict(
            kind="forecast", order=order, predictions=predictions):
        raise ValueError(f"{directory}: unexpected sweep or frozen predictions")
    if len(points) != len(plan):
        raise ValueError("incomplete round5 sweep")
    result = {}
    for i, (case, point, pred) in enumerate(zip(plan, points, predictions), 1):
        if point["case_id"] != i or any(point.get(k) != v for k, v in case.describe().items()):
            raise ValueError(f"{directory}: configuration/order mismatch at case {i}")
        rows = [r for r in records if r.get("case_id") == i]
        groups = [r for r in rows if r["kind"] == "group"]
        checks = [r for r in rows if r["kind"] == "check"]
        if (len(checks) != 6 or checks[0]["launches"] != 20
                or any(c["max_abs"] != 0 for c in checks)
                or [g["group"] for g in groups] != list(range(5))
                or any(g["launches"] != 50 for g in groups)):
            raise ValueError(f"{directory}: check or group mismatch at case {i}")
        times = [g["total_us"] / 50 for g in groups]
        t = median(times)
        if (not all(math.isfinite(v) and v > 0 for v in times)
                or [min(times), t, max(times)] != [point[k] for k in ("min_us","median_us","max_us")]):
            raise ValueError(f"{directory}: invalid timing at case {i}")
        result[case.rounds] = dict(order=order, case_id=i, **pred,
            min_us=min(times), median_us=t, max_us=max(times),
            gb_s=pred["logical_bytes"] / (1000*t), gflop_s=pred["flops"] / (1000*t),
            delta_us=t-pred["model_us"], error_pct=100*(t/pred["model_us"]-1))
    return result


def paired(first, second):
    with (Path(__file__).resolve().parents[1] / "report/round4.csv").open(encoding="utf-8") as f:
        history = [r for r in csv.DictReader(f) if r["stage"] == "validate"]
    rows = []
    for r in ROUND5_R:
        asc, desc = first[r], second[r]
        prior = [float(p["median_us"]) for p in history if int(p["rounds"]) == r]
        if len(prior) != (2 if r in CONTROLS else 0):
            raise ValueError(f"unexpected round4 control records for R={r}")
        drift = 100*(desc["median_us"]/asc["median_us"]-1)
        for point in (asc, desc):
            rows.append(dict(**point, desc_vs_asc_pct=drift,
                vs_round4_pct=100*(point["median_us"]/mean(prior)-1) if prior else ""))
    return rows


def summaries(rows):
    for order in ("asc", "desc"):
        sweep = [p for p in rows if p["order"] == order]
        new = [p for p in sweep if p["role"] == "new"]
        for scope, subset in (("new", new), ("all", sweep)):
            peak = max(subset, key=lambda p: abs(p["error_pct"]))
            yield dict(kind="peak", order=order, scope=scope, rounds=peak["rounds"],
                       error_pct=peak["error_pct"], abs_error_pct=abs(peak["error_pct"]))
        errors = {p["rounds"]: p["error_pct"] for p in sweep}
        yield dict(kind="transition", order=order,
                   error_pct={r: errors[r] for r in (8, 14, 15, 16, 32)},
                   local_rise=errors[16] > max(errors[8], errors[32], 0),
                   controls_vs_round4_pct={p["rounds"]: p["vs_round4_pct"]
                                           for p in sweep if p["role"] == "control"})


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "report/round5-predictions.csv"
    predictions = [forecast(c) for c in cases(ROUND5, 40)]
    if target.exists():
        with target.open(encoding="utf-8") as source:
            if list(csv.DictReader(source)) != [
                {k: str(v) for k, v in row.items()} for row in predictions
            ]:
                raise ValueError("round5 prediction table differs from the frozen plan")
    else:
        write_csv(target, predictions)
    print(f"{len(predictions)} predictions: {target}")
