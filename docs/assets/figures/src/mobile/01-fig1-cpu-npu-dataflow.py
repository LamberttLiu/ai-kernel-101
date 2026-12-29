"""Separate the Host launch from the optional transfer of tensors over PCIe."""
from theme import Page, DARK, GRAY, INK, WHITE, LINE, SKY, RED

CPU, MEMORY = 300, 780
EDGE = "#ABBAC6"


def memory(p, y, title, detail):
    p.rect(MEMORY-176, y, 352, 136, "#EDF9FE", SKY, r=8)
    p.pair(MEMORY, y+41, title, detail, 38, 30, 56, INK, DARK, limit=332)


def host(p):
    p.rect(64, 212, 952, 286, edge=EDGE, r=14)
    p.label(540, 256, "Host  ·  主机侧", 40, bold=True)
    p.chip(CPU-176, 310, 352, 136)
    p.pair(CPU, 351, "主机处理器 CPU", "运行控制程序", 38, 32, 56, WHITE, WHITE)
    memory(p, 310, "Host 内存", "Host memory")
    p.line([(500, 355), (590, 355)], DARK, 4, arrow=18)
    p.line([(590, 401), (500, 401)], DARK, 4, arrow=18)


def transfers(p):
    # A launch goes to the device, not its memory. Only data flows both ways.
    p.line([(CPU, 463), (CPU, 770)], RED, 7, "18 12", arrow=28)
    p.rect(CPU-151, 567, 302, 114, RED, r=8)
    p.pair(CPU, 599, "任务提交", "Kernel launch", 41, 30, 51, WHITE, WHITE)
    p.line([(MEMORY-52, 448), (MEMORY-52, 782)], SKY, 7, arrow=28)
    p.line([(MEMORY+52, 782), (MEMORY+52, 448)], SKY, 7, arrow=28)
    p.rect(MEMORY-176, 567, 352, 114, SKY, r=8)
    p.pair(MEMORY, 599, "双向数据传输", "PCIe 总线", 41, 30, 51, INK, INK)


def core(p, x, y, index):
    p.rect(x, y, 418, 148, WHITE, LINE, r=9, stroke=2)
    p.label(x+209, y+29, f"AI Core {index}", 34, bold=True)
    for dx, zh, en, fill in [(12, "向量单元", "Vector", "#C5EFFF"),
                             (215, "矩阵单元", "Cube", "#FCE1E1")]:
        p.rect(x+dx, y+55, 191, 82, fill, r=5)
        p.pair(x+dx+95.5, y+77, zh, en, 31, 29, 38, INK, DARK)


def device(p):
    p.rect(64, 748, 952, 568, edge=EDGE, r=14)
    p.chip(CPU-176, 786, 352, 136)
    p.pair(CPU, 827, "Ascend NPU", "Device 侧", 40, 32, 56, WHITE, WHITE)
    memory(p, 786, "Device 内存", "Device memory / GM")

    # These lines indicate access to GM, not the physical interconnect or Block IDs.
    p.line([(MEMORY, 924), (MEMORY, 950), (540, 950), (540, 1212), (566, 1212)], GRAY, 3)
    p.line([(514, 1052), (566, 1052)], GRAY, 3)
    p.dot(540, 1052, 5, GRAY)
    core(p, 96, 978, 0)
    core(p, 566, 978, 1)
    core(p, 566, 1138, "N")
    for x in (263, 305, 347):
        p.dot(x, 1212, 8, GRAY)


def main():
    p = Page("CPU 与昇腾 NPU 的任务提交与数据传输",
             "CPU–Ascend NPU: Kernel Launch and Data Transfer",
             ratio="3:4", title_size=54, underline=True)
    host(p)
    device(p)
    transfers(p)
    p.label(540, 1374, "耦合架构示意，N 表示最后一个 AI Core 的编号", 31, GRAY)
    p.save(__file__)


if __name__ == "__main__":
    main()
