"""Empirical FP32 Add Roofline. Times are in microseconds, rates in decimal G/s."""
import csv

from plan import CONTROLS, MIB

# Frozen before round 4 validation. Never fit these on the holdouts.
B = 975.3445802759975  # GB/s
P = 1211.1786049178186  # GFLOP/s


def estimate(logical_bytes, flops, bandwidth=B, peak=P):
    memory = logical_bytes / (1000 * bandwidth)
    if peak is None:
        return {"memory_us": memory}
    compute = flops / (1000 * peak)
    model = max(memory, compute)
    return dict(memory_us=memory, compute_us=compute, model_us=model,
                serial_us=memory + compute, model_gflop_s=flops / (1000 * model),
                dominant="memory" if memory > compute else "compute")


def error_pct(measured, predicted):
    return 100 * (measured / predicted - 1)


def forecast(case):
    """Fields and ordering of the frozen prediction table."""
    d = case.describe()
    return dict(rounds=case.rounds, role="control" if case.rounds in CONTROLS else "new",
                input_mib=case.n * 4 // MIB, intensity=d["flops"] / d["logical_bytes"],
                logical_bytes=d["logical_bytes"], flops=d["flops"],
                bandwidth_gb_s=B, peak_gflop_s=P,
                **estimate(d["logical_bytes"], d["flops"]))


def predict(point, bandwidth=B, peak=P):
    """Preserve the original JSONL units and arithmetic for holdout reports."""
    times = estimate(point["logical_bytes"], point["flops"], bandwidth, peak)
    if peak is None:
        return times
    # The archived JSONL uses successive divisions and a fractional delta.
    # CSV tables use a single denominator and percent error (different rounding).
    model = times["model_us"]
    return {
        "memory_us": times["memory_us"],
        "ridge": peak / bandwidth,
        "model_us": model,
        "model_gflop_s": point["flops"] / model / 1000,
        "relative_error": (point["median_us"] - model) / model,
    }


def write_csv(path, rows):
    """Create a prediction or paired measurement table without replacing a run."""
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
