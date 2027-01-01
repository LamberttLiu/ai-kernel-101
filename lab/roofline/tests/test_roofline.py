"""Host-only checks. Synthetic times below never enter the NPU result directory."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from itertools import cycle
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from analyze import candidates, checked_sweep, load, paired, summaries
from checks import check, vector_data
from plan import MIB, ROUND5, ROUND5_R, STAGES, Case, cases, repetitions
from model import B, P, forecast, predict
from run import execute, measure


class PlanTests(unittest.TestCase):
    def test_round4(self):
        calibration = list(cases("round4-calibrate", 40))
        validation = list(cases("round4-validate", 40))
        self.assertEqual(
            [(c.op, c.n * 4 // MIB, c.rounds) for c in calibration],
            [("copy", n, 1) for n in (256, 512, 768)]
            + [("add", 256, r) for r in (1, 8, 16, 32, 64, 128, 256, 512)],
        )
        self.assertEqual(
            validation,
            [Case("holdout", "add", 384 * MIB // 4, 40, rounds=r) for r in (1, 64)],
        )
        for c in calibration + validation:
            self.assertEqual(
                (c.workers, c.tile, c.buffers, c.slots, c.chains), (40, 2048, 1, 1, 1)
            )
            self.assertEqual(
                c.describe()["purpose"],
                "validation" if c in validation else "calibration",
            )

    def test_extended_copy(self):
        output = subprocess.check_output(
            [sys.executable, "scripts/run.py", "round4-copy-extended",
             "--workers", "40", "--dry-run"], cwd=ROOT
        )
        points = list(map(json.loads, output.splitlines()))
        self.assertEqual(
            [(p["op"], p["n"], p["workers"]) for p in points],
            [("copy", size * MIB // 4, 40) for size in range(256, 1537, 256)],
        )

    def test_rotation_pairs_9362(self):
        sweep = [c for c in cases("round2-rotation", 40, 168 * MIB) if c.series == "rotation"]
        self.assertEqual([c.slots for c in sweep[1::2]], [21, 6, 2, 14, 4, 2, 14, 4, 2])
        for c in sweep:
            self.assertEqual(84 % c.slots, 0)

    def test_rotation_pairs_192_mib(self):
        sweep = [c for c in cases("round2-rotation", 40, 192 * MIB) if c.series == "rotation"]
        self.assertEqual(len(sweep), 18)
        self.assertEqual([c.slots for c in sweep[1::2]], [24, 6, 2, 16, 4, 2, 16, 4, 2])
        for fixed, rotating in zip(sweep[::2], sweep[1::2]):
            self.assertEqual(fixed, replace(rotating, slots=1))
            self.assertGreaterEqual(rotating.describe()["working_bytes"], 4 * 192 * MIB)
            self.assertEqual(96 % rotating.slots, 0)

    def test_sweep(self):
        expected = {
            "round1-timing": 1, "round1-smoke": 9,
            "round2-rotation": 18, "round2-size": 18,
            "round3-workers": 21, "round3-buffers": 6,
            "round4-calibrate": 11, "round4-copy-extended": 6,
            "round4-validate": 2, "round5-validate": 13,
        }
        self.assertEqual(tuple(expected), STAGES)
        for stage, count in expected.items():
            self.assertEqual(len(list(cases(stage))), count)
            self.assertEqual(repetitions(stage), 84 if stage.startswith("round2-") else 50)
        for c in (case for stage in STAGES for case in cases(stage)):
            d = c.describe()
            self.assertEqual(d["active"] + d["idle"], c.workers)
            self.assertEqual(sum(d["tiles_per_worker"]), (c.n + c.tile - 1) // c.tile)
            self.assertEqual(d["working_bytes"], c.slots * d["logical_bytes"])
            if c.slots > 1:
                self.assertGreaterEqual(d["working_bytes"], 4 * 168 * MIB)
            if d["purpose"] == "calibration" and c.op in ("add", "triad"):
                self.assertNotIn(c.n, [104, 96 * MIB // 4, 384 * MIB // 4])

    def test_worker_and_buffer_order(self):
        self.assertEqual([c.workers for c in cases("round3-workers")],
                         [1, 2, 4, 8, 16, 20, 40] * 3)
        self.assertEqual([c.buffers for c in cases("round3-buffers")], [1, 2] * 3)

    def test_unmeasured_plans_rejected(self):
        for stage in ("all", "E3", "round3-tile"):
            with self.assertRaises(ValueError):
                list(cases(stage))
        for op in ("affine", "gemm"):
            with self.assertRaises(ValueError):
                Case("probe", op, 104, 40).describe()

    def test_tail_and_counts(self):
        tail = Case("holdout", "add", 104, 40).describe()
        self.assertEqual(
            (tail["active"], tail["idle"], tail["logical_bytes"]), (1, 39, 1248)
        )
        for kwargs in ({"n": 103}, {"n": 104, "chains": 4}, {"n": 128, "tile": 17}):
            with self.assertRaises(ValueError):
                Case("repeat", "add", workers=4, **kwargs).describe()
        for op, r, f, q in (
            ("copy", 1, 0, 8),
            ("triad", 1, 2, 12),
            ("add", 512, 512, 12),
        ):
            d = Case("probe", op, 256, 4, rounds=r).describe()
            self.assertEqual((d["flops"], d["logical_bytes"]), (f * 256, q * 256))


class ReferenceTests(unittest.TestCase):
    def test_exact_and_finite(self):
        x, y, expected = vector_data(Case("repeat", "add", 104, 40, rounds=512), 2026)
        actual = x.copy()
        for _ in range(512):
            actual += y
        self.assertEqual(check(actual, expected), 0)
        actual[0] = -0.0
        with self.assertRaises(ArithmeticError):
            check(actual, expected)
        actual[0] = np.inf
        with self.assertRaises(ArithmeticError):
            check(actual, actual)

    def test_copy_and_triad(self):
        for op in ("copy", "triad"):
            x, y, expected = vector_data(Case("probe", op, 104, 40), 2026)
            actual = x.copy() if op == "copy" else x + y / 2
            self.assertEqual(check(actual, expected), 0)
            actual[0] += 1
            with self.assertRaises(ArithmeticError):
                check(actual, expected)


class AnalysisTests(unittest.TestCase):
    def test_recompute_public_tables(self):
        cli = [sys.executable, str(ROOT / "scripts/analyze.py")]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "deviation.csv"
            subprocess.run([*cli, "--check-predictions"], cwd=temp, check=True, capture_output=True)
            subprocess.run([*cli, "--deviation", "--csv", path], cwd=temp, check=True)
            self.assertEqual(path.read_bytes(), (ROOT / "data/round4-deviation.csv").read_bytes())

    def test_controls_share_frozen_model(self):
        for case in cases("round4-validate"):
            expected = forecast(case)
            self.assertEqual(expected["role"], "control")
            actual = predict(dict(case.describe(), median_us=expected["model_us"]))
            self.assertEqual(actual["relative_error"], 0)
            self.assertEqual(actual["model_us"], expected["model_us"])


class FakeDevice:
    def __init__(self, fail=False):
        self.calls = []
        self.durations = iter([500, 100, 400, 300, 200])
        self.fail = fail

    @contextmanager
    def prepare(self, case, seed, probe):
        def verify():
            if self.fail and len(self.calls) > 20:
                raise ArithmeticError("bad output")
            return 0

        yield self.calls.append, verify, {}

    def time_us(self, launch, count):
        for i in range(count):
            launch(i)
        return next(self.durations)


class MeasurementTests(unittest.TestCase):
    def test_group_summary_and_round_trip(self):
        rows = [
            {
                "kind": "run",
                "date": "test",
                "seed": 1,
                "reps": 50,
                "timer": "fake",
                "target": "",
                "cann": "",
            },
            {"kind": "device"},
        ]
        device = FakeDevice()
        execute(
            device,
            [Case("holdout", "add", 104, 40)],
            SimpleNamespace(seed=1, reps=50),
            lambda kind, **kw: rows.append({"kind": kind, **kw}),
        )
        self.assertEqual(len(device.calls), 1 + 20 + 250)
        self.assertEqual(sum(r["kind"] == "check" for r in rows), 7)
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "run.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
            with self.assertRaises(ValueError):
                load(path.parent)
            with path.open("a") as out:
                print(json.dumps({"kind": "complete"}), file=out)
            _, _, points = load(path.parent)
        (point,) = points
        self.assertEqual(
            [point[k] for k in ("case_id", "min_us", "median_us", "max_us")],
            [1, 2, 6, 10],
        )
        self.assertAlmostEqual(point["gb_s"], 1248 / 6000)
        self.assertAlmostEqual(point["gflop_s"], 104 / 6000)

    def test_full_measurement_schedule(self):
        counts = Counter()

        def record(kind, **fields):
            counts[kind] += 1
            if kind == "group":
                self.assertEqual(fields["launches"], args.reps)
            if kind == "check" and fields.get("launches", 1) > 1:
                self.assertEqual(fields["launches"], 24 if stage == "round2-rotation" else 20)

        with redirect_stdout(StringIO()):
            for stage in STAGES:
                args = SimpleNamespace(seed=2026, reps=repetitions(stage))
                for repeat in range(2):
                    device = FakeDevice()
                    device.durations = cycle([500, 100, 400, 300, 200])
                    plan = list(cases(stage))
                    if stage == ROUND5 and repeat:
                        plan.reverse()
                    execute(device, plan, args, record)
        self.assertEqual(counts["timing"], 210)
        self.assertEqual(counts["group"], 1050)
        self.assertEqual(counts["check"], 1352)

    def test_bad_output_excluded(self):
        kinds = []
        with self.assertRaises(ArithmeticError):
            measure(
                FakeDevice(True),
                Case("size", "copy", 128, 2),
                1,
                50,
                lambda kind, **kw: kinds.append(kind),
            )
        self.assertIn("group", kinds)
        self.assertNotIn("timing", kinds)

    def test_plateau(self):
        points = [
            {
                "series": "size",
                "op": "copy",
                "case_id": i,
                "n": 2**i,
                "gb_s": v,
                "purpose": "calibration",
            }
            for i, v in enumerate([99, 100, 104])
        ]
        self.assertEqual(len(list(candidates(points, points))), 1)
        self.assertFalse(
            list(candidates(points, points[:2] + [{**points[-1], "gb_s": 105}]))
        )
        self.assertFalse(list(candidates(points[:2], points[:2])))

    def test_prediction(self):
        point = {"logical_bytes": 12000, "flops": 1000, "median_us": 8}
        self.assertEqual(predict(point, 2, None), {"memory_us": 6})
        self.assertAlmostEqual(predict(point, 2, 1)["relative_error"], 1 / 3)
        self.assertEqual(predict(point, 2, 0.1)["model_us"], 10)


def synthetic_sweep(directory, order):
    directory.mkdir()
    plan = list(cases(ROUND5, 40))
    if order == "desc":
        plan.reverse()
    rows = [dict(kind="run", stage=ROUND5, date=order, timer="synthetic", seed=2026,
                 reps=50, target="test", cann="test"),
            dict(kind="forecast", order=order, predictions=list(map(forecast, plan))),
            dict(kind="device", index=0)]
    for i, case in enumerate(plan, 1):
        def add(kind, **data):
            rows.append(dict(kind=kind, case_id=i, **data))
        add("case", **case.describe())
        add("check", launches=20, max_abs=0)
        factor = {1: .9, 16: 1.3, 64: 1.5}.get(case.rounds, 1.05)
        us = round(forecast(case)["model_us"] * factor) + (order == "desc")
        for group in range(5):
            add("group", group=group, total_us=50*us, launches=50)
            add("check", group=group, max_abs=0)
        add("timing", min_us=us, median_us=us, max_us=us)
    rows.append(dict(kind="complete"))
    (directory / "run.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
    (directory / "sha256.json").write_text('{"fixture":"round5"}')


class SweepValidationTests(unittest.TestCase):
    def test_preview(self):
        for order in ("asc", "desc"):
            output = subprocess.check_output([sys.executable, str(ROOT/"scripts/run.py"),
                                              ROUND5, "--dry-run", "--order", order])
            points = list(map(json.loads, output.splitlines()))
            self.assertEqual([p["rounds"] for p in points],
                             sorted(ROUND5_R, reverse=order=="desc"))
            self.assertEqual(sum(p["role"]=="new" for p in points), 11)
            for p in points:
                self.assertEqual((p["purpose"],p["n"],p["workers"],p["tile"],p["buffers"],
                                  p["slots"],p["chains"]), ("validation",100663296,40,2048,1,1,1))
                self.assertEqual(p["dominant"], "memory" if p["rounds"]<=14 else "compute")
                self.assertAlmostEqual(p["model_gflop_s"],min(B*p["intensity"],P))
                self.assertAlmostEqual(p["serial_us"],p["memory_us"]+p["compute_us"])
        self.assertEqual((B,P),(975.3445802759975,1211.1786049178186))

    def test_published_predictions(self):
        with (ROOT/"data/round5-predictions.csv").open() as source:
            published = list(csv.DictReader(source))
        self.assertEqual(published, [{k:str(v) for k,v in forecast(c).items()}
                                     for c in cases(ROUND5,40)])

    def test_pairing(self):
        with tempfile.TemporaryDirectory() as temp:
            sweeps = []
            for order in ("asc","desc"):
                d = Path(temp)/order
                synthetic_sweep(d,order)
                points = load(d)[2]
                sweeps.append(checked_sweep(d,points,order))
                for invalid in (points[:-1], points[::-1], [points[0]]+points[:-1],
                                [dict(points[0],tile=1024)]+points[1:]):
                    with self.assertRaises(ValueError):
                        checked_sweep(d,invalid,order)
            points = paired(*sweeps)
            self.assertEqual(len(points),26)
            for a,b in zip(points[::2],points[1::2]):
                self.assertEqual(a["rounds"],b["rounds"])
                self.assertEqual(a["case_id"]+b["case_id"],14)
                self.assertEqual(b["median_us"]-a["median_us"],1)
                self.assertEqual(a["vs_round4_pct"]!="",a["role"]=="control")
            for s in summaries(points):
                if s["kind"]=="peak":
                    self.assertEqual(s["rounds"],16 if s["scope"]=="new" else 64)
                else:
                    self.assertTrue(s["local_rise"])

    def test_invalid_run_options(self):
        for args in ([], ["--order","asc","--workers","20"],
                     ["--order","desc","--case","2"], ["--order","asc","--seed","1"]):
            proc = subprocess.run([sys.executable, str(ROOT/"scripts/run.py"),
                                   ROUND5, "--dry-run", *args], capture_output=True)
            self.assertEqual(proc.returncode, 2)

    def test_reject_modified_forecast_and_failed_check(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)/"asc"
            synthetic_sweep(directory, "asc")
            path = directory/"run.jsonl"
            original = path.read_text()
            points = load(directory)[2]
            for mutation in ("forecast", "check"):
                rows = list(map(json.loads, original.splitlines()))
                if mutation == "forecast":
                    rows[1]["predictions"][0]["bandwidth_gb_s"] = 975.34
                else:
                    next(r for r in rows if r["kind"] == "check")["max_abs"] = 1
                path.write_text("".join(json.dumps(r)+"\n" for r in rows))
                with self.assertRaises(ValueError):
                    checked_sweep(directory, points, "asc")


if __name__ == "__main__":
    unittest.main()
