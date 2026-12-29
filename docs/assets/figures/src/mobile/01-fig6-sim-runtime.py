"""Register the Device ELF, then launch one vector task on the simulation model."""
from theme import DARK, WHITE, SKY, RED
from runtime import runtime, outgoing, PALE, OUTPUT


def model(p):
    p.rect(64, 1026, 952, 355, DARK, r=9)
    p.label(540, 1070, "Host CPU 上的 NPU 仿真模型", 40, WHITE, bold=True)
    p.rect(78, 1112, 924, 255, WHITE, r=5)
    p.label(540, 1154, '一项向量任务  ·  `type = "AIV"`  ·  `block_dim = 8`', 33, limit=886)
    p.label(184, 1238, "Block", 35, bold=True)
    for i in range(8):
        x = 270 + 88*i
        p.rect(x, 1204, 74, 68, SKY if i == 3 else PALE, r=6)
        p.label(x+37, 1238, str(i), 36, code=True)
    p.line([(571, 1272), (571, 1304)], SKY, 5, arrow=17)
    p.label(540, 1334, OUTPUT, 34, code=True)


def step(p, x, number, action, detail):
    p.dot(x-161, 933, 26, RED)
    p.label(x-161, 933, str(number), 34, WHITE, bold=True)
    p.label(x+31, 933, action, 36, RED, bold=True)
    p.label(x, 989, detail, 31, DARK)


def main():
    p, edge = runtime("没有物理 NPU，SIM 如何执行程序？",
                      "How Does SIM Run a Program Without a Physical NPU?", cpu=False)
    # Only the two embedded Device ELF images are identical.
    p.label(802, 784, "= 逐字节相同", 31, DARK)
    p.rect(588, 820, 428, 61, WHITE, SKY, r=6)
    p.label(802, 851, "真机 Device ELF · `7152 B`", 31, limit=415)
    outgoing(p, [(602, edge), (540, 802), (540, 1021)])
    step(p, 784, 1, "初始化时注册程序", "Device ELF 的地址和长度")

    outgoing(p, [(148, edge), (76, 813), (76, 1021)], DARK)
    step(p, 302, 2, "Host 发射 Kernel", "8 个 Block 和 `stream`")
    model(p)
    p.save(__file__)


if __name__ == "__main__":
    main()
