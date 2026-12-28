"""The local simulator runs one AIV task with eight logical blocks."""
from theme import box, save, SKY, INK, CHARCOAL, BLUE_LIGHT
from hello_world_runtime import runtime_canvas, label, connect, outgoing, PAYLOAD_WIDTH


def program(ax):
    # Only the embedded ELFs are identical. The enclosing Host files differ.
    label(ax, 330, 849, "=   逐字节相同", 25, CHARCOAL)
    box(ax, 120, 878, PAYLOAD_WIDTH, 76, "white", SKY, radius=5, lw=1.5)
    label(ax, 330, 916, "真机版 Device ELF  ·  `7152 B`", 26)

    outgoing(ax, 540, 741, 927)
    label(ax, 743, 707, "① 初始化时注册程序", 26)
    label(ax, 743, 775, "Device ELF 的地址和长度", 25, CHARCOAL)
    outgoing(ax, 527, 614, 927, CHARCOAL)
    label(ax, 743, 580, "② Host 发射 Kernel", 26)
    label(ax, 743, 648, "`8` 个 Block 和 `stream`", 25, CHARCOAL)


def model(ax):
    box(ax, 936, 518, 874, 436, CHARCOAL, "none", lw=0)
    label(ax, 1373, 559, "Host CPU 上的 NPU 仿真模型", 30, "white")
    box(ax, 958, 598, 830, 334, "white", "none", radius=6)
    label(ax, 1373, 646, '一项向量任务   ·   `type = "AIV"`   ·   `block_dim = 8`', 28)
    for i in range(8):
        x = 983 + i*99
        fill = SKY if i == 3 else BLUE_LIGHT
        box(ax, x, 694, 87, 98, fill, "none", radius=5)
        label(ax, x+43.5, 720, "Block", 23)
        label(ax, x+43.5, 763, f"`{i}`", 34)
    connect(ax, [(1323.5, 792), (1323.5, 843)], SKY, 2.5)
    label(ax, 1373, 879, "`[Block (3/8)]: Hello World!!!`", 32, INK)


def main():
    fig, ax = runtime_canvas("SIM 仿真：没有物理 NPU，谁来执行 Device 程序？",
                             "SIM: What Runs the Device Program Without a Physical NPU?", cpu=False)
    program(ax)
    model(ax)
    save(fig, __file__)


if __name__ == "__main__":
    main()
