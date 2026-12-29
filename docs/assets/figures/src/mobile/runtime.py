"""Shared Host ELF and dynamic loader layout for local CPU and SIM builds."""
from theme import Page, DARK, GRAY, WHITE, SKY, LINE, INK, RED

PANEL = "#EFF2F5"
PALE = "#C5EFFF"
OUTPUT = "[Block (3/8)]: Hello World!!!"


def runtime(title, subtitle, *, cpu):
    p = Page(title, subtitle, ratio="3:4", title_size=54, underline=True)
    p.label(64, 228, "hello_world.cpp", 35, code=True, align="left")
    flag = "--run-mode=cpu" if cpu else "CMAKE_ASC_RUN_MODE=sim"
    p.label(1016, 228, flag, 31, GRAY, code=True, align="right")
    p.line([(217, 257), (217, 292)], DARK, 4, arrow=17)

    # The grey L-shaped area belongs to demo. Shared libraries stay outside it.
    y = 526 if cpu else 621
    p.rect(64, 296, 324, y-280, PANEL, r=8)
    p.label(226, 331, "`demo` · Host ELF", 34, bold=True)
    p.label(226, 382, "本地 Host · x86-64", 29, GRAY)
    p.rect(78, 412, 296, y-424, WHITE, r=6)
    p.label(226, 439, ".dynamic", 32, code=True)
    p.label(226, 487, "NEEDED", 30, DARK if cpu else RED, code=True)
    p.line([(304, 487), (403, 487), (403, 424), (437, 424)],
           GRAY if cpu else RED, 3 if cpu else 4, arrow=16)
    dependencies(p, cpu)

    p.rect(64, y, 952, 122, PANEL, r=5)
    p.rect(64 if cpu else 556, y, 492 if cpu else 460, 122, SKY, r=4)
    p.label(310, y+35, "Host `.text`", 36, bold=cpu)
    p.label(310, y+88, "`hello_world()` · `88 B`" if cpu else "`main()`", 33)
    color = GRAY if cpu else INK
    p.label(786, y+35, "内嵌 Device ELF", 36, color, bold=not cpu)
    p.label(786, y+88, "128376 B" if cpu else "7152 B", 33, color, code=True)
    return p, y+122


def dependencies(p, cpu):
    p.label(731, 301, "Linux 动态链接器加载共享库", 34, bold=True)
    libs = (("libcpudebug.so", "CPU 调试支持"),
            ("libcpudebug_acl_stub.so", "部分 ACL 接口的桩实现")) if cpu else (
            ("libruntime_camodel.so", "仿真运行时"),
            ("libnpu_drv_camodel.so", "仿真驱动"))
    if cpu:
        p.rect(444, 337, 572, 174, WHITE, LINE, r=8, stroke=2)
        p.line([(468, 424), (992, 424)], LINE, 2)
    else:
        p.rect(444, 337, 572, 174, RED, r=8)
        p.line([(468, 424), (992, 424)], "#FF9999", 2)
    for i, (lib, role) in enumerate(libs):
        p.label(730, 360+i*87, lib, 31, INK if cpu else WHITE, code=True, limit=546)
        p.label(730, 401+i*87, role, 29, GRAY if cpu else WHITE, bold=not cpu)
    if not cpu:
        p.label(226, 566, "RPATH", 30, DARK, code=True)
        p.line([(304, 566), (434, 566)], GRAY, 3, arrow=16)
        p.label(730, 543, "搜索目录", 29, GRAY)
        p.label(730, 585, "…/tools/simulator/dav_2201/lib", 31, DARK, code=True, limit=570)


def outgoing(p, points, color=SKY):
    p.line(points, color, 5, arrow=19)
    p.dot(*points[0], 9, WHITE)
    p.dot(*points[0], 6, color)
