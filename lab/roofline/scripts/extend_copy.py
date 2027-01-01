import sys
sys.path.insert(0, "scripts")
import run
from plan import Case, MIB, cases

def expanded(stage, workers, l2_bytes=0):
    if stage == "round4-calibrate":
        for size in range(256,1537,256):
            yield Case("size","copy",size*MIB//4,workers)
    else:
        yield from cases(stage,workers,l2_bytes)

run.cases=expanded
run.main()
