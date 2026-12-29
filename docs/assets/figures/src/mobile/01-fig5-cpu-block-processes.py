"""One native function call per child. Branches show ownership, not ordering."""
from theme import DARK, GRAY, WHITE, SKY, RED
from runtime import runtime, outgoing, PALE, OUTPUT


def children(p):
    p.label(609, 846, "8 个子进程，各负责一个 Block", 35, bold=True)
    p.line([(222, 914), (222, 1146)], SKY, 5)
    p.line([(992, 914), (992, 1234), (738, 1234)], DARK, 4, arrow=19)
    for i, y in [(0, 914), (3, 1010), (7, 1146)]:
        p.line([(222, y), (276, y)], SKY, 5, arrow=17)
        p.line([(933, y), (992, y)], DARK, 4, arrow=16)
        p.rect(282, y-28, 650, 101 if i == 3 else 56, PALE, r=6)
        p.rect(282, y-28, 195, 56, SKY, r=5)
        p.label(379, y, f"Block {i}", 34, bold=True)
        p.label(705, y, "hello_world()", 33, code=True)
    p.label(607, 1058, OUTPUT, 30, code=True, limit=625)
    for y in (962, 1100):
        p.label(607, y, "•••", 29, GRAY)
    p.label(864, 1275, "子进程退出", 30, DARK)


def main():
    p, edge = runtime("CPU 调试：一次启动，八个子进程",
                      "CPU Debugging: One Launch, Eight Child Processes", cpu=True)
    outgoing(p, [(310, edge), (310, 718)])
    p.label(343, 683, "函数指针   ·   8 个 Block", 32, align="left")
    p.rect(64, 723, 952, 76, DARK, r=6)
    p.label(180, 761, "父进程", 36, WHITE, bold=True)
    p.label(622, 761, "RunKernelFunctionOnCpu", 34, WHITE, code=True)

    p.line([(137, 799), (137, 855)], DARK, 4, arrow=17)
    p.label(137, 894, "循环调用", 31)
    p.label(137, 942, "fork()", 34, code=True)
    p.line([(137, 978), (222, 978)], SKY, 5)
    p.dot(222, 978, 7, SKY)
    p.line([(137, 978), (137, 1234), (273, 1234)], DARK, 4, arrow=19)
    children(p)
    p.rect(280, 1198, 452, 72, RED, r=6)
    p.label(506, 1234, "`waitpid()` 逐个等待", 36, WHITE, bold=True)
    p.line([(506, 1270), (506, 1300)], arrow=16)
    p.label(506, 1333, "全部回收后，启动调用返回", 36, bold=True)
    p.label(540, 1391, "打印来自 x86-64 本机函数，各 Block 的打印顺序可变", 30, GRAY)
    p.save(__file__)


if __name__ == "__main__":
    main()
