"""Mobile SVG and PNG diagrams with identical layout and outlined glyphs."""
from functools import cache
from html import escape
from math import atan2, cos, sin
import os
from pathlib import Path
import subprocess

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

FIGURES = Path(__file__).resolve().parents[2]
FONTS = Path(os.environ.get("FIGURE_FONT_DIR", FIGURES.parents[2] / ".local/figure-fonts"))
WIDTH = 1080
HEIGHTS = {"4:5": 1350, "3:4": 1440, "1:1": 1080, "4:3": 810, "9:16": 1920}
INK, DARK, GRAY, LINE = "#20262C", "#3C4650", "#59636D", "#D7DDE2"
SKY, RED = "#00B0F0", "#C00000"
WHITE = "#FFFFFF"


@cache
def font(name):
    face = TTFont(FONTS / name)
    return face.getGlyphSet(), face.getBestCmap(), face["head"].unitsPerEm


@cache
def glyph(name, char):
    glyphs, cmap, em = font(name)
    item = glyphs[cmap[ord(char)]]
    pen = SVGPathPen(glyphs)
    item.draw(pen)
    bounds = BoundsPen(glyphs)
    item.draw(bounds)
    return item.width, em, pen.getCommands(), bounds.bounds


class Page:
    def __init__(self, title, subtitle=None, *, ratio="4:5", title_size=56, underline=False):
        if not 54 <= title_size <= 60:
            raise ValueError("Use a 54–60 px title")
        self.height = HEIGHTS[ratio]
        self.minimum_size = 28
        self.content = []
        self.defs = {}
        self.rect(0, 0, WIDTH, self.height, WHITE, r=0)
        if subtitle:
            width = self.label(540, 82, title, title_size, bold=True, limit=1000)
            if underline:
                self.line([(540-width/2, 120), (540+width/2, 120)], SKY, 5)
            self.label(540, 151, subtitle, 33, GRAY, medium=True, limit=1000)
        else:
            self.label(540, 67, title, title_size, bold=True, limit=1000)

    def label(self, x, y, value, size, color=INK, *, bold=False, code=False,
              medium=False, align="center", limit=None):
        """Center the ink at y and return the advance width. Backticks mark code."""
        if size < self.minimum_size:
            raise ValueError(f"Label smaller than {self.minimum_size}px: {value}")
        latin = "Inter-700.ttf" if bold else "Inter-500.ttf" if medium else "Inter-400.ttf"
        chinese = "SourceHanSansSC-Bold.otf" if bold else "SourceHanSansSC-Regular.otf"
        runs = value.split("`")
        if len(runs) % 2 == 0:
            raise ValueError(value)
        width = 0
        top, bottom = 0, 0
        pieces = []
        for i, run in enumerate(runs):
            for char in run:
                name = latin if ord(char) in font(latin)[1] else chinese
                if code or i % 2:
                    name = "CascadiaCode-Regular.ttf"
                advance, em, path, bounds = glyph(name, char)
                scale = size / em
                if bounds:
                    key = f"{Path(name).stem}-{ord(char)}"
                    self.defs[key] = path
                    pieces.append(f'<use xlink:href="#{key}" transform="translate({width:.3f} 0) scale({scale} {-scale})"/>')
                    top = max(top, bounds[3] * scale)
                    bottom = min(bottom, bounds[1] * scale)
                width += advance * scale
        left = x - width * {"center": .5, "left": 0, "right": 1}[align]
        baseline = y + (top + bottom) / 2
        if (left < 0 or left + width > WIDTH or baseline - top < 0 or
                baseline - bottom > self.height or (limit and width > limit)):
            raise ValueError(f"Label does not fit: {value} ({width:.1f}px)")
        title = escape("".join(runs))
        self.content.append(f'<g fill="{color}" transform="translate({left:.3f} {baseline:.3f})">'
                            f'<title>{title}</title>{"".join(pieces)}</g>')

        return width

    def pair(self, x, y, zh, en, size=40, sub=31, gap=49, color=INK, muted=GRAY, limit=None):
        self.label(x, y, zh, size, color, bold=True, limit=limit)
        self.label(x, y + gap, en, sub, muted, limit=limit)

    def rect(self, x, y, w, h, fill=WHITE, edge="none", r=16, stroke=3, dash="none"):
        self.content.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" '
                            f'fill="{fill}" stroke="{edge}" stroke-width="{stroke}" stroke-dasharray="{dash}"/>')

    def dot(self, x, y, r, color):
        self.content.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>')

    def line(self, points, color=DARK, stroke=4, dash="none", arrow=0):
        points = list(points)
        if arrow:
            x, y = points[-1]
            a, b = points[-2]
            theta = atan2(y-b, x-a)
            dx, dy = arrow*cos(theta), arrow*sin(theta)
            points[-1] = (x-.8*dx, y-.8*dy)
            self.content.append(f'<path fill="{color}" d="M{x} {y} l{-dx-.52*dy} {-dy+.52*dx} '
                                f'l{1.04*dy} {-1.04*dx} Z"/>')
        coords = " ".join(f"{x},{y}" for x, y in points)
        self.content.append(f'<polyline points="{coords}" stroke="{color}" stroke-width="{stroke}" '
                            f'stroke-dasharray="{dash}" stroke-linejoin="round" fill="none"/>')

    def chip(self, x, y, w, h):
        for i in range(1, 9):
            for edge, sign in [(y, -1), (y+h, 1)]:
                cx = x + i*w/9
                self.line([(cx, edge), (cx, edge+sign*14)], DARK, 7)
        for i in range(1, 6):
            for edge, sign in [(x, -1), (x+w, 1)]:
                cy = y + i*h/6
                self.line([(edge, cy), (edge+sign*14, cy)], DARK, 7)
        self.rect(x, y, w, h, DARK)

    def save(self, script):
        output = FIGURES / "gen/mobile"
        output.mkdir(parents=True, exist_ok=True)
        stem = Path(script).stem
        paths = "".join(f'<path id="{key}" d="{d}"/>\n' for key, d in self.defs.items())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
               f'width="{WIDTH}" height="{self.height}" viewBox="0 0 {WIDTH} {self.height}">\n'
               f'<defs>{paths}</defs>\n' + "\n".join(self.content) + "\n</svg>\n").encode()
        # Rasterize exactly the outlines saved in the companion SVG.
        js = """const sharp = require('sharp');
        sharp(require('node:fs').readFileSync(0)).removeAlpha().png().toBuffer()
          .then(data => process.stdout.write(data)).catch(e => {console.error(e); process.exitCode = 1});"""
        png = subprocess.run(["node", "-e", js], input=svg, stdout=subprocess.PIPE,
                             cwd=FIGURES, check=True).stdout
        (output / f"{stem}.svg").write_bytes(svg)
        (output / f"{stem}.png").write_bytes(png)
        print(f"{stem}: {WIDTH} x {self.height} px")
