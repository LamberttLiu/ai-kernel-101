"""Reproduce the signed timing residuals from the public fourth-round CSV."""
import csv
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
# Recorded before the holdouts ran. Do not refit on validation measurements.
B = 975.3445802759975  # GB/s
P = 1211.1786049178186  # GFLOP/s


def analyze():
    with (HERE / "round4.csv").open(encoding="utf-8") as source:
        rows = [r for r in csv.DictReader(source) if r["op"] == "add"]
    for row in rows:
        size, rounds = int(row["input_mib"]), int(row["rounds"])
        n = size * 2**20 // 4
        memory = 12*n / (1000*B)
        compute = n*rounds / (1000*P)
        model = max(memory, compute)
        actual = float(row["median_us"])
        error = 100*(actual/model-1)
        scaled = scaled_error = ""
        if row["stage"] == "validate":
            if abs(error-float(row["error_pct"])) > 1e-5:
                raise ValueError("Frozen prediction disagrees with the validation record")
            # Post-hoc size check only. The original model never uses these times.
            baseline = [float(r["median_us"]) for r in rows if r["stage"] == "calibrate"
                        and r["rounds"] == row["rounds"] and int(r["input_mib"]) == 256]
            scaled = mean(baseline)*size/256
            scaled_error = 100*(actual/scaled-1)
        metrics = (memory, compute, model, actual, actual-model, error, scaled, scaled_error)
        yield [row["stage"], row["run"], row["case_id"], size, rounds,
               *(round(v, 6) if v != "" else "" for v in metrics)]


if __name__ == "__main__":
    records = list(analyze())
    with (HERE / "deviation.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow("stage run case_id input_mib rounds memory_us compute_us model_us "
                        "median_us delta_us error_pct scaled_us scaled_error_pct".split())
        writer.writerows(records)
