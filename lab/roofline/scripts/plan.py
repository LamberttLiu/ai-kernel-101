"""Experiment matrix and logical counts. No NPU imports here."""

from dataclasses import dataclass, asdict
from math import ceil

MIB = 1 << 20
OPS = ("copy", "add", "triad", "affine")
ROUND5 = "round5-validate"
ROUND5_R = (1, 4, 8, 12, 14, 15, 16, 20, 24, 32, 64, 128, 256)
STAGES = (
    "E0",
    "E1",
    "E2",
    "E3",
    "E4",
    "smoke",
    "round4-calibrate",
    "round4-validate",
    ROUND5,
    "all",
)
SERIES = {
    "probe": "E0",
    "size": "E1",
    "rotation": "E1",
    "workers": "E1",
    "tile": "E1",
    "buffers": "E1",
    "repeat": "E2",
    "matrix": "E3",
    "holdout": "E4",
}
E1_SERIES = tuple(name for name, stage in SERIES.items() if stage == "E1")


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
        if self.op == "gemm":
            if not 2 <= n <= 8192 or self.slots != 1:
                raise ValueError(self)
            return {
                "stage": stage,
                "purpose": purpose,
                "series": self.series,
                "op": self.op,
                "n": n,
                "shape": [n, n, n],
                "working_bytes": 8 * n * n,
                "flops": 2 * n**3,
                "logical_bytes": 8 * n * n,
                "slots": 1,
                "layout": "ND",
                "precision": "FP16->FP32",
                "accumulation": "unverified",
            }
        if (
            self.op not in OPS
            or not 1 <= self.workers <= 1024
            or not 1 <= n <= 2**30
            or self.chains not in (1, 4)
            or n % (8 * self.chains)
            or not 1 <= self.tile <= 4096
            or self.tile % (8 * self.chains)
            or self.buffers not in (1, 2)
            or self.slots < 1
            or not 1 <= r <= 512
            or (self.op in ("copy", "triad") and (r, self.chains) != (1, 1))
        ):
            raise ValueError(self)
        streams = {"copy": 2, "add": 3, "triad": 3, "affine": 2}[self.op]
        flops = {"copy": 0, "add": r, "triad": 2, "affine": 2 * r}[self.op] * n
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


def cases(stage, workers, l2_bytes=0):
    if stage not in STAGES or not 1 <= workers <= 1024 or l2_bytes < 0:
        raise ValueError((stage, workers))
    if stage == "all":
        for part in STAGES[:5]:
            yield from cases(part, workers, l2_bytes)
    elif stage == "E0":
        yield Case("probe", "copy", 262144, workers)
    elif stage == "smoke":
        yield from cases("E0", workers)
        for size in (64, 256, 512):
            yield Case("size", "copy", size * MIB // 4, workers)
        for r in (1, 128, 256, 512):
            yield Case("repeat", "add", MIB // 4, workers, rounds=r)
        yield Case("holdout", "add", 96 * MIB // 4, workers)
    elif stage == "round4-calibrate":
        for size in (256, 512, 768):
            yield Case("size", "copy", size * MIB // 4, workers)
        for r in (1, 8, 16, 32, 64, 128, 256, 512):
            yield Case("repeat", "add", 256 * MIB // 4, workers, rounds=r)
    elif stage == "round4-validate":
        for r in (1, 64):
            yield Case("holdout", "add", 384 * MIB // 4, workers, rounds=r)
    elif stage == ROUND5:
        if workers != 40:
            raise ValueError("round5 requires 40 workers")
        for r in ROUND5_R:
            yield Case("holdout", "add", 384 * MIB // 4, workers, rounds=r)
    elif stage == "E1":
        for op in ("copy", "add", "triad"):
            for size in (1, 4, 16, 64, 256, 512):
                yield Case("size", op, size * MIB // 4, workers)
            # Include the first round's 64 MiB point and a large working-set control.
            if l2_bytes:
                for size in (16, 64, 256):
                    n = size * MIB // 4
                    slots = max(
                        2, ceil(4 * l2_bytes / (n * (8 if op == "copy" else 12)))
                    )
                    for count in (1, slots):
                        yield Case("rotation", op, n, workers, slots=count)
            n = 256 * MIB // 4
            for w in sorted({1, 2, 4, 8, 16, 20, 40, workers}):
                if w <= workers:
                    yield Case("workers", op, n, w)
            for tile in (512, 1024, 2048, 4096):
                yield Case("tile", op, n, workers, tile=tile)
            for buffers in (1, 2):
                yield Case("buffers", op, n, workers, buffers=buffers)
    elif stage == "E2":
        for op in ("add", "affine"):
            for chains in (1, 4):
                for power in range(10):
                    yield Case(
                        "repeat", op, MIB // 4, workers, rounds=2**power, chains=chains
                    )
    elif stage == "E3":
        for power in range(7, 14):
            yield Case("matrix", "gemm", 2**power)
    elif stage == "E4":
        yield Case("holdout", "add", 104, workers)
        for op in ("add", "triad"):
            for size in (96, 384):
                yield Case("holdout", op, size * MIB // 4, workers)
        for n in (1536, 3072):
            yield Case("holdout", "gemm", n)
