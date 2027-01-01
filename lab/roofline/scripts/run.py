"""Plan or run Roofline measurements. Device dependencies load only for real runs."""
import argparse
import hashlib
import json
import math
import os
import platform
import shlex
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from statistics import median

from plan import GROUPS, L2_BYTES, ROUND5, STAGES, WORKERS, cases, repetitions, warmups
from model import forecast, write_csv

ROOT = Path(__file__).resolve().parents[1]


def measure(device, case, seed, reps, record, probe=False):
    with device.prepare(case, seed, probe) as (launch, verify, details):
        record("setup", **details)
        # Use equal warmups for fixed/rotating pairs on the 168 MiB L2 device.
        warmup = case.slots if probe else warmups(case)
        for i in range(warmup):
            launch(i)
        # Each successful post-check also serves as the next group's pre-check.
        record("check", launches=warmup, max_abs=verify())
        if probe:
            return
        means = []
        count = max(reps, case.slots)
        for group in range(GROUPS):
            elapsed = device.time_us(launch, count)
            if not math.isfinite(elapsed) or elapsed <= 0:
                raise ArithmeticError(f"invalid group time {elapsed} us")
            means.append(elapsed / count)
            record("group", group=group, launches=count, total_us=elapsed, mean_us=means[-1])
            record("check", group=group, max_abs=verify())
        desc = case.describe()
        us = median(means)
        record("timing", min_us=min(means), median_us=us, max_us=max(means),
               gb_s=desc["logical_bytes"]/us/1000, gflop_s=desc["flops"]/us/1000,
               intensity=desc["flops"]/desc["logical_bytes"])


def execute(device, plan, args, emit):
    passed = set()
    for i, c in enumerate(plan, 1):
        key = c.op, c.chains, c.tile, c.buffers, c.rounds
        if key not in passed:
            small = replace(c, series="probe", n=104, slots=1)
            emit("case", case_id=-i, **small.describe())
            measure(device, small, args.seed, args.reps,
                    lambda kind, **data: emit(kind, case_id=-i, **data), probe=True)
            passed.add(key)
        emit("case", case_id=i, **c.describe())
        print(f"[{i}/{len(plan)}] {c}", flush=True)
        measure(device, c, args.seed, args.reps,
                lambda kind, **data: emit(kind, case_id=i, **data))


def capture(directory):
    with (directory / "environment.txt").open("x") as log:
        for cmd in ("npu-smi info", "which bisheng", "bisheng --version", "msprof --help",
                    "cmake --version", "git rev-parse HEAD", "git status --short -- ."):
            print("$", cmd, file=log, flush=True)
            try:
                result = subprocess.run(shlex.split(cmd), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                print("exit", result.returncode, file=log)
            except OSError as error:
                print(error, file=log)
    with (directory / "build.log").open("x") as log:
        for cmd in ("cmake -S src -B build -DCMAKE_BUILD_TYPE=Release", "cmake --build build --verbose"):
            print("$", cmd, file=log, flush=True)
            subprocess.run(shlex.split(cmd), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
    lib = ROOT / "build/libroofline.so"
    files = [*ROOT.glob("src/*"), *ROOT.glob("scripts/*.py"), lib]
    hashes = {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest()
              for f in files if f.is_file()}
    (directory / "sha256.json").write_text(json.dumps(hashes, indent=2, sort_keys=True))
    return lib


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=STAGES)
    p.add_argument("--dry-run", action="store_true", help="print the plan without importing torch")
    p.add_argument("--order", choices=("asc", "desc"), help="round5 sweep direction")
    p.add_argument("--device", type=int, choices=(0,), default=0)
    p.add_argument("--workers", type=int, choices=(WORKERS,), default=WORKERS,
                   help="AIV budget for the recorded sweeps")
    p.add_argument("--seed", type=int, choices=(2026,), default=2026)
    p.add_argument("--output", type=Path, help="new directory for this run")
    args = p.parse_args()
    if (args.stage == ROUND5) != bool(args.order):
        p.error("--order asc or desc is required only for round5-validate")
    args.reps = repetitions(args.stage)
    plan = list(cases(args.stage, args.workers))
    if args.order == "desc":
        plan.reverse()
    predictions = [forecast(c) for c in plan] if args.order else []
    if args.dry_run:
        for i, c in enumerate(plan, 1):
            row = {"case_id": i, **c.describe()}
            if predictions:
                row.update(order=args.order, **predictions[i-1])
            print(json.dumps(row))
        return

    now = datetime.now().astimezone()
    directory = args.output or ROOT / "results" / now.date().isoformat() / now.strftime("%H%M%S-%f")
    directory.mkdir(parents=True, exist_ok=False)
    print(directory.resolve(), flush=True)
    with (directory / "run.jsonl").open("x", buffering=1) as out:
        def emit(kind, **fields):
            print(json.dumps({"kind": kind, **fields}, allow_nan=False), file=out)

        emit("run", date=now.isoformat(), command=shlex.join([sys.executable, *sys.argv]),
             cwd=os.getcwd(), host=platform.platform(), python=platform.python_version(),
             cann=os.getenv("ASCEND_HOME_PATH"), target="dav-2201", stage=args.stage,
             timer="npu_stream_event", seed=args.seed, reps=args.reps,
             reason="full-rotation-cycles" if args.reps == 84 else None,
             series=plan[0].series if args.stage.startswith(("round2-", "round3-")) else None,
             verified_l2_bytes=L2_BYTES, hbm_bytes=None)
        try:
            if predictions:
                write_csv(directory / "predictions.csv", predictions)
                emit("forecast", order=args.order, predictions=predictions)
            library = capture(directory)
            from npu import Device
            device = Device(args.device, library)
            emit("device", **device.info, workers=args.workers)
            if (device.info["soc"] != "Ascend910_9362" or device.info["aiv"] != WORKERS
                    or device.info["platform_l2_bytes"] != L2_BYTES):
                raise ValueError("device resources differ from the recorded experiment")
            holdouts = (cases("round4-validate") if args.stage.startswith("round4-")
                        else [c for c in plan if c.series == "holdout"])
            emit("holdouts", cases=[c.describe() for c in holdouts])
            execute(device, plan, args, emit)
        except Exception as error:
            emit("failure", reason=repr(error))
            raise
        emit("complete")


if __name__ == "__main__":
    main()
