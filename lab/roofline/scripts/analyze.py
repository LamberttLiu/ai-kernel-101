"""Summarize completed runs and compare held-out timings with frozen references."""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean, median

from model import B, P, error_pct, estimate, forecast, predict, write_csv
from plan import CONTROLS, GROUPS, MIB, ROUND5, ROUND5_R, cases, repetitions, warmups

DATA = Path(__file__).resolve().parents[1] / "data"


def load(directory):
    rows = [
        json.loads(line) for line in (directory / "run.jsonl").read_text().splitlines()
    ]
    if not rows or rows[-1]["kind"] != "complete":
        raise ValueError(f"incomplete run: {directory}")
    run = rows[0]
    device = next(r for r in rows if r["kind"] == "device")
    configs = {}
    points = []
    for r in rows:
        if r["kind"] == "case" and r["case_id"] > 0:
            configs[r["case_id"]] = r
        elif r["kind"] == "timing":
            points.append({**configs[r["case_id"]], **r})
    if not points or len(points) != len(configs):
        raise ValueError("missing results")
    environment = (
        device,
        run["timer"],
        run["seed"],
        run["reps"],
        run["target"],
        run["cann"],
    )
    return run["date"], environment, points


def candidates(first, second):
    # Compare only the same ordered calibration sweep. Ignore E0 and all holdouts.
    for series in ("size", "repeat"):

        def sweep(points):
            return [
                p
                for p in points
                if p["series"] == series and p["purpose"] == "calibration"
            ]

        a, b = sweep(first), sweep(second)
        metric = "gb_s" if series == "size" else "gflop_s"
        axis = "rounds" if series == "repeat" else "n"
        for i in range(len(a) - 2):
            window = a[i : i + 3]
            if len({(p["op"], p.get("chains")) for p in window}) != 1:
                continue
            samples = [[p[metric] for p in run] for run in (window, b[i : i + 3])]
            if all(min(v) > 0 and max(v) - min(v) <= 0.05 * median(v) for v in samples):
                yield {
                    "kind": "candidate",
                    "series": series,
                    "op": a[i]["op"],
                    "chains": a[i].get("chains"),
                    "cases": [p["case_id"] for p in window],
                    "axis": axis,
                    "values": [p[axis] for p in window],
                    "metric": metric,
                    "run_medians": list(map(median, samples)),
                }


def deviations():
    with (DATA / "round4.csv").open(encoding="utf-8") as source:
        rows = [r for r in csv.DictReader(source) if r["op"] == "add"]
    for row in rows:
        size, rounds = int(row["input_mib"]), int(row["rounds"])
        n = size * MIB // 4
        terms = estimate(12 * n, n * rounds)
        memory, compute, model = terms["memory_us"], terms["compute_us"], terms["model_us"]
        actual = float(row["median_us"])
        error = error_pct(actual, model)
        scaled = scaled_error = ""
        if row["stage"] == "validate":
            if abs(error-float(row["error_pct"])) > 1e-5:
                raise ValueError("Frozen prediction disagrees with the validation record")
            # Post-hoc size check only. The original model never uses these times.
            baseline = [float(r["median_us"]) for r in rows if r["stage"] == "calibrate"
                        and r["rounds"] == row["rounds"] and int(r["input_mib"]) == 256]
            scaled = mean(baseline)*size/256
            scaled_error = error_pct(actual, scaled)
        metrics = (memory, compute, model, actual, actual-model, error, scaled, scaled_error)
        yield [row["stage"], row["run"], row["case_id"], size, rounds,
               *(round(v, 6) if v != "" else "" for v in metrics)]


def export_deviations(path):
    records = list(deviations())
    with path.open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow("stage run case_id input_mib rounds memory_us compute_us model_us "
                        "median_us delta_us error_pct scaled_us scaled_error_pct".split())
        writer.writerows(records)


def checked_sweep(directory, points, order):
    records = list(map(json.loads, (directory / "run.jsonl").read_text().splitlines()))
    plan = list(cases(ROUND5))
    if order == "desc":
        plan.reverse()
    predictions = [forecast(c) for c in plan]
    if records[0].get("stage") != ROUND5 or records[1] != dict(
            kind="forecast", order=order, predictions=predictions):
        raise ValueError(f"{directory}: unexpected sweep or frozen predictions")
    if len(points) != len(plan):
        raise ValueError("incomplete round5 sweep")
    reps = repetitions(ROUND5)
    result = {}
    for i, (case, point, pred) in enumerate(zip(plan, points, predictions), 1):
        if point["case_id"] != i or any(point.get(k) != v for k, v in case.describe().items()):
            raise ValueError(f"{directory}: configuration/order mismatch at case {i}")
        rows = [r for r in records if r.get("case_id") == i]
        groups = [r for r in rows if r["kind"] == "group"]
        checks = [r for r in rows if r["kind"] == "check"]
        if (len(checks) != GROUPS + 1 or checks[0]["launches"] != warmups(case)
                or any(c["max_abs"] != 0 for c in checks)
                or [g["group"] for g in groups] != list(range(GROUPS))
                or any(g["launches"] != reps for g in groups)):
            raise ValueError(f"{directory}: check or group mismatch at case {i}")
        times = [g["total_us"] / reps for g in groups]
        t = median(times)
        if (not all(math.isfinite(v) and v > 0 for v in times)
                or [min(times), t, max(times)] != [point[k] for k in ("min_us","median_us","max_us")]):
            raise ValueError(f"{directory}: invalid timing at case {i}")
        result[case.rounds] = dict(order=order, case_id=i, **pred,
            min_us=min(times), median_us=t, max_us=max(times),
            gb_s=pred["logical_bytes"] / (1000*t), gflop_s=pred["flops"] / (1000*t),
            delta_us=t-pred["model_us"], error_pct=error_pct(t, pred["model_us"]))
    return result


def paired(first, second):
    with (DATA / "round4.csv").open(encoding="utf-8") as f:
        history = [r for r in csv.DictReader(f) if r["stage"] == "validate"]
    rows = []
    for r in ROUND5_R:
        asc, desc = first[r], second[r]
        prior = [float(p["median_us"]) for p in history if int(p["rounds"]) == r]
        if len(prior) != (2 if r in CONTROLS else 0):
            raise ValueError(f"unexpected round4 control records for R={r}")
        drift = error_pct(desc["median_us"], asc["median_us"])
        for point in (asc, desc):
            rows.append(dict(**point, desc_vs_asc_pct=drift,
                vs_round4_pct=error_pct(point["median_us"], mean(prior)) if prior else ""))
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


def check_predictions():
    target = DATA / "round5-predictions.csv"
    predictions = [forecast(c) for c in cases(ROUND5)]
    with target.open(encoding="utf-8") as source:
        if list(csv.DictReader(source)) != [
            {k: str(v) for k, v in row.items()} for row in predictions
        ]:
            raise ValueError("prediction table differs from the frozen plan")
    print(f"{len(predictions)} predictions: {target}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("run", nargs="?", type=Path, help="completed run directory")
    mode.add_argument("--check-predictions", action="store_true", help="verify the published predictions")
    mode.add_argument("--deviation", action="store_true", help="recompute round 4 deviations")
    p.add_argument("--repeat", type=Path, help="independent run of the same sweep")
    p.add_argument("--csv", type=Path, help="new output for deviations or paired scans")
    p.add_argument("--frozen", action="store_true", help="use the recorded round 4 references")
    p.add_argument("--bandwidth", type=float, help="historical Copy GB/s")
    p.add_argument("--add", type=float, help="historical Add GFLOP/s")
    args = p.parse_args()
    custom = args.bandwidth is not None or args.add is not None
    if args.run is None:
        if args.repeat or custom or args.frozen:
            p.error("run options require a run directory")
        if args.check_predictions:
            if args.csv:
                p.error("--check-predictions is read-only")
            check_predictions()
        elif args.csv:
            export_deviations(args.csv)
        else:
            p.error("--deviation requires --csv with a new output path")
        return
    if args.frozen:
        if custom:
            p.error("--frozen cannot be combined with explicit references")
        args.bandwidth, args.add = B, P
    for value in (args.bandwidth, args.add):
        if value is not None and not (math.isfinite(value) and value > 0):
            p.error("references must be positive and finite")
    if not args.bandwidth and args.add:
        p.error("specify --bandwidth with a compute reference")
    date, env, points = load(args.run)
    with (args.run / "run.jsonl").open() as source:
        fifth = json.loads(next(source)).get("stage") == ROUND5
    if fifth and (not args.repeat or any((args.bandwidth, args.add))):
        p.error("round5 requires ascending run --repeat descending run and frozen references")
    if args.csv and not fifth:
        p.error("--csv is only supported for round5")
    if args.repeat:
        other_date, other_env, other = load(args.repeat)
        if (
            date == other_date
            or env != other_env
            or (args.run / "sha256.json").read_bytes()
            != (args.repeat / "sha256.json").read_bytes()
        ):
            p.error("expected independent runs in matching environments and builds")
        if fifth:
            try:
                rows = paired(checked_sweep(args.run, points, "asc"),
                              checked_sweep(args.repeat, other, "desc"))
            except ValueError as error:
                p.error(str(error))
            if args.csv:
                write_csv(args.csv, rows)
            for summary in summaries(rows):
                print(json.dumps(summary))
            for row in rows:
                print(json.dumps(dict(kind="measurement", **row)))
            return
        for a, b in zip(points, other):
            if any(
                a.get(k) != b.get(k)
                for k in (
                    "case_id",
                    "series",
                    "op",
                    "n",
                    "workers",
                    "tile",
                    "buffers",
                    "slots",
                    "rounds",
                    "chains",
                )
            ):
                p.error("sweep mismatch")
        if len(points) != len(other):
            p.error("sweep length mismatch")
        for row in candidates(points, other):
            print(json.dumps(row))
    for point in points:
        if point["purpose"] == "validation" and args.bandwidth:
            point.update(
                bandwidth_gb_s=args.bandwidth,
                peak_gflop_s=args.add,
                **predict(point, args.bandwidth, args.add),
            )
        print(json.dumps(point))


if __name__ == "__main__":
    main()
