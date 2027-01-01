"""Host references. Test data are dyadic to allow exact add checks."""
import numpy as np


def vector_reference(op, x, y, r):
    if op == "copy":
        return x
    if op == "add":
        return x + r*y  # exact for the small dyadic inputs below
    if op == "triad":
        return x + 0.5*y
    raise ValueError(op)


def vector_data(c, seed):
    rng = np.random.default_rng(seed)
    def values():
        v = rng.integers(-256, 257, c.n, dtype=np.int16).astype(np.float32)
        v *= 1/256
        return v
    x = values()
    x[:4] = (0, 1, -1, 0.5)
    y = values() if c.op in ("add", "triad") else None
    if y is not None:
        y[:4] = (0, -1, 1, 0.5)
    return x, y, vector_reference(c.op, x, y, c.rounds)


def check(actual, expected):
    if actual.shape != expected.shape or actual.dtype != expected.dtype:
        raise ValueError("reference shape or dtype mismatch")
    if not np.isfinite(actual).all() or not np.isfinite(expected).all():
        raise ArithmeticError("non-finite value")
    if not np.array_equal(actual.view(np.uint32), expected.view(np.uint32)):
        raise ArithmeticError("bitwise verification failed")
    return 0.0
