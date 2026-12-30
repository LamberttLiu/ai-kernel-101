"""Host-only checks. Synthetic times below never enter the NPU result directory."""

import json
import sys
import tempfile
import unittest
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from analyze import candidates, load, predict
from checks import check, matrix_data, vector_data, vector_reference
from plan import MIB, Case, cases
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

    def test_rotation_pairs_9362(self):
        sweep = [c for c in cases("E1", 40, 168 * MIB) if c.series == "rotation"]
        self.assertEqual([c.slots for c in sweep[1::2]], [21, 6, 2, 14, 4, 2, 14, 4, 2])
        for c in sweep:
            self.assertEqual(84 % c.slots, 0)

    def test_rotation_pairs_192_mib(self):
        sweep = [c for c in cases("E1", 40, 192 * MIB) if c.series == "rotation"]
        self.assertEqual(len(sweep), 18)
        self.assertEqual([c.slots for c in sweep[1::2]], [24, 6, 2, 16, 4, 2, 16, 4, 2])
        for fixed, rotating in zip(sweep[::2], sweep[1::2]):
            self.assertEqual(fixed, replace(rotating, slots=1))
            self.assertGreaterEqual(rotating.describe()["working_bytes"], 4 * 192 * MIB)
            self.assertEqual(96 % rotating.slots, 0)

    def test_sweep(self):
        plan = list(cases("all", 40, 168 * MIB))
        for c in plan:
            d = c.describe()
            if c.op == "gemm":
                self.assertEqual(
                    (d["flops"], d["logical_bytes"]), (2 * c.n**3, 8 * c.n**2)
                )
                continue
            self.assertEqual(d["active"] + d["idle"], c.workers)
            self.assertEqual(sum(d["tiles_per_worker"]), (c.n + c.tile - 1) // c.tile)
            self.assertEqual(d["working_bytes"], c.slots * d["logical_bytes"])
            if c.slots > 1:
                self.assertGreaterEqual(d["working_bytes"], 4 * 168 * MIB)
            if d["purpose"] == "calibration" and c.op in ("add", "triad"):
                self.assertNotIn(c.n, [104, 96 * MIB // 4, 384 * MIB // 4])
        self.assertFalse(any(c.series == "rotation" for c in cases("E1", 40)))
        self.assertEqual(
            [c.rounds for c in cases("E2", 40) if c.op == "add" and c.chains == 1],
            [2**i for i in range(10)],
        )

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
            ("affine", 512, 1024, 8),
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
            check(actual, actual, atol=1.0)

    def test_affine_all_possible_input_values(self):
        x = np.arange(-256, 257, dtype=np.float32) / 256
        z = x.copy()
        for r in range(1, 513):
            z = z * np.float32(1023 / 1024) + np.float32(1 / 1024)
            if r & (r - 1) == 0:
                check(z, vector_reference("affine", x, None, r), atol=2e-6)

    def test_gemm_samples(self):
        for n in (128, 512):
            a, b, idx, expected = matrix_data(n, 2026)
            self.assertEqual(len(idx), n if n == 128 else len(set(idx)))
            actual = a[idx].astype(np.float32) @ b[:, idx].astype(np.float32)
            self.assertEqual(check(actual, expected), 0)
            actual[0, 0] = 1
            with self.assertRaises(ArithmeticError):
                check(actual, expected)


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
            SimpleNamespace(seed=1, reps=50, case=9),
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
            [9, 2, 6, 10],
        )
        self.assertAlmostEqual(point["gb_s"], 1248 / 6000)
        self.assertAlmostEqual(point["gflop_s"], 104 / 6000)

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


if __name__ == "__main__":
    unittest.main()
