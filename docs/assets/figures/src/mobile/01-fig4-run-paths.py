"""Compare three builds by aligning each execution target with its blue ELF section."""
from theme import Page, GRAY, INK, WHITE, DARK, SKY, RED

LEFT, RIGHT = 96, 984
HALF = (RIGHT - LEFT) // 2
HOST, DEVICE = LEFT + HALF // 2, RIGHT - HALF // 2
FRAME_HEIGHT, GAP = 330, 54


def processor(p, x, y, mode):
    if mode == "NPU":
        p.rect(x-155, y-51, 310, 92, DARK, r=8)
        p.line([(x-170, y-57), (x-170, y+54), (x-145, y+54)], GRAY, 5)
        for i in range(10):
            xx = x-108+i*24
            p.line([(xx, y+41), (xx, y+54)], GRAY, 7)
        p.rect(x-116, y-40, 232, 70, SKY, r=6)
        p.label(x, y-5, "物理 NPU", 36, bold=True)
    elif mode == "SIM":
        p.chip(x-164, y-47, 328, 94)
        p.label(x, y-24, "Host CPU", 29, WHITE, medium=True)
        p.rect(x-148, y-4, 296, 43, "#C5EFFF", r=5)
        p.label(x, y+17, "NPU 仿真模型", 32, bold=True)
    else:
        p.chip(x-130, y-38, 260, 76)
        p.rect(x-118, y-29, 236, 58, SKY, r=5)
        p.label(x, y, "Host CPU", 36, bold=True)


def build(p, y, mode, action, purpose):
    native = mode == "CPU"
    arch = "AArch64" if mode == "NPU" else "x86-64"
    environment = "云端真机环境" if mode == "NPU" else "本地无卡环境 WSL2"
    p.rect(64, y, 952, FRAME_HEIGHT, WHITE, "#ABBAC6", r=12, stroke=3)
    p.label(LEFT, y+43, mode + " 构建", 40, bold=True, align="left")
    p.label(326, y+43, action, 31, DARK, align="left")
    p.label(RIGHT, y+43, f"`demo`   Host ELF (`{arch}`)", 32, GRAY, align="right")

    # Keep the executor directly below the highlighted half in each frame.
    target, other = (HOST, DEVICE) if native else (DEVICE, HOST)
    p.rect(LEFT, y+77, RIGHT-LEFT, 100, "#EFF2F5", r=4)
    p.rect(target-HALF//2, y+77, HALF, 100, SKY, r=4)
    for x, title, detail in [(HOST, "Host `.text`", "hello_world()" if native else "hello_world"),
                             (DEVICE, "Device ELF", "128376 B" if native else "7152 B")]:
        active = x == target
        color = INK if active else GRAY
        p.label(x, y+105, title, 36 if active else 32, color, bold=active)
        p.label(x, y+150, detail, 32, color, code=True)

    processor(p, target, y+254, mode)
    p.label(other, y+227, purpose, 35, bold=True, limit=430)
    p.label(other, y+281, environment, 29, GRAY)


def main():
    p = Page("同一份源码，三种执行路径", "One Source, Three Execution Paths",
             ratio="3:4", title_size=54, underline=True)
    p.content.append(f'<path d="M206 202 h43 l19 19 v43 H206 Z" fill="{RED}"/>'
                     '<path d="M249 202 v19 h19 Z" fill="#EA9999"/>')
    p.label(237, 237, "</>", 29, WHITE, code=True)
    p.label(297, 233, "Ascend C 源码   `hello_world.cpp`", 35, align="left")
    modes = [("CPU", "本机调用", "本机功能调试"),
             ("SIM", "模拟执行", "模型仿真与分析"),
             ("NPU", "真机执行", "真机验证与性能测量")]
    for i, row in enumerate(modes):
        build(p, 296 + i * (FRAME_HEIGHT + GAP), *row)
    p.save(__file__)


if __name__ == "__main__":
    main()
