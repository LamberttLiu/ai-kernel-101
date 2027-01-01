"""Summarize completed runs and compare held-out timings with frozen references."""

import argparse
import json
import math
from pathlib import Path
from statistics import median

from plan import ROUND5
from round5 import checked_sweep, paired, summaries, write_csv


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
    for series in ("size", "repeat", "matrix"):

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


def predict(point, bandwidth, peak):
    memory_us = point["logical_bytes"] / (bandwidth * 1000)
    if peak is None:
        return {"memory_us": memory_us}
    model_us = max(memory_us, point["flops"] / (peak * 1000))
    return {
        "memory_us": memory_us,
        "ridge": peak / bandwidth,
        "model_us": model_us,
        "model_gflop_s": point["flops"] / model_us / 1000,
        "relative_error": (point["median_us"] - model_us) / model_us,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("--repeat", type=Path, help="independent run of the same sweep")
    p.add_argument("--bandwidth", type=float, help="frozen Copy GB/s")
    p.add_argument("--add", type=float, help="frozen Add GFLOP/s")
    p.add_argument("--gemm", type=float, help="frozen GEMM GFLOP/s")
    p.add_argument("--csv", type=Path, help="new CSV for paired round5 results")
    args = p.parse_args()
    for value in (args.bandwidth, args.add, args.gemm):
        if value is not None and not (math.isfinite(value) and value > 0):
            p.error("references must be positive and finite")
    if not args.bandwidth and (args.add or args.gemm):
        p.error("specify --bandwidth with a compute reference")
    date, env, points = load(args.run)
    with (args.run / "run.jsonl").open() as source:
        fifth = json.loads(next(source)).get("stage") == ROUND5
    if fifth and (not args.repeat or any((args.bandwidth, args.add, args.gemm))):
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
            peak = {"add": args.add, "gemm": args.gemm}.get(point["op"])
            point.update(
                bandwidth_gb_s=args.bandwidth,
                peak_gflop_s=peak,
                **predict(point, args.bandwidth, peak),
            )
        print(json.dumps(point))


if __name__ == "__main__":
    main()
