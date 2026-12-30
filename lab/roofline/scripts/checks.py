"""Host references. Test data are dyadic to allow exact add checks."""
import numpy as np


def vector_reference(op, x, y, r):
    if op == "copy":
        return x
    if op == "add":
        return x + r*y  # exact for the small dyadic inputs below
    if op == "triad":
        return x + 0.5*y
    if op == "affine":
        # Fixed point 1, coefficient 1023/1024. Evaluate in FP64.
        return 1 + (x.astype(np.float64)-1) * (1023/1024)**r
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


def matrix_data(n, seed):
    rng = np.random.default_rng(seed)
    def values():
        # Every dot product is a sum of multiples of 1/256 with an
        # absolute integer numerator <= 8192*256, fitting FP32 exactly.
        return rng.integers(-16, 17, (n, n), dtype=np.int16).astype(np.float16)/np.float16(16)
    a, b = values(), values()
    a[0] = 0
    a[1] = 0
    a[1, 1] = 1
    idx = np.arange(n) if n <= 256 else np.unique(
        np.r_[0, 1, n-1, rng.choice(n, 32, replace=False)])
    ref = a[idx].astype(np.float64) @ b[:, idx].astype(np.float64)
    return a, b, idx, ref


def check(actual, expected, atol=0.0, rtol=0.0):
    if actual.shape != expected.shape:
        raise ValueError("reference shape mismatch")
    if not np.isfinite(actual).all() or not np.isfinite(expected).all():
        raise ArithmeticError("non-finite value")
    if not (atol or rtol) and expected.dtype == np.float32:
        if not np.array_equal(actual.view(np.uint32), expected.view(np.uint32)):
            raise ArithmeticError("bitwise verification failed")
        return 0.
    err = np.abs(actual - expected)
    if not np.all(err <= atol + rtol*np.abs(expected)):
        raise ArithmeticError(f"numerical verification failed: max error {err.max()}")
    return float(err.max())
