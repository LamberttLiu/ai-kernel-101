"""One asynchronous launch on two horizontal lanes. Widths are schematic."""
from theme import Page, DARK, GRAY, INK, WHITE, SKY, RED

LEFT, RIGHT = 164, 1036
HOST, STREAM = 366, 676
RETURN, DONE, SYNC = 434, 808, 852
GUIDE = "#9DA9B4"


def calls(p):
    # The two upper leaders pass through gaps beside the lower pair of calls.
    for x, y, code, color, path in [
        (42, 222, "aclrtCreateStream(&stream)", DARK,
         [(55, 248), (55, 333), (230, 333), (230, HOST-9)]),
        (502, 222, "aclrtSynchronizeStream(stream)", RED,
         [(603, 248), (603, HOST-9)]),
        (82, 293, "hello_world<<<8, 0, stream>>>()", "#00668F",
         [(376, 319), (376, HOST-9)]),
        (612, 293, "aclrtDestroyStream(stream)", DARK,
         [(957, 319), (957, HOST-9)]),
    ]:
        p.label(x, y, code, 28, color, code=True, align="left")
        p.line(path, GUIDE if color == DARK else color, 2.5)
        p.dot(*path[0], 5, color)


def lane(p, y, height, name, detail):
    for edge in (y-9, y+height+9):
        p.line([(LEFT, edge), (RIGHT, edge)], GUIDE, 2)
    p.pair(96, y+height/2-22, name, detail, 31, 28, 45, limit=132)


def host(p):
    lane(p, HOST, 126, "Host", "主机侧")
    for x, end, name, detail, color in [
        (LEFT, 306, "初始化", "Initialize", DARK),
        (318, RETURN, "提交", "Launch", SKY),
        (446, SYNC, "同步等待", "Synchronize", RED),
        (SYNC+12, RIGHT, "清理资源", "Clean up", DARK),
    ]:
        ink = INK if color == SKY else WHITE
        p.rect(x, HOST, end-x, 126, color, r=5)
        p.pair((x+end)/2, HOST+36, name, detail, 34, 28, 47, ink, ink, limit=end-x-10)


def kernel(p):
    lane(p, STREAM, 150, "Device", "NPU 流")
    left = 446
    p.rect(left, STREAM, DONE-left, 150, SKY, r=5)
    p.label((left+DONE)/2, STREAM+43, "执行 `hello_world()`", 32, bold=True, limit=338)
    # A single Block label keeps the four visible indices legible on mobile.
    p.label(503, STREAM+102, "Block", 29, bold=True)
    for x, index in [(578, 0), (630, 1), (721, 6), (773, 7)]:
        p.rect(x-22, STREAM+76, 44, 52, "#E8F8FF", r=5)
        p.label(x, STREAM+102, str(index), 30, code=True)
    for x in (665, 676, 687):
        p.dot(x, STREAM+102, 3.4, INK)


def events(p):
    end = HOST+126
    p.line([(RETURN, end), (528, STREAM-6)], SKY, 6, arrow=23)
    p.line([(DONE, STREAM), (SYNC-8, end+33)], RED, 6, arrow=23)
    for n, x, y, color in [(1, RETURN, end, SKY), (2, DONE, STREAM, SKY), (3, SYNC, end, RED)]:
        p.dot(x, y, 31, WHITE)
        p.dot(x, y, 27, color)
        p.label(x, y, str(n), 34, WHITE, bold=True)
    p.label(419, 557, "启动调用返回", 32, align="right")
    p.label(775, 617, "执行完成", 32, align="right")
    p.label(948, 570, "同步成功返回", 29, RED, bold=True)
    p.label(948, 617, "ret = 0", 31, RED, code=True)


def main():
    p = Page("从 Host 到 Device 的异步执行路径", "Asynchronous Execution from Host to Device",
             ratio="1:1", title_size=54, underline=True)
    calls(p)
    host(p)
    kernel(p)
    events(p)
    p.line([(LEFT, 883), (RIGHT, 883)], DARK, 4, arrow=20)
    p.label(RIGHT, 918, "时间  Time", 28, GRAY, align="right")
    p.label(540, 965, "本图以 Kernel 在 Host 等待期间完成为例，条长不代表实测耗时。", 30, GRAY, limit=994)
    p.label(540, 1017, "8 个 Block 均为逻辑任务，图中未展示执行顺序或物理核映射。", 30, GRAY, limit=994)
    p.save(__file__)


if __name__ == "__main__":
    main()
