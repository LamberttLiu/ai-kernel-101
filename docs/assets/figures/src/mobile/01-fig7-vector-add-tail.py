"""Vector addition: logical data transfers and valid indices in the last block (mobile 3:4)."""
from theme import Page, SKY, RED, INK, DARK, GRAY, WHITE

LENGTH, CAPACITY = 1000, 128
FULL, VALID = divmod(LENGTH, CAPACITY)
OFFSET = FULL * CAPACITY
EXCESS = CAPACITY - VALID

# Palette matching horizontal 01-fig7 tints
SKY_77 = "#C5EFFF"
SKY_55 = "#73D3F7"
SKY_92 = "#EBF9FE"
SKY_39 = "#63CEF6"
RED_LIGHT = "#FAEBEB"
DIVIDER = "#94999F"

# Detail horizontal layout (1080 x 1440 canvas)
AXIS = 106
START, LIMIT, RIGHT = 172, 788, 1034
SAMPLES = (OFFSET, OFFSET + 1, OFFSET + 2, None, LENGTH - 3, LENGTH - 2, LENGTH - 1)
CENTERS = (221, 315, 409, 479, 549, 643, 737)
TILE_W = 86
INVALID_W = 82
INVALID_CENTERS = (841, 981)
INVALID_MID = (INVALID_CENTERS[0] + INVALID_CENTERS[1]) / 2


def ellipsis(p, x, y, color=INK, r=3.5, dx=14):
    for off in (-dx, 0, dx):
        p.dot(x + off, y, r, color)


def bracket(p, left, right, y, dy, color=GRAY, stroke=2.2):
    p.line([(left, y + dy), (left, y), (right, y), (right, y + dy)], color, stroke)


def indexed(p, x, y, name, subscript, color=INK, size=32, subsize=21):
    """Draw mono symbol with subscript, temporarily lowering minimum_size for the subscript only."""
    sub = str(subscript)
    advance = 0.586
    width = (size + len(sub) * subsize) * advance + 2
    p.label(x - width / 2 + size * advance / 2, y - 4, name, size, color, code=True)
    prev = p.minimum_size
    try:
        p.minimum_size = min(prev, subsize)
        p.label(x + width / 2 - len(sub) * advance * subsize / 2, y + 8, sub, subsize, color, code=True)
    finally:
        p.minimum_size = prev


def overview(p):
    ov_left, ov_right = 48, 1032
    gap = 12
    full_w = 237
    row_h = 96
    row_ys = (266, 378)

    bracket(p, ov_left, ov_right, 232, 14, GRAY, 2.2)
    # White mask rect behind the top label
    p.rect(226, 212, 628, 40, WHITE, r=0)
    p.label(540, 232, "`1000` 个元素  ·  每个 Block 最多 `128` 个", 31, INK)

    tail_x, tail_w = None, None
    for i in range(FULL + 1):
        row, col = divmod(i, 4)
        a, b = i * CAPACITY, min((i + 1) * CAPACITY, LENGTH)
        x = ov_left + col * (full_w + gap)
        y = row_ys[row]
        w = full_w if i < FULL else round(full_w * (b - a) / CAPACITY)
        fill = SKY if i == FULL else SKY_77
        p.rect(x, y, w, row_h, fill, r=7)
        p.label(x + w / 2, y + 30, f"Block `{i}`", 32, INK, bold=(i == FULL))
        p.label(x + w / 2, y + 69, f"{a}–{b - 1}", 28, INK if i == FULL else DARK, code=True)
        if i == FULL:
            tail_x, tail_w = x, w

    # Enlarge only actual data of Block 7. Out-of-bounds slots lie outside the wedge.
    y_top, y_bot = row_ys[1] + row_h, 646
    p.content.append(
        f'<polygon points="{tail_x},{y_top} {tail_x + tail_w},{y_top} '
        f'{LIMIT},{y_bot} {START},{y_bot}" fill="{SKY_92}"/>'
    )
    p.line([(tail_x, y_top), (START, y_bot)], SKY_39, 2.0)
    p.line([(tail_x + tail_w, y_top), (LIMIT, y_bot)], SKY_39, 2.0)

    p.label(ov_left, 508, "Block `7`  ·  起始下标  `7 × 128 = 896`", 30, INK, align="left")


def invalid_cells(p, y, h):
    for cx in INVALID_CENTERS:
        p.rect(cx - INVALID_W / 2, y - h / 2, INVALID_W, h, RED_LIGHT, r=6)
        for s in (-1, 1):
            p.line([(cx - 11, y - 11 * s), (cx + 11, y + 11 * s)], RED, 3.6)
    # Round the ends of the red crosses for cleaner appearance
    p.content[-4:] = [
        tag.replace('stroke-linejoin="round"', 'stroke-linecap="round" stroke-linejoin="round"')
        for tag in p.content[-4:]
    ]
    ellipsis(p, INVALID_MID, y, RED, r=3.5, dx=13)


def vector_row(p, y, symbol, description, fill, h=70):
    p.label(AXIS, y, description, 28, INK, limit=120)
    for cx, idx in zip(CENTERS, SAMPLES):
        if idx is None:
            ellipsis(p, cx, y, DARK, r=3.8, dx=14)
            continue
        p.rect(cx - TILE_W / 2, y - h / 2, TILE_W, h, fill, r=6)
        indexed(p, cx, y, symbol, idx, INK, 32, 21)
    invalid_cells(p, y, h)


def transfer_arrows(p, y1, y2):
    for cx, idx in zip(CENTERS, SAMPLES):
        if idx is not None:
            p.line([(cx, y1), (cx, y2)], DARK, 3.0, arrow=15)


def computation(p):
    cy, h = 1006, 82
    p.label(AXIS, cy, "向量加法", 28, INK, limit=120)
    p.rect(START + 6, cy - h / 2, LIMIT - START - 12, h, DARK, r=7)
    mid = (START + LIMIT) / 2
    p.label(mid - 146, cy, "Vector Add", 32, WHITE)
    p.line([(mid - 22, cy - 22), (mid - 22, cy + 22)], DIVIDER, 2.0)
    for dx, sym in ((28, "z"), (130, "x"), (232, "y")):
        indexed(p, mid + dx, cy, sym, "i", WHITE, 34, 22)
    for dx, op in ((79, "="), (181, "+")):
        p.label(mid + dx, cy, op, 32, WHITE, code=True)
    p.label(INVALID_MID, cy, "越界，不读写", 31, RED)


def detail(p):
    # Index header
    y_idx = 682
    p.label(AXIS, y_idx, "下标 `i`", 28, GRAY, limit=120)
    for cx, idx in zip(CENTERS, SAMPLES):
        if idx is None:
            ellipsis(p, cx, y_idx, GRAY, r=3.5, dx=14)
        else:
            p.label(cx, y_idx, str(idx), 29, INK, code=True)
    p.label(INVALID_CENTERS[0], y_idx, str(LENGTH), 29, RED, code=True)
    p.label(INVALID_CENTERS[1], y_idx, str(OFFSET + CAPACITY - 1), 29, RED, code=True)
    ellipsis(p, INVALID_MID, y_idx, RED, r=3.5, dx=13)

    # Red boundary line separating valid and out-of-bounds indices
    p.line([(LIMIT, 646), (LIMIT, 1224)], RED, 4.0)

    vector_row(p, 758, "x", "输入 `x`", SKY_77)
    vector_row(p, 846, "y", "输入 `y`", SKY_55)

    # Input transfer band (881..965) with two-line label
    p.label(AXIS, 906, "搬入", 28, GRAY, limit=120)
    p.label(AXIS, 940, "`x` 和 `y`", 28, GRAY, limit=120)
    transfer_arrows(p, 891, 955)

    computation(p)

    # Output transfer band (1047..1131)
    p.label(AXIS, 1089, "写回 `z`", 28, GRAY, limit=120)
    transfer_arrows(p, 1057, 1121)

    vector_row(p, 1166, "z", "输出 `z`", SKY)

    # Bottom summary brackets and ranges
    for a, b, desc, lo, hi, col in (
        (START + 6, LIMIT - 6, f"`{LENGTH} − {OFFSET} = {VALID}` 个有效元素", OFFSET, LENGTH, INK),
        (LIMIT + 6, RIGHT - 4, f"`{EXCESS}` 个越界位置", LENGTH, OFFSET + CAPACITY, RED),
    ):
        bracket(p, a, b, 1254, -16, col, 2.4)
        p.label((a + b) / 2, 1304, desc, 32 if col == INK else 31, col)
        p.label((a + b) / 2, 1356, f"[{lo}, {hi})", 30 if col == INK else 29, col, code=True)


def main():
    assert OFFSET + VALID == LENGTH and VALID + EXCESS == CAPACITY
    p = Page("从 Block 编号到数据切分：一次向量加法",
             "Vector Addition: Mapping Block Indices to Data Ranges",
             ratio="3:4", title_size=54, underline=True)
    overview(p)
    detail(p)
    p.save(__file__)


if __name__ == "__main__":
    main()
