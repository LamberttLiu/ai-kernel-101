"""Experiment matrix and logical counts. No NPU imports here."""

from dataclasses import dataclass, asdict, replace
from math import ceil

MIB = 1 << 20
# The first three positions match the existing launch_vector ABI.
OPS = ("copy", "add", "triad")
GROUPS = 5
WORKERS = 40
L2_BYTES = 168 * MIB
CONTROLS = (1, 64)
ROUND5 = "round5-validate"
ROUND5_R = (1, 4, 8, 12, 14, 15, 16, 20, 24, 32, 64, 128, 256)
STAGES = (
    "round1-timing", "round1-smoke",
    "round2-rotation", "round2-size",
    "round3-workers", "round3-buffers",
    "round4-calibrate", "round4-copy-extended", "round4-validate",
    ROUND5,
)
# Preserve case-level identifiers in archived JSONL files.
SERIES = {
    "probe": "E0", "size": "E1", "rotation": "E1", "workers": "E1",
    "buffers": "E1", "repeat": "E2", "holdout": "E4",
}


def warmups(case):
    return max(24 if case.series == "rotation" else 20, case.slots)


def repetitions(stage):
    return 84 if stage in ("round2-rotation", "round2-size") else 50


@dataclass(frozen=True)
class Case:
    series: str
    op: str
    n: int
    workers: int = 0
    tile: int = 2048
    buffers: int = 1
    slots: int = 1
    rounds: int = 1
    chains: int = 1

    def describe(self):
        n, r = self.n, self.rounds
        stage = SERIES[self.series]
        purpose = {"E0": "probe", "E4": "validation"}.get(stage, "calibration")
        if (
            self.op not in OPS
            or not 1 <= self.workers <= 1024
            or not 1 <= n <= 2**30
            or self.chains != 1
            or n % 8
            or not 1 <= self.tile <= 4096
            or self.tile % 8
            or self.buffers not in (1, 2)
            or self.slots < 1
            or not 1 <= r <= 512
            or (self.op in ("copy", "triad") and r != 1)
        ):
            raise ValueError(self)
        streams = {"copy": 2, "add": 3, "triad": 3}[self.op]
        flops = {"copy": 0, "add": r, "triad": 2}[self.op] * n
        tiles = ceil(n / self.tile)
        return {
            **asdict(self),
            "stage": stage,
            "purpose": purpose,
            "shape": [n],
            "flops": flops,
            "logical_bytes": streams * n * 4,
            "working_bytes": streams * n * 4 * self.slots,
            "precision": "FP32",
            "ub_bytes": (streams if self.op != "copy" else 1)
            * 4
            * self.tile
            * self.buffers,
            "active": min(self.workers, tiles),
            "idle": max(0, self.workers - tiles),
            "tiles_per_worker": [
                len(range(i, tiles, self.workers)) for i in range(self.workers)
            ],
        }


def cases(stage, workers=WORKERS, l2_bytes=L2_BYTES):
    """Yield one complete sweep in measurement order (ascending for round 5)."""
    if stage not in STAGES or workers != WORKERS or l2_bytes <= 0:
        raise ValueError((stage, workers, l2_bytes))
    if stage == "round1-timing":
        yield Case("probe", "copy", MIB // 4, workers)
    elif stage == "round1-smoke":
        yield from cases("round1-timing", workers)
        for size in (64, 256, 512):
            yield Case("size", "copy", size * MIB // 4, workers)
        for r in (1, 128, 256, 512):
            yield Case("repeat", "add", MIB // 4, workers, rounds=r)
        yield Case("holdout", "add", 96 * MIB // 4, workers)
    elif stage == "round2-rotation":
        for op in OPS:
            for size in (16, 64, 256):
                fixed = Case("rotation", op, size * MIB // 4, workers)
                yield fixed
                slots = max(2, ceil(4 * l2_bytes / fixed.describe()["logical_bytes"]))
                yield replace(fixed, slots=slots)
    elif stage == "round2-size":
        for op in OPS:
            for size in (1, 4, 16, 64, 256, 512):
                yield Case("size", op, size * MIB // 4, workers)
    elif stage == "round3-workers":
        for op in OPS:
            for w in (1, 2, 4, 8, 16, 20, 40):
                yield Case("workers", op, 256 * MIB // 4, w)
    elif stage == "round3-buffers":
        for op in OPS:
            for buffers in (1, 2):
                yield Case("buffers", op, 256 * MIB // 4, workers, buffers=buffers)
    elif stage == "round4-calibrate":
        for size in (256, 512, 768):
            yield Case("size", "copy", size * MIB // 4, workers)
        for r in (1, 8, 16, 32, 64, 128, 256, 512):
            yield Case("repeat", "add", 256 * MIB // 4, workers, rounds=r)
    elif stage == "round4-copy-extended":
        for size in range(256, 1537, 256):
            yield Case("size", "copy", size * MIB // 4, workers)
    elif stage in ("round4-validate", ROUND5):
        rounds = CONTROLS if stage == "round4-validate" else ROUND5_R
        for r in rounds:
            yield Case("holdout", "add", 384 * MIB // 4, workers, rounds=r)
