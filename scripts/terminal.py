"""Render assets/terminal.gif: an animated, CLI-style intro.

Frames are drawn directly with Pillow (no other dependencies):
prompt typing -> rounded welcome box -> shimmering spinner -> pixel night city
drawn in a wave (twinkling stars, flickering windows) -> `whoami` result tree
-> input box, with shooting stars while it idles. The GIF loops forever.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = Path(__file__).resolve().parent / "fonts"
OUT = ROOT / "assets" / "terminal.gif"

S = 2                      # supersampling: GIF is rendered at 2x for crisp text
W, H = 880, 520            # logical size
TICK = 50                  # ms per animation frame

BG = (13, 17, 23)
WIN = (17, 21, 28)
BAR = (22, 27, 34)
BORDER = (48, 54, 61)
FG = (230, 237, 243)
DIM = (139, 148, 158)
FAINT = (88, 96, 105)
LILAC = (185, 162, 255)
PINK = (245, 168, 212)
GREEN = (126, 211, 140)
CYAN = (138, 212, 230)

FONT = ImageFont.truetype(str(FONTS / "JetBrainsMono-Regular.ttf"), 14 * S)
BOLD = ImageFont.truetype(str(FONTS / "JetBrainsMono-Bold.ttf"), 14 * S)
SMALL = ImageFont.truetype(str(FONTS / "JetBrainsMono-Regular.ttf"), 12 * S)
CW = FONT.getlength("M") / S   # logical char width
LH = 22                        # logical line height
X0 = 28

COMMAND = "happy704 --about"
WELCOME = "Welcome to happy704's terminal!"
SUBTITLE = "/about for more  ·  cwd: ~/pave"
INFO = [
    ("name", "Choi Woojun"),
    ("role", "CEO & Full-Stack Developer @ PAVE CO."),
    ("location", "Gimhae, South Korea"),
    ("focus", "game dev / cloud / web"),
]
SPIN_WORDS = "Drawing night sky…"
DONE_WORDS = "Drew night sky"

PX, PGAP = 7, 1             # pixel size, pixel gap (logical)
COLS, ROWS = 103, 11        # scene grid
MOON = (255, 236, 196)
WINDOW = [(255, 214, 140), (245, 168, 212), (190, 220, 255)]

# vertical layout (logical y of each block's top)
Y_PROMPT = 62
Y_BOX = 84
BOX_H = 70
Y_SPIN = Y_BOX + BOX_H + 22
Y_LOGO = Y_SPIN + 18
LOGO_H = ROWS * (PX + PGAP)
Y_INFO = Y_LOGO + LOGO_H + 26
Y_INPUT = Y_INFO + LH * 5 + 8


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


@dataclass
class Pixel:
    col: int
    row: int
    kind: str        # star | bigstar | moon | building | window
    phase: float = 0.0
    color: tuple = (0, 0, 0)


def night_city() -> list[Pixel]:
    """Deterministic pixel skyline: twinkling stars, a crescent moon, lit windows."""
    rng = random.Random(704)
    grid: dict[tuple[int, int], Pixel] = {}

    mc, mr, rad = COLS - 10, 2.6, 3.1   # moon centre / radius (cells)

    # skyline: runs of buildings with varied heights, a few antennas
    col = 0
    while col < COLS:
        width = rng.randint(3, 7)
        height = rng.choice([3, 4, 5, 5, 6, 6, 7, 7, 8, 9])
        shade = mix(WIN, LILAC, rng.uniform(0.16, 0.30))
        if col + width > mc - 6 and col < mc + 6:
            height = min(height, 4)  # keep the moon clear
        for c in range(col, min(COLS, col + width)):
            for r in range(ROWS - height, ROWS):
                inner = col < c < col + width - 1 and r > ROWS - height
                lit = inner and r < ROWS - 1 and rng.random() < 0.32
                if lit:
                    grid[(c, r)] = Pixel(c, r, "window", rng.uniform(0, 6.28), rng.choice(WINDOW))
                else:
                    grid[(c, r)] = Pixel(c, r, "building", 0, shade)
        if height >= 7 and width >= 4 and rng.random() < 0.6:
            mid = col + width // 2
            grid[(mid, ROWS - height - 1)] = Pixel(mid, ROWS - height - 1, "building", 0, shade)
        col += width + rng.choice([0, 0, 1])

    # crescent moon (disc minus offset disc)
    for c in range(mc - 4, mc + 5):
        for r in range(0, 7):
            inside = (c - mc) ** 2 + (r - mr) ** 2 <= rad ** 2
            bite = (c - mc - 1.7) ** 2 + (r - mr + 0.9) ** 2 <= (rad - 0.2) ** 2
            if inside and not bite and (c, r) not in grid:
                grid[(c, r)] = Pixel(c, r, "moon", 0, MOON)

    # stars in the open sky
    for c in range(COLS):
        for r in range(0, 6):
            if (c, r) in grid or abs(c - mc) < 6 and r < 7:
                continue
            roll = rng.random()
            if roll < 0.075:
                grid[(c, r)] = Pixel(c, r, "star", rng.uniform(0, 6.28), mix(FG, LILAC, rng.random() * 0.6))
            elif roll < 0.085 and 1 <= r <= 3 and 1 <= c < COLS - 1:
                grid[(c, r)] = Pixel(c, r, "bigstar", rng.uniform(0, 6.28), (255, 250, 235))
    return list(grid.values())


PIXELS = night_city()


@dataclass
class State:
    typed: int = 0
    cursor: bool = True
    box: float = 0.0          # 0..1 reveal of the welcome box
    box_text: int = 0         # chars of welcome text shown
    spin: int = -1            # spinner tick (-1 hidden)
    spin_done: bool = False
    logo: float = -1.0        # wave progress in ticks (-1 hidden)
    shine: float | None = None
    t: int = 0                # global tick for twinkles
    info: int = 0             # number of info rows visible
    info_chars: int = 0       # chars typed in the current info row
    bullet: bool = False
    input_box: float = 0.0
    frames: list = field(default_factory=list)


class Painter:
    def __init__(self):
        self.img = Image.new("RGB", (W * S, H * S), BG)
        self.d = ImageDraw.Draw(self.img)

    # coordinate helpers (logical -> pixels)
    def rect(self, x0, y0, x1, y1, r=0, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(
            (x0 * S, y0 * S, x1 * S, y1 * S), radius=r * S, fill=fill, outline=outline, width=width * S
        )

    def text(self, x, y, s, color, font=FONT):
        self.d.text((x * S, y * S), s, fill=color, font=font, anchor="ls")

    def line(self, pts, color, width=1.4):
        self.d.line([(x * S, y * S) for x, y in pts], fill=color, width=max(1, round(width * S)), joint="curve")

    def circle(self, cx, cy, r, color):
        self.d.ellipse(((cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S), fill=color)


def star(p: Painter, cx, cy, tick, color):
    """Spinner glyph: a star whose spoke count and size breathe like · ✢ ✳ ✶ ✻ ✽."""
    phases = [(0, 1.5), (4, 3.5), (6, 4.5), (6, 5.5), (8, 6.0), (8, 6.5)]
    seq = phases + phases[-2:0:-1]
    spokes, r = seq[tick % len(seq)]
    if spokes == 0:
        p.circle(cx, cy, r, color)
        return
    rot = tick * 0.18
    for k in range(spokes):
        a = rot + k * math.pi * 2 / spokes
        p.line([(cx, cy), (cx + math.cos(a) * r, cy + math.sin(a) * r)], color, 1.6)
    p.circle(cx, cy, 1.3, color)


def chevron(p: Painter, x, y, color):
    p.line([(x, y - 9), (x + 5, y - 4.5), (x, y)], color, 1.8)


def render(st: State) -> Image.Image:
    p = Painter()
    # window
    p.rect(8, 8, W - 8, H - 8, r=12, fill=WIN, outline=BORDER)
    p.rect(8, 8, W - 8, 40, r=12, fill=BAR)
    p.d.rectangle((9 * S, 28 * S, (W - 9) * S, 40 * S), fill=BAR)
    p.d.line((9 * S, 40 * S, (W - 9) * S, 40 * S), fill=BORDER, width=S)
    for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
        p.circle(28 + i * 20, 24, 6, c)
    title = "happy704 — ~/pave"
    p.text(W / 2 - len(title) * CW * 12 / 14 / 2, 29, title, DIM, SMALL)

    # prompt line
    chevron(p, X0, Y_PROMPT, LILAC)
    cmd = COMMAND[: st.typed]
    head, _, tail = cmd.partition(" ")
    p.text(X0 + 14, Y_PROMPT, head, FG, BOLD)
    if _:
        p.text(X0 + 14 + (len(head) + 1) * CW, Y_PROMPT, tail, CYAN)
    if st.typed < len(COMMAND) or st.box == 0:
        if st.cursor:
            cx = X0 + 14 + len(cmd) * CW
            p.d.rectangle((cx * S, (Y_PROMPT - 13) * S, (cx + CW) * S, (Y_PROMPT + 3) * S), fill=LILAC)

    # welcome box (revealed left -> right)
    if st.box > 0:
        bw = 470
        layer = Painter()
        layer.img.paste(p.img)
        layer.rect(X0, Y_BOX, X0 + bw, Y_BOX + BOX_H, r=8, outline=LILAC, width=1)
        star(layer, X0 + 22, Y_BOX + 26, 22, LILAC)
        shown = WELCOME[: st.box_text]
        layer.text(X0 + 38, Y_BOX + 31, shown, FG, BOLD)
        sub = SUBTITLE[: max(0, st.box_text - len(WELCOME))]
        layer.text(X0 + 38, Y_BOX + 54, sub, DIM, SMALL)
        cut = round((X0 - 2 + (bw + 6) * st.box) * S)
        p.img.paste(layer.img.crop((0, 0, cut, H * S)), (0, 0))

    # spinner / status line
    if st.spin >= 0:
        if st.spin_done:
            p.circle(X0 + 6, Y_SPIN - 5, 4, GREEN)
            p.text(X0 + 20, Y_SPIN, DONE_WORDS, DIM)
            p.text(X0 + 20 + (len(DONE_WORDS) + 1) * CW, Y_SPIN, f"in {st.spin * TICK / 1000:.1f}s", FAINT)
        else:
            star(p, X0 + 6, Y_SPIN - 5, st.spin, PINK)
            hi = (st.spin * 0.7) % (len(SPIN_WORDS) + 8) - 4
            for i, ch in enumerate(SPIN_WORDS):
                glow = max(0.0, 1 - abs(i - hi) / 3)
                p.text(X0 + 20 + i * CW, Y_SPIN, ch, mix(PINK, (255, 240, 250), glow))
            secs = st.spin * TICK // 1000
            p.text(X0 + 20 + (len(SPIN_WORDS) + 1) * CW, Y_SPIN, f"({secs}s · esc to interrupt)", FAINT)

    # pixel night city (drawn in a left -> right wave, then lives on)
    if st.logo >= 0:
        cell = PX + PGAP
        for px in PIXELS:
            start = px.col * 0.6 + (ROWS - px.row) * 0.5
            age = st.logo - start
            if age < 0:
                continue
            grow = min(1.0, age / 3)
            x, y = X0 + px.col * cell, Y_LOGO + px.row * cell
            color = px.color
            if px.kind == "star":
                color = mix(WIN, px.color, 0.45 + 0.55 * round(2 * (0.5 + 0.5 * math.sin((st.t // 3) * 0.75 + px.phase))) / 2)
            elif px.kind == "window":
                flicker = math.sin(st.t * 0.07 + px.phase * 3) > -0.85
                color = px.color if flicker else mix(WIN, LILAC, 0.25)
            color = mix((255, 255, 255), color, grow)
            size = PX * (0.45 + 0.55 * grow)
            off = (PX - size) / 2
            if px.kind == "bigstar":
                tw = round(2 * (0.5 + 0.5 * math.sin((st.t // 3) * 0.6 + px.phase))) / 2
                arm = cell * (0.8 + 0.5 * tw) * grow
                cx, cy = x + PX / 2, y + PX / 2
                glow = mix(WIN, px.color, 0.35 + 0.65 * tw)
                p.line([(cx - arm, cy), (cx + arm, cy)], glow, 1.3)
                p.line([(cx, cy - arm), (cx, cy + arm)], glow, 1.3)
                p.rect(cx - 2, cy - 2, cx + 2, cy + 2, r=1, fill=px.color)
                continue
            p.rect(x + off, y + off, x + off + size, y + off + size, r=1.5, fill=color)
        # shooting star while idling
        if st.shine is not None:
            for k in range(7):
                hc = st.shine - k
                hr = 0.5 + hc * 0.09
                if 0 <= hc < COLS - 14 and hr < 5:
                    a = 1 - k / 7
                    cx = X0 + hc * cell + PX / 2
                    cy = Y_LOGO + hr * cell + PX / 2
                    sz = 2.6 * a + 0.8
                    p.rect(cx - sz, cy - sz, cx + sz, cy + sz, r=sz, fill=mix(WIN, (255, 250, 235), a))

    # whoami tree
    if st.bullet:
        p.circle(X0 + 6, Y_INFO - 5, 4, GREEN)
        p.text(X0 + 20, Y_INFO, "whoami", FG, BOLD)
    for i in range(st.info):
        key, val = INFO[i]
        y = Y_INFO + LH * (i + 1)
        if i == 0:
            p.line([(X0 + 22, y - 14), (X0 + 22, y - 5), (X0 + 32, y - 5)], FAINT, 1.2)
        n = len(key) + 2 + len(val) if i < st.info - 1 else st.info_chars
        k = key[:n]
        v = val[: max(0, n - len(key) - 2)]
        p.text(X0 + 42, y, k, CYAN)
        p.text(X0 + 42 + 10 * CW, y, v, FG)

    # input box
    if st.input_box > 0:
        bw = (W - 2 * X0) * st.input_box
        p.rect(X0, Y_INPUT, X0 + bw, Y_INPUT + 38, r=8, outline=BORDER, width=1)
        if st.input_box >= 1:
            chevron(p, X0 + 14, Y_INPUT + 24, DIM)
            if st.cursor:
                p.d.rectangle(((X0 + 30) * S, (Y_INPUT + 11) * S, (X0 + 30 + CW) * S, (Y_INPUT + 27) * S), fill=FG)
            p.text(X0 + 30 + CW * 1.6, Y_INPUT + 24, 'Try "star this profile"', FAINT)
            hint = "? for shortcuts"
            p.text(X0 + 6, Y_INPUT + 56, hint, FAINT, SMALL)
    return p.img


def build() -> list[tuple[Image.Image, int]]:
    st = State()
    frames: list[tuple[Image.Image, int]] = []

    def emit(ms=TICK):
        frames.append((render(st), ms))
        st.t += max(1, round(ms / TICK))

    # idle prompt, then type the command
    for i in range(6):
        st.cursor = i % 4 < 2
        emit(120)
    st.cursor = True
    for i in range(1, len(COMMAND) + 1):
        st.typed = i
        emit(55)
    emit(350)

    # welcome box draws in, text types fast
    for i in range(1, 9):
        st.box = i / 8
        emit()
    total = len(WELCOME) + len(SUBTITLE)
    for n in range(0, total + 1, 4):
        st.box_text = n
        emit(30)
    st.box_text = total
    emit(250)

    # spinner, then logo wave while spinning
    for t in range(14):
        st.spin = t
        emit()
    for t in range(0, 76):
        st.spin += 1
        st.logo = t * 1.0
        emit()
    st.spin_done = True
    emit(400)

    # whoami tree
    st.bullet = True
    emit(250)
    for i, (key, val) in enumerate(INFO):
        st.info = i + 1
        full = len(key) + 2 + len(val)
        for n in range(0, full + 1, 3):
            st.info_chars = n
            emit(28)
        st.info_chars = full
        emit(90)

    # input box + idle shine
    for i in range(1, 7):
        st.input_box = i / 6
        emit(40)
    for loop in range(2):
        for s in range(-2, COLS - 6, 2):
            st.shine = s
            st.cursor = (s // 12) % 2 == 0
            emit(45)
        st.shine = None
        for i in range(8):
            st.cursor = i % 4 < 2
            emit(150)
    return frames


def save(frames: list[tuple[Image.Image, int]]) -> None:
    # one shared palette avoids flicker between frames
    sample = Image.new("RGB", (frames[0][0].width, frames[0][0].height * 3))
    for i, idx in enumerate([len(frames) // 3, len(frames) * 2 // 3, len(frames) - 30]):
        sample.paste(frames[idx][0], (0, i * frames[0][0].height))
    palette = sample.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    images = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im, _ in frames]
    OUT.parent.mkdir(exist_ok=True)
    images[0].save(
        OUT, save_all=True, append_images=images[1:], duration=[ms for _, ms in frames],
        loop=0, optimize=False, disposal=1,
    )
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB, {len(frames)} frames)")


if __name__ == "__main__":
    save(build())
