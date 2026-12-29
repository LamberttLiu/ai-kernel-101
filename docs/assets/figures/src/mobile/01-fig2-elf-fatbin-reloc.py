"""Follow one Device ELF as its file offset changes during linking."""
from theme import Page, DARK, GRAY, WHITE, LINE, SKY, RED, INK

LEFT, RIGHT = 64, 1016
TEXT, DATA = 232, 344
ELF = RIGHT - LEFT - TEXT - DATA
BEFORE, AFTER = LEFT + TEXT, LEFT + TEXT + DATA
TOP, BOTTOM, HEIGHT = 380, 796, 160
TINT = "#C5EFFF"


def offset_flag(p, x, edge, offset, direction):
    """The tip and the red edge both mark the first byte, not a load address."""
    y = edge + direction * 51
    p.rect(x-140, y-31, 280, 62, RED, r=7)
    p.content.append(f'<path fill="{RED}" d="M{x} {edge} l-16 {direction*25} h32 Z"/>')
    p.label(x, y, f"偏移 `{offset}`", 36, WHITE, bold=True, limit=264)


def host(p, y, linked):
    elf = AFTER if linked else BEFORE
    data = BEFORE if linked else BEFORE + ELF
    p.rect(LEFT, y, RIGHT-LEFT, HEIGHT, "#EFF2F5", LINE, r=8, stroke=2)
    if linked:
        p.line([(BEFORE, y+16), (BEFORE, y+HEIGHT-16)], "#CAD2DB", 2)
    p.label(LEFT+TEXT/2, y+32, "Host `.text`", 32, DARK, medium=True)
    p.label(LEFT+TEXT/2, y+84, "hello_world", 30, code=True, limit=TEXT-18)
    p.label(LEFT+TEXT/2, y+130, "64 B", 30, code=True)
    p.label(data+DATA/2, y+44, "Host `.data`", 32, DARK, medium=True)
    p.label(data+DATA/2, y+110, "fatbinDataPtr = 0", 30, RED, code=True, limit=DATA-20)

    p.rect(elf, y, ELF, HEIGHT, SKY, r=0)
    p.line([(elf, y), (elf, y+HEIGHT)], RED, 5)
    p.label(elf+ELF/2, y+48, "Device ELF", 46, bold=True)
    p.label(elf+ELF/2, y+116, ".aicore_binary", 34, code=True)
    if linked:
        offset_flag(p, elf, y+HEIGHT, "0x32f00", 1)
    else:
        offset_flag(p, elf, y, "0x700", -1)


def compare(p):
    # Equal-width ends encode identical bytes. Only the order of the sections changes.
    a, b = TOP+HEIGHT, BOTTOM
    mid = (a+b)/2
    p.content.append(
        f'<path fill="{TINT}" d="M{BEFORE} {a} H{BEFORE+ELF} '
        f'C{BEFORE+ELF} {a+75} {RIGHT} {b-75} {RIGHT} {b} H{AFTER} '
        f'C{AFTER} {b-75} {BEFORE} {a+75} {BEFORE} {a} Z"/>')
    p.label(LEFT, 242, "链接前", 40, bold=True, align="left")
    p.label(226, 242, "hello_world.cpp.o", 35, DARK, code=True, align="left")
    host(p, TOP, False)
    host(p, BOTTOM, True)
    p.line([(124, a+44), (124, b-132)], INK, 9, arrow=35)
    p.label(LEFT, b-66, "链接后", 40, bold=True, align="left")
    p.label(226, b-66, "demo", 35, DARK, code=True, align="left")
    p.label(658, mid-30, "7152 B", 48, bold=True)
    p.label(658, mid+34, "逐字节一致", 36, bold=True)

    origin = RIGHT-DATA/2
    p.line([(origin, a-19), (origin, a+42), (BEFORE, a+42), (BEFORE, a+3)],
           RED, 3, "10 8", arrow=18)
    p.dot(origin, a-19, 5, RED)
    p.label(894, a+81, "重定位目标", 30, RED)
    # In demo the stored pointer is still zero. Its value after loading is inferred.
    origin = BEFORE+48
    p.line([(origin, b+79), (origin, b-42), (AFTER, b-42), (AFTER, b-3)],
           RED, 3, "10 8", arrow=18)
    p.dot(origin, b+79, 5, RED)
    p.label(origin, 1006, "装载后指针（推导）", 29, RED)
    p.label(origin, 1061, "B + 0x62f00", 33, RED, code=True)


def payload(p):
    # The length includes the header. Only selected sections are shown.
    p.line([(LEFT, 1108), (RIGHT, 1108)], LINE, 2)
    p.label(540, 1164, "Device ELF 内部结构", 40, bold=True)
    for edge, start in [(LEFT, 267), (RIGHT, 813)]:
        p.line([(edge, 1210), (edge, 1244)], GRAY, 2)
        p.line([(start, 1227), (edge, 1227)], GRAY, 2.5, arrow=15)
    p.label(540, 1227, "fatbinDataLength = 7152 B", 33, code=True, limit=526)
    parts = [(228, "文件头", "7f 45 4c 46"), (284, "`.text` · `2160 B`", "hello_world()"),
             (166, "只读数据", ".rodata"), (238, "元数据", ".ascend.meta")]
    x = LEFT
    for i, (width, name, detail) in enumerate(parts):
        ink = WHITE if i == 1 else INK
        p.rect(x, 1268, width, 126, DARK if i == 1 else TINT, r=6)
        p.label(x+width/2, 1303, name, 30, ink, limit=width-12)
        p.label(x+width/2, 1359, detail, 29, ink, code=True, limit=width-12)
        x += width+12


def main():
    p = Page("Device ELF 换了位置，内容不变",
             "Same Device ELF at a Different File Offset", ratio="3:4", title_size=54)
    p.line([(148, 120), (932, 120)], SKY, 5)
    compare(p)
    payload(p)
    p.save(__file__)


if __name__ == "__main__":
    main()
