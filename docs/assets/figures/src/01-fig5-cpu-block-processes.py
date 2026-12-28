"""One native function per child. Branches show ownership, not timing."""
from theme import box, save, SKY, RED, INK, GRAY, LINE, CHARCOAL, BLUE_LIGHT
from hello_world_runtime import runtime_canvas, label, connect, line, outgoing, PANEL


def parent(ax):
    box(ax, 750, 518, 422, 436, PANEL, LINE, lw=1.5)
    label(ax, 961, 550, "父进程", 29)
    box(ax, 765, 580, 392, 68, "white", "none", radius=6)
    label(ax, 961, 614, "`RunKernelFunctionOnCpu`", 27)
    outgoing(ax, 527, 614, 759)
    label(ax, 655, 583, "函数指针", 26)
    label(ax, 655, 645, "`8` 个 Block", 25)
    connect(ax, [(961, 648), (961, 673)])
    box(ax, 765, 678, 392, 60, "white", "none", radius=6)
    label(ax, 961, 708, "循环调用 `fork()`", 27)
    connect(ax, [(961, 738), (961, 778)])
    box(ax, 765, 783, 392, 66, RED, "none", radius=6)
    label(ax, 961, 816, "`waitpid()` 逐个等待", 27, "white")
    connect(ax, [(961, 849), (961, 895)])
    label(ax, 984, 870, "全部回收后", 22, GRAY, "left")
    label(ax, 961, 919, "启动调用返回", 29)


def children(ax):
    label(ax, 1508, 550, "`8` 个子进程，各负责一个 Block", 28)
    line(ax, [(1157, 708), (1220, 708)], SKY, 2.5)
    line(ax, [(1220, 610), (1220, 837)], SKY, 2.5)
    line(ax, [(1795, 610), (1795, 893), (1206, 893), (1206, 816)], CHARCOAL)
    connect(ax, [(1206, 816), (1161, 816)])
    label(ax, 1508, 923, "子进程退出", 26, CHARCOAL)
    for i, y in ((0, 610), (3, 708), (7, 837)):
        connect(ax, [(1220, y), (1260, y)], SKY, 2.5)
        connect(ax, [(1750, y), (1795, y)])
        box(ax, 1266, y-30, 484, 98 if i == 3 else 60, BLUE_LIGHT, SKY, radius=7, lw=1.5)
        label(ax, 1350, y, f"Block `{i}`", 27)
        line(ax, [(1434, y-17), (1434, y+17)], SKY, 1.3)
        label(ax, 1592, y, "`hello_world()`", 27)
    label(ax, 1508, 751, "`[Block (3/8)]: Hello World!!!`", 25)
    for y in (659, 792):
        label(ax, 1508, y, "•••", 23, GRAY)


def main():
    fig, ax = runtime_canvas("CPU 调试：一次启动，八个子进程",
                             "CPU Debugging: One Launch, Eight Child Processes", cpu=True)
    parent(ax)
    children(ax)
    label(ax, 330, 869, "本次打印来自 x86-64 本机函数", 27, INK)
    label(ax, 330, 916, "分支只表示分工，打印顺序可变", 24, GRAY)
    save(fig, __file__)


if __name__ == "__main__":
    main()
