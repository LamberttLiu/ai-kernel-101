"""NPU allocations, ACL launches and event timing on one torch-npu stream."""

import ctypes as ct
import os
from contextlib import contextmanager
from functools import partial

# Direct ACL launches must stay ordered with the framework's event records.
os.environ["TASK_QUEUE_ENABLE"] = "0"

import numpy as np
import torch
import torch_npu

from checks import check, vector_data
from plan import OPS


class Device:
    def __init__(self, index, library):
        torch.npu.set_device(index)
        torch.npu.config.allow_internal_format = False
        self.device = torch.device(f"npu:{index}")
        self.stream = torch.npu.current_stream()
        self.lib = ct.CDLL(str(library))
        self.lib.launch_vector.argtypes = (
            [ct.c_void_p] * 3 + [ct.c_uint] * 7 + [ct.c_void_p]
        )
        self.lib.device_info.argtypes = [ct.POINTER(ct.c_uint64)]
        info = (ct.c_uint64 * 4)()
        if self.lib.device_info(info):
            raise RuntimeError(
                "platform query failed or architecture differs from dav-2201"
            )
        acl = ct.CDLL("libascendcl.so")
        acl.aclrtGetSocName.restype = ct.c_char_p
        self.info = {
            "index": index,
            "visible_devices": torch.npu.device_count(),
            "total_memory_bytes": torch.npu.get_device_properties(index).total_memory,
            "name": torch.npu.get_device_name(index),
            "soc": acl.aclrtGetSocName().decode(),
            "aiv": info[0],
            "aic": info[1],
            "platform_l2_bytes": info[2],
            "ub_bytes": info[3],
            "torch": torch.__version__,
            "torch_npu": torch_npu.__version__,
            "numpy": np.__version__,
            "task_queue_enable": 0,
        }
        self.start = torch.npu.Event(enable_timing=True)
        self.end = torch.npu.Event(enable_timing=True)

    def time_us(self, launch, count):
        self.start.record(self.stream)
        for i in range(count):
            launch(i)
        self.end.record(self.stream)
        self.end.synchronize()
        return self.start.elapsed_time(self.end) * 1000

    def prepare(self, case, seed, probe=False):
        desc = case.describe()
        if desc["ub_bytes"] > self.info["ub_bytes"]:
            raise ValueError("tile buffers exceed reported UB capacity")
        return self.vector(case, seed, probe)

    @contextmanager
    def vector(self, c, seed, probe):
        slots = []
        calls = []
        guard = c.tile if probe else 0
        for i in range(c.slots):
            x, y, ref = vector_data(c, seed + i)
            a = torch.from_numpy(x).to(self.device)
            b = torch.from_numpy(y).to(self.device) if y is not None else None
            # Initialize on the host so the probe does not need a device Fill kernel.
            out = torch.from_numpy(
                np.full(c.n + 2 * guard, np.nan, dtype=np.float32)
            ).to(self.device)
            slots.append(
                (a, b, out, ref)
            )  # keep input storage alive for direct ACL calls
            calls.append(
                partial(
                    self.lib.launch_vector,
                    a.data_ptr(),
                    b.data_ptr() if b is not None else None,
                    out[guard:].data_ptr(),
                    OPS.index(c.op),
                    c.n,
                    c.tile,
                    c.workers,
                    c.buffers,
                    c.rounds,
                    c.chains,
                    self.stream.npu_stream,
                )
            )
            del x, y

        def launch(i):
            status = calls[i % c.slots]()
            if status:
                raise RuntimeError(f"launch_vector failed: {status}")

        def verify():
            maximum = 0.0
            for _, _, output, expected in slots:
                actual = output.cpu().numpy()
                if guard and not (
                    np.isnan(actual[:guard]).all() and np.isnan(actual[-guard:]).all()
                ):
                    raise ArithmeticError("output guard overwritten")
                maximum = max(
                    maximum, check(actual[guard : guard + c.n], expected)
                )
            return maximum

        torch.npu.synchronize()
        yield (
            launch,
            verify,
            {
                "atol": 0.0,
                "rtol": 0.0,
                "guard": guard,
                "checked": c.n * c.slots,
                "kernel": "copy_tiles" if c.op == "copy" else "vector_tiles",
            },
        )


if __name__ == "__main__":
    # Query the compiled platform adapter without launching any experiment.
    import json
    from pathlib import Path

    library = Path(__file__).resolve().parents[1] / "build/libroofline.so"
    print(json.dumps(Device(0, library).info, indent=2))
