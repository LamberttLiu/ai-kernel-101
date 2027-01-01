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

from plan import E1_SERIES, ROUND5, STAGES, Case, cases
from round5 import forecast, write_csv

ROOT = Path(__file__).resolve().parents[1]


def measure(device, case, seed, reps, record, probe=False):
    with device.prepare(case, seed, probe) as (launch, verify, details):
        record("setup", **details)
        # Use equal warmups for fixed/rotating pairs on the 168 MiB L2 device.
        warmup = case.slots if probe else max(24 if case.series == "rotation" else 20, case.slots)
        for i in range(warmup):
            launch(i)
        # Each successful post-check also serves as the next group's pre-check.
        record("check", launches=warmup, max_abs=verify())
        if probe:
            return
        means = []
        count = max(reps, case.slots)
        for group in range(5):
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
    for pos, c in enumerate(plan, 1):
        i = args.case or pos
        key = c.op, c.chains, c.tile, c.buffers, c.rounds
        if key not in passed:
            if c.op == "gemm":
                small = Case("probe", "gemm", 128)
            else:
                small = replace(c, series="probe", n=104 if c.chains == 1 else 96,
                                slots=1)
            emit("case", case_id=-i, **small.describe())
            measure(device, small, args.seed, args.reps,
                    lambda kind, **data: emit(kind, case_id=-i, **data), probe=True)
            passed.add(key)
        emit("case", case_id=i, **c.describe())
        print(f"[{pos}/{len(plan)}] {c}", flush=True)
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
    p.add_argument("--device", type=int, default=0)
    p.add_argument("--workers", type=int, help="default: platform AIV count")
    p.add_argument("--l2-bytes", type=int, help="verified capacity, enables E1 rotation")
    p.add_argument("--series", choices=E1_SERIES, help="run one E1 sweep, numbering from 1")
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--reps", type=int, default=50)
    p.add_argument("--reason", help="reason for changing --reps")
    p.add_argument("--output", type=Path, help="new directory for this run")
    p.add_argument("--case", type=int, help="measure just this 1-based dry-run case")
    args = p.parse_args()
    fifth = args.stage == ROUND5
    if fifth:
        if not args.order or args.case is not None:
            p.error("round5 requires --order asc or desc and a complete sweep")
        if (args.workers not in (None, 40) or args.device != 0 or args.reps != 50
                or args.seed != 2026):
            p.error("round5 fixes device 0, 40 workers, seed 2026 and 50 launches")
        args.workers = 40
    elif args.order:
        p.error("--order is only supported for round5-validate")
    if (args.device < 0 or args.seed < 0 or args.reps < 1 or
            (args.workers is not None and not 1 <= args.workers <= 1024) or
            (args.l2_bytes is not None and args.l2_bytes <= 0)):
        p.error("invalid device, seed, reps, workers or L2 capacity")
    if args.reps != 50 and not args.reason:
        p.error("record the adjustment with --reason")
    if args.series and args.stage != "E1":
        p.error("--series is only supported for E1")
    if args.series == "rotation" and not args.l2_bytes:
        p.error("rotation requires verified --l2-bytes")
    if args.stage in ("E1", "all") and not args.series and not args.l2_bytes:
        print("E1 rotation skipped without verified --l2-bytes", file=sys.stderr)

    def selected(workers):
        plan = [c for c in cases(args.stage, workers, args.l2_bytes or 0)
                if args.series is None or args.series == c.series]
        if args.order == "desc":
            plan.reverse()
        if args.case is not None:
            if not 1 <= args.case <= len(plan):
                raise ValueError(f"--case must be in [1, {len(plan)}]")
            plan = [plan[args.case-1]]
        return plan

    if fifth:
        predictions = [forecast(c) for c in selected(40)]
    if args.dry_run:
        if args.workers is None:
            p.error("specify hypothetical --workers for --dry-run")
        for i, c in enumerate(selected(args.workers), 1):
            row = {"case_id": args.case or i, **c.describe()}
            if fifth:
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
             timer="npu_stream_event", seed=args.seed, reps=args.reps, reason=args.reason,
             series=args.series, verified_l2_bytes=args.l2_bytes, hbm_bytes=None)
        try:
            if fifth:
                write_csv(directory / "predictions.csv", predictions)
                emit("forecast", order=args.order, predictions=predictions)
            library = capture(directory)
            from npu import Device
            device = Device(args.device, library)
            workers = args.workers or device.info["aiv"]
            emit("device", **device.info, workers=workers)
            if not 1 <= workers <= device.info["aiv"]:
                raise ValueError("workers must fit the visible AIV count")
            if args.l2_bytes and args.l2_bytes != device.info["platform_l2_bytes"]:
                raise ValueError("specified L2 capacity differs from platform query")
            if fifth:
                if (device.info["soc"] != "Ascend910_9362" or device.info["aiv"] != 40
                        or device.info["platform_l2_bytes"] != 168 * 2**20):
                    raise ValueError("round5 platform differs from round4")
                holdouts = selected(workers)
            else:
                validation = "round4-validate" if args.stage.startswith("round4-") else "E4"
                holdouts = cases(validation, workers)
            emit("holdouts", cases=[c.describe() for c in holdouts])
            execute(device, selected(workers), args, emit)
        except Exception as error:
            emit("failure", reason=repr(error))
            raise
        emit("complete")


if __name__ == "__main__":
    main()
