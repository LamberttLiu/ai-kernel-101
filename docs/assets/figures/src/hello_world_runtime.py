"""Aligned executable and loader views for the CPU and SIM Hello World builds."""
from theme import box, canvas, text, SKY, CHARCOAL, INK, GRAY, LINE
from matplotlib.patches import FancyArrowPatch, Circle

PANEL = "#EEF1F4"
PAYLOAD_WIDTH = 420


def label(ax, x, y, value, size=28, color=INK, ha="center"):
    return text(ax, x, y, value, size, color, ha=ha, va="center")


def line(ax, points, color=CHARCOAL, width=1.8):
    ax.plot(*zip(*points), color=color, lw=width, solid_capstyle="round")


def connect(ax, points, color=CHARCOAL, width=1.8):
    if len(points) > 2:
        line(ax, points[:-1], color, width)
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>",
                                 color=color, lw=width, mutation_scale=17,
                                 shrinkA=0, shrinkB=0, joinstyle="miter", zorder=2))


def outgoing(ax, start, y, end, color=SKY):
    connect(ax, [(start, y), (end, y)], color, 2.8)
    ax.add_patch(Circle((start, y), 7, facecolor=color, edgecolor="white", lw=1.5, zorder=3))


def executable(ax, cpu):
    label(ax, 330, 252, "`hello_world.cpp`", 31)
    label(ax, 330, 293, "`--run-mode=cpu`" if cpu else "`CMAKE_ASC_RUN_MODE=sim`", 26, GRAY)
    connect(ax, [(330, 314), (330, 343)])
    box(ax, 100, 350, 460, 470, PANEL, LINE, lw=1.5)
    label(ax, 122, 382, "`demo`", 31, ha="left")
    label(ax, 538, 382, "Host ELF", 26, CHARCOAL, "right")
    box(ax, 120, 414, PAYLOAD_WIDTH, 86, "white", "none", radius=5)
    label(ax, 330, 457, "`.dynamic`", 28, CHARCOAL)

    # Highlight only the source of the printed message in each build.
    box(ax, 120, 518, PAYLOAD_WIDTH, 145, "white", "none", radius=5)
    label(ax, 330, 551, "Host `.text`")
    fill = SKY if cpu else PANEL
    box(ax, 133, 580, 394, 68, fill, "none", radius=5)
    label(ax, 330, 614, "`hello_world()`  ·  `88 B`" if cpu else "`main()`", 28)
    box(ax, 120, 681, PAYLOAD_WIDTH, 119, "white" if cpu else SKY, "none", radius=5)
    color = GRAY if cpu else INK
    label(ax, 330, 718, "内嵌 Device ELF", 29, color)
    label(ax, 330, 765, "`128376 B`" if cpu else "`7152 B`", 30, color)


def dependencies(ax, cpu):
    label(ax, 1300, 273, "Linux 动态链接器查找并加载共享库", 30)
    libs = (("libcpudebug.so", "CPU 调试支持"),
            ("libcpudebug_acl_stub.so", "部分 ACL 接口的桩实现")) if cpu else (
            ("libruntime_camodel.so", "仿真运行时"),
            ("libnpu_drv_camodel.so", "仿真驱动"))
    y = 397 if cpu else 367
    connect(ax, [(540, 457 if cpu else 436), (592, 457 if cpu else 436),
                 (592, y), (778, y)], GRAY)
    label(ax, 682, y-26, "`NEEDED`", 25, CHARCOAL)
    height = 168 if cpu else 108
    box(ax, 790, 313, 1020, height, "white", LINE, lw=1.5)
    line(ax, [(1300, 330), (1300, 296+height)], LINE, 1.4)
    for x, (name, purpose) in zip((1045, 1555), libs):
        label(ax, x, y-21, f"`{name}`", 28)
        label(ax, x, y+22, purpose, 25, GRAY)
    if not cpu:
        connect(ax, [(540, 479), (778, 479)], GRAY)
        label(ax, 682, 453, "`RPATH`", 25, CHARCOAL)
        label(ax, 810, 478, "搜索目录   `…/tools/simulator/dav_2201/lib`", 27,
              CHARCOAL, "left")


def runtime_canvas(title, subtitle, *, cpu):
    fig, ax = canvas(title, subtitle)
    frame = box(ax, 60, 213, 1800, 777, "none", "#91A0AD", radius=14, lw=1.5)
    frame.set_linestyle((0, (5, 4)))
    host = label(ax, 960, 213, "本地 Host  ·  x86-64", 26, CHARCOAL)
    host.set_bbox(dict(facecolor="white", edgecolor="none", pad=5))
    executable(ax, cpu)
    dependencies(ax, cpu)
    return fig, ax
