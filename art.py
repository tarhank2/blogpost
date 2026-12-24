#!/usr/bin/env python3
"""Renders the home page's ASCII animations into static/art/.

    python3 art.py     # only needed after changing an animation

Each one is a tall <pre> of text frames that style.css steps through, 60 columns
by 22 rows a frame. To add one, write a function returning Grids and list it in
PIECES; build.py picks up whatever is in static/art/.
"""
import html
import random
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

W, H = 60, 22
TAU = 2 * pi


class Grid:
    def __init__(self):
        self.c = [[" "] * W for _ in range(H)]
        self.r = [[False] * W for _ in range(H)]

    def put(self, x, y, s, red=False, solid=False):
        """Draw text; spaces are transparent unless solid."""
        for i, ch in enumerate(s):
            if 0 <= x + i < W and 0 <= y < H and (ch != " " or solid):
                self.c[y][x + i], self.r[y][x + i] = ch, red

    def art(self, x, y, text, red=False, solid=False):
        for j, line in enumerate(text.strip("\n").split("\n")):
            self.put(x, y + j, line, red, solid)

    def text(self):
        return "\n".join("".join(row).rstrip() for row in self.c)

    def html(self):
        rows = []
        for chars, reds in zip(self.c, self.r):
            out, run, state = "", "", False
            for ch, red in list(zip(chars, reds)) + [("", None)]:
                if ch == " " and red is not None:
                    red = state
                if red != state:
                    out += f"<b>{html.escape(run, False)}</b>" if state else html.escape(run, False)
                    run, state = "", red
                run += ch
            rows.append(out.rstrip())
        return "\n".join(rows)


def center(g, y, s, red=False, solid=False):
    g.put((W - len(s)) // 2, y, s, red, solid)


def ramp(v, chars):
    return chars[max(0, min(len(chars) - 1, int(v * len(chars))))]


# ------------------------------------------------------------------ 1 butterfly
def butterfly(n=40):
    rnd = random.Random(4)
    bits = [[rnd.choice("0123456789abcdef") for _ in range(W)] for _ in range(H)]
    for f in range(n):
        g, t = Grid(), f / n * TAU
        flap = .60 + .40 * cos(t)
        cy = 10.5 + .9 * sin(t)
        for y in range(H):
            for x in range(W):
                dx = x - 29.5
                u = abs(dx) / (27 * flap)
                v = (y - cy) / 10 + (1 - flap) * u * .45
                best = 9
                for a, b, ra, rb, rot in ((.52, -.42, .55, .40, -.55), (.40, .48, .42, .36, .75)):
                    p, q = u - a, v - b
                    p, q = p * cos(rot) - q * sin(rot), p * sin(rot) + q * cos(rot)
                    best = min(best, hypot(p / ra, q / rb))
                if best > 1:
                    continue
                spot = min(hypot((u - .70) / .13, (v + .52) / .16), hypot((u - .50) / .11, (v - .56) / .14))
                vein = abs(sin(5.5 * atan2(v - .02, u))) < .17
                if best > .84: g.put(x, y, "#")
                elif spot < 1: g.put(x, y, "@" if spot < .55 else "o", True)
                elif vein: g.put(x, y, "\\" if (dx * (v - .02)) > 0 else "/")
                elif best > .68: g.put(x, y, "+")
                else: g.put(x, y, bits[y][x])
        c = round(cy)
        g.art(27, c - 8, "\\    /\n \\  / \n  \\/  ")
        g.put(28, c - 5, "(oo)", solid=True)
        for k in range(-4, 7):
            g.put(28, c + k, "{##}" if k % 2 else "{==}", solid=True)
        g.put(29, c + 7, "\\/")
        yield g


# ------------------------------------------------------------------- 2 snapshot
PC = r"""
 ._______________________________.
 |  ___________________________  |
 | |                           | |
 | |  $ ./target < poc.bin     | |
 | |                           | |
 | |  [*] heap groomed         | |
 | |  [*] slot reclaimed       | |
 | |  [*] here we go_          | |
 | |                           | |
 | |___________________________| |
 |  vm-1f            [o]  (|||)  |
 '-------------.   .-------------'
         ______|___|______
        /_________________\
"""


def snapshot():
    rnd = random.Random(11)
    cells = []
    for j, line in enumerate(PC.strip("\n").split("\n")):
        for i, ch in enumerate(line):
            if ch != " ":
                x, y = 13 + i, 3 + j
                a = atan2((y - 9) * 2, x - 29.5) + rnd.uniform(-.5, .5)
                s = rnd.uniform(6, 44)
                cells.append((x, y, ch, cos(a) * s, sin(a) * s * .5, rnd.random()))

    def scene(p, status, red=False, tag=""):
        g = Grid()
        for x, y, ch, vx, vy, k in cells:
            e = 1 - (1 - p) ** 2.4
            c = ch if p < .12 + k * .5 else "*" if p < .3 + k * .5 else rnd.choice("+x'.") if p < .8 else "."
            g.put(round(x + vx * e), round(y + vy * e + 5 * p * p), c, 0 < p < .15 + .35 * k)
        g.put(2, H - 1, status, red, True)
        g.put(W - 2 - len(tag), H - 1, tag, solid=True)
        return g

    for i in range(16): yield scene(0, "guest: running", tag="snapshot #1 saved")
    for i in range(3): yield scene(.03, "guest: SIGSEGV", True)
    for i in range(24): yield scene((i + 1) / 24, "guest: SIGSEGV", True)
    for i in range(5): yield scene(1, "guest: gone")
    for i in range(20): yield scene(1 - (i + 1) / 20, "guest: restoring", tag="<<" if i % 4 < 2 else "<< rewind")
    for i in range(8): yield scene(0, "guest: running", tag="what crash?")


# ----------------------------------------------------------------------- 3 fire
FINE = r"""
   /\_____/\
  /  o   o  \
 (  =  w  =  )       .-----------.
  \    -    /        |  prod-01  |
  /         \   c[_] |  (x)  (x) |
 |  |     |  |_______|___________|
 |__|_____|__|____________________|
"""


def fire(n=40):
    rnd = random.Random(3)
    drift = [[[rnd.choice((-1, 0, 0, 1)) for _ in range(W)] for _ in range(H)] for _ in range(n)]
    cool = [[[rnd.random() for _ in range(W)] for _ in range(H)] for _ in range(n)]
    heat = [[0.0] * W for _ in range(H)]
    for f in range(3 * n):
        k, new = f % n, [[0.0] * W for _ in range(H)]
        for x in range(W):
            edge = abs(x - 29.5) / 29.5
            new[H - 1][x] = (.62 + .55 * edge) * (.8 + .3 * cool[k][H - 1][x])
        for y in range(H - 1):
            for x in range(W):
                sx = min(W - 1, max(0, x + drift[k][y][x]))
                new[y][x] = max(0, heat[y + 1][sx] - .105 * cool[k][y][x])
        heat = new
        if f < 2 * n:
            continue
        g = Grid()
        for y in range(H):
            for x in range(W):
                v = heat[y][x]
                if v > .06:
                    g.put(x, y, ramp(v, " .':;*xo%#@"), v < .8)
        g.art(12, 14, "\n".join(
            l[:len(l) - len(l.lstrip())] + l.lstrip().replace(" ", "\u00a0") for l in FINE.strip("\n").split("\n")))
        if k % 20 in (0, 1):
            g.put(17, 15, "-\u00a0\u00a0\u00a0-")
        for i in range(3):
            g.put(30 + (k // 5 + i) % 2, 17 - i, "~")
        bubble = [".------------------.", "|  this is fine.   |", "'--.  .------------'", "   |/"]
        for j, l in enumerate(bubble):
            g.put(21, 9 + j, l, solid=j < 3)
        yield g


# ------------------------------------------------------------------------ 4 cat
def cat():
    log = ["$ ./exploit", "Segmentation fault", "$ ./exploit", "Segmentation fault", "$ vim exploit.c",
           "$ ./exploit", "Segmentation fault", "$ sudo meow", "[sudo] password: ****", "root@prod:~# "]
    frames, shown = [], []

    def scene(lines, tick, mood):
        g = Grid()
        g.art(1, 1, "." + "-" * 28 + ".\n" + ("|" + " " * 28 + "|\n") * 12 + "'" + "-" * 28 + "'")
        for j, l in enumerate(lines[-11:]):
            g.put(3, 2 + j, l, l.startswith("Seg") or l.startswith("root"))
        eyes = {"type": "o     o", "blink": "-     -", "mad": ">     <", "win": "^     ^"}[mood]
        ear = "/\\" if tick % 9 else "/|"
        g.art(34, 4, rf"""
    {ear}_______/\
   /           \
  |   {eyes}   |
 =|      Y      |=
 =|    '-^-'    |=
   \           /
    )         (
   /           \
""")
        up = tick % 2 if mood != "win" else 2
        g.put(36, 12, "(_)" if up != 1 else "   ")
        g.put(48, 12, "(_)" if up != 0 else "   ")
        g.art(32, 13, r"""
 .-------------------.
 |                   |
 |      ( x_x )      |
 |                   |
 '-------------------'
/_____________________\
""", solid=True)
        if mood != "win":
            g.put(36 if up else 49, 11, "tap", True)
        if mood == "win":
            g.art(36, 0, ".-----------.\n|  i'm in.  |\n'---. .-----'\n     V")
        g.put(2, 20, "attempts: %d" % sum(l.startswith("Seg") for l in lines))
        return g

    tick = 0
    for line in log:
        typed = line.startswith("$")
        steps = range(2, len(line) + 1, 2) if typed else [len(line)]
        for k in steps:
            frames.append(scene(shown + [line[:k] + "_"], tick, "type")); tick += 1
        shown.append(line)
        if line.startswith("Seg"):
            for _ in range(5): frames.append(scene(shown, 1, "mad"))
        elif not typed:
            for _ in range(3): frames.append(scene(shown, 1, "blink"))
    for i in range(22):
        frames.append(scene(shown[:-1] + [shown[-1] + ("_" if i % 6 < 3 else "")], i, "win"))
    return frames


# ---------------------------------------------------------------------- 5 skull
def skull(n=64):
    words = "HACK THE PLANET"
    rnd = random.Random(8)
    for f in range(n):
        g, t = Grid(), f / n * TAU
        talking = f < 46
        jaw = (0, 1, 2, 1)[f % 4] if talking else 0
        lx, ly = cos(t) * .75, -.45
        glitch = f in (22, 23, 47, 48)

        def shade(nx, ny):
            nz = max(0, 1 - nx * nx - ny * ny) ** .5
            return max(.06, nx * lx + ny * ly + nz * .62)

        for y in range(H):
            for x in range(W):
                dx, dy = (x - 29.5) / 2, y - 7
                head = hypot(dx / 9, dy / 7) < 1
                cheek = abs(dx) < 6.2 - max(0, dy - 6) * .5 and 3 < dy < 8
                jy = y - 15 - jaw
                jawbone = abs(dx) < 5.6 - max(0, jy) * .8 and 0 <= jy < 4
                if not (head or cheek or jawbone):
                    continue
                eye = min(hypot((dx - 3.7) / 2.5, (dy - 1) / 2), hypot((dx + 3.7) / 2.5, (dy - 1) / 2))
                nose = 3 < dy < 6 and abs(dx) < (dy - 2.6) * .42
                if eye < 1 or nose:
                    continue
                if dy == 7 or jy == 0 and jawbone:
                    if abs(dx) < 4.6:
                        g.put(x, y, "|" if x % 3 == 0 else "#"); continue
                v = shade(dx / 9.4, dy / 8 if not jawbone else .55 + jy * .1)
                if eye < 1.28: v *= .45
                g.put(x, y, ramp(v, ".,:;i1tfLG08@"))
        ex = round(1.3 * cos(t))
        for cx in (22, 36):
            g.put(cx + ex, 8, "(@)" if f % 32 > 1 else "---", True)
        said = words[:f // 3 + 1] if talking else words
        g.put(22, H - 1, said + ("_" if f % 8 < 4 else ""), f >= 46, True)
        if glitch:
            for y in rnd.sample(range(1, 18), 7):
                k = rnd.choice((-6, -4, 3, 5))
                g.c[y] = g.c[y][k:] + g.c[y][:k]
                g.r[y] = [True] * W
        yield g


# ---------------------------------------------------------------------- 6 ghost
def ghost(n=72):
    word = "DEADBEEF"
    for f in range(n):
        g, t = Grid(), f / n * TAU
        cx, cy = 31 + 13 * sin(t), 7 + 1.6 * sin(2 * t)
        g.art(21, 14, r"""
     .-------.
   .'         '.
  /   R . I . P  \
 |               |
 |   free(ptr)   |
 |               |
""", solid=False)
        g.put(0, 20, "_" * 21 + "|_______________|" + "_" * 22)
        for i, x in enumerate((4, 11, 15, 44, 50, 55)):
            g.put(x, 19, "\\|/" if (f // 9 + i) % 2 else "\\|,")
        g.put(6, 21, "0x7f1c0de0  the object is gone. the pointer isn't.")
        for y in range(H):
            for x in range(W):
                dx, dy = (x - cx) / 2, y - cy
                hem = 5 + .9 * sin(x * .9 + 3 * t)
                if not (hypot(dx / 5, dy / 5) < 1 if dy < 0 else abs(dx) < 5 + dy * .1 and dy < hem):
                    continue
                g.put(x, y, word[(x + y * 3 + f // 3) % 8])
        look = round(1.4 * cos(t))
        ix, iy = round(cx), round(cy)
        for ox in (-5, 2):
            g.put(ix + ox, iy - 2, "    ", solid=True)
            g.put(ix + ox, iy - 1, "    ", solid=True)
            if f % 36 > 2:
                g.put(ix + ox + 1 + (look > 0), iy - 1, "@@", True)
        g.put(ix - 1, iy + 1, "  " if f % 24 < 12 else "()", solid=True)
        side = cos(t) < 0
        label = "ptr -->" if side else "<-- ptr"
        g.put(ix - 19 if side else ix + 12, iy, label, True)
        yield g


# ----------------------------------------------------------------------- 7 rain
FONT = {"P": ["####.", "#...#", "####.", "#....", "#...."], "W": ["#...#", "#...#", "#.#.#", "##.##", "#...#"],
        "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#"], "E": ["#####", "#....", "####.", "#....", "#####"],
        "D": ["####.", "#...#", "#...#", "#...#", "####."]}


def rain(n=88):
    rnd = random.Random(2)
    word, mask = "PWNED", set()
    for i, ch in enumerate(word):
        for j, row in enumerate(FONT[ch]):
            for k, v in enumerate(row):
                if v == "#":
                    for a in range(2):
                        for b in range(2):
                            mask.add((1 + i * 12 + k * 2 + a, 6 + j * 2 + b))
    cols = [(rnd.choice((1, 1, 2)), rnd.randrange(44), rnd.randrange(8, 17)) for _ in range(W)]
    glyphs = "0123456789abcdef$%&*+=<>?{}[]"
    noise = [[rnd.choice(glyphs) for _ in range(W)] for _ in range(H)]
    for f in range(n):
        g = Grid()
        glow = max(0, sin(pi * (f / n * 1.5 - .3)))
        for x, (speed, off, tail) in enumerate(cols):
            head = (f * speed + off) % 44
            for y in range(H):
                d = (head - y) % 44
                ch = glyphs[(glyphs.index(noise[y][x]) + d) % len(glyphs)]
                if (x, y) in mask and noise[y][x] and (x * 7 + y * 13) % 17 / 17 < glow * 1.3:
                    g.put(x, y, ch if d else "@", True)
                elif glow > .45 and 4 < y < 17:
                    continue
                elif d < tail * .55:
                    g.put(x, y, ch)
                elif d < tail:
                    g.put(x, y, ":" if d < tail * .8 else ".")
        yield g


# ---------------------------------------------------------------------- 8 donut
def donut(n=72):
    for f in range(n):
        g = Grid()
        A, B = 1.05 + .55 * sin(f / n * TAU), f / n * TAU
        ca, sa, cb, sb = cos(A), sin(A), cos(B), sin(B)
        z = [[0.0] * W for _ in range(H)]
        for i in range(110):
            th = i / 110 * TAU
            ct, st = cos(th), sin(th)
            for j in range(300):
                ph = j / 300 * TAU
                cp, sp = cos(ph), sin(ph)

                def spin(x, y, zz):               # own axis, then tilt, then roll
                    y, zz = y * ca - zz * sa, y * sa + zz * ca
                    return x * cb - y * sb, x * sb + y * cb, zz
                r = 2 + ct
                x, y, d = spin(r * cp, r * sp, st)
                nx, ny, nz = spin(ct * cp, ct * sp, st)
                inv = 1 / (d + 6.5)
                px, py = int(29.5 + 44 * x * inv), int(10.7 - 21.5 * y * inv)
                if 0 <= px < W and 0 <= py < H and inv > z[py][px]:
                    z[py][px] = inv
                    light = max(0, (ny * .6 - nz * .75 - nx * .3))
                    icing = -st > .05 + .25 * sin(7 * ph)
                    sprinkle = icing and (i * 7 + j * 3) % 41 < 3
                    ch = "%" if sprinkle else ramp(light, ".,-~:;=!*#$@")
                    g.c[py][px], g.r[py][px] = ch, icing and not sprinkle
        yield g


# ------------------------------------------------------------------ 9 hollywood
def hollywood(n=80):
    rnd = random.Random(6)
    hexes = ["".join(rnd.choice("0123456789ABCDEF") for _ in range(24)) for _ in range(n)]
    real = ["$ ./build-webkit --debug", "[  1%] Building JSC", "[  1%] Building JSC", "[  1%] Building JSC",
            "[  1%] still 1%", "warning: 4,096 warnings", "[  2%] !!!", "error: missing ';'", "$ sleep"]
    for f in range(n):
        g = Grid()
        for x, name in ((0, " HOLLYWOOD "), (31, " REALITY ")):
            g.art(x, 0, "." + "-" * 27 + ".\n" + ("|" + " " * 27 + "|\n") * 19 + "'" + "-" * 27 + "'")
            g.put(x + 8, 0, name)
        for j in range(12):
            g.put(2, 2 + j, hexes[(f + j) % n])
        p = min(1, f / 48)
        g.put(2, 15, "HACKING MAINFRAME")
        g.put(2, 16, "[" + ("#" * round(p * 18)).ljust(18, ".") + f"]{int(p * 100):4d}%")
        if f >= 50 and f % 6 < 4:
            g.art(2, 5, ".=======================.\n|                       |\n|    ACCESS  GRANTED    |\n|                       |\n'======================='", True, True)
        elif f < 50:
            g.put(2, 18, "BYPASSING FIREWALL " + "|/-\\"[f % 4])
        shown = min(len(real), 1 + f // 8)
        for j, l in enumerate(real[:shown]):
            g.put(33, 2 + j, l, l.startswith("error"))
        if f % 8 < 4:
            g.put(33, 2 + shown, "_")
        g.put(33, 15, r"  ( -_-)   c[_]")
        g.put(33, 16, r"  /|   |\_____")
        minutes = 2 * 60 + 14 + f * 2
        g.put(33, 18, f"{minutes // 60:02d}:{minutes % 60:02d} am   coffee: {1 + f // 14}")
        yield g


# ------------------------------------------------------------------------ 10 neo
RABBIT = (r"""
         __  __
        / / / /
       / /_/ /
      /      \
  .--'     o  \
 /            _)
O|   \    __.'
  \_  )__/ /
   (____(_/
""", r"""
      __  __
      \ \ \ \
       \ \_\ \
  .-----'     \
 /          o  \
O|             _)
 /  /-----.  .'
/__/       \ \_
            \__)
""")


def see_through(art):
    """Make a sprite's inside opaque while the space around it stays clear."""
    return "\n".join(l[:len(l) - len(l.lstrip())] + l.lstrip().replace(" ", "\u00a0")
                     for l in art.strip("\n").split("\n"))


def neo():
    rnd = random.Random(1999)
    drops = [(rnd.randrange(44), rnd.choice((1, 1, 2)), rnd.randrange(5, 12)) for _ in range(W)]
    frames = []

    def scene(text, cursor=True, rain=0.0, red=False, shake=0):
        g, f = Grid(), len(frames)
        for x, (off, speed, tail) in enumerate(drops):
            if (x * 37 % 100) / 100 >= rain:
                continue
            for y in range(H):
                d = (f * speed + off - y) % 44
                if d < tail:
                    g.put(x, y, "01"[(x + y * y + f // 6) % 2] if d < tail * .6 else ".")
        if text is not None:
            g.put(2 + shake, 1, " " + text + ("\u2588" if cursor else " ") + " ", red, True)
        frames.append(g)
        return g

    def say(text, hold, slow=1):
        for k in range(len(text) + 1):
            for _ in range(slow): scene(text[:k])
        for i in range(hold): scene(text, i % 8 < 4)

    for i in range(8): scene("", i % 8 < 4)
    say("Wake up, Neo...", 16, 2)
    say("The Matrix has you...", 14)
    say("Follow the white rabbit.", 6)
    for i in range(40):
        g = scene("Follow the white rabbit.", i % 8 < 4, min(.5, i / 24))
        hop = i % 10 / 10
        g.art(round(-17 + i * 2), 12 - round(4.5 * sin(pi * hop)), see_through(RABBIT[.15 < hop < .75]))
    for i in range(4): scene("", True, .5 - i * .12)
    for i in range(20):
        scene("Knock, knock, Neo.", False, 0, True, (0, 2, -1, 1)[i % 4] if i % 10 < 4 else 0)
    for i in range(4): scene(None)
    return frames


# --------------------------------------------------------------- 11 rabbit hole
def hole(n=48):
    rnd = random.Random(12)
    bits = [[rnd.choice("0123456789abcdef") for _ in range(24)] for _ in range(8)]
    for f in range(n):
        g, t = Grid(), f / n
        for y in range(H):
            for x in range(W):
                px, py = (x - 29.5) / 2, y - 10.5
                far = 1 / (1 + hypot(px, py) * .35)           # the far end sways
                px, py = px - 5 * far * sin(TAU * t), py - 2.5 * far * cos(TAU * t)
                r = hypot(px, py)
                if r < 1.3:
                    continue
                u = 13 / r + t * 8
                v = (atan2(py, px) / TAU * 24 + 5 / r + 48) % 24
                ring, lane = int(u) % 8, int(v)
                if u % 1 < .16:
                    g.put(x, y, "#" if r > 6 else "+" if r > 3 else ".", ring % 4 == 0)
                elif (ring + lane) % 2:
                    g.put(x, y, bits[ring][lane] if r > 3.4 else ":", ring % 4 == 0)
                elif r > 9:
                    g.put(x, y, ".")
        yield g


# -------------------------------------------------------------------- 12 globe
LAND = [(50, -100, 20, 30), (64, -110, 9, 48), (23, -102, 9, 8), (73, -42, 10, 16), (-6, -60, 15, 17),
        (-26, -64, 16, 9), (-43, -70, 12, 5), (16, 8, 18, 26), (-12, 25, 23, 14), (50, 14, 11, 20), (64, 22, 7, 14),
        (57, 90, 17, 58), (34, 98, 15, 27), (20, 78, 13, 8), (26, 48, 12, 12), (12, 104, 10, 6), (-3, 115, 5, 19),
        (37, 138, 7, 5), (-25, 134, 11, 20), (-85, 0, 14, 400)]


def globe(n=72):
    def vec(lat, lon):
        a, b = lat * pi / 180, lon * pi / 180
        return cos(a) * sin(b), sin(a), cos(a) * cos(b)

    hosts = [vec(*p) for p in ((38, -77), (52, 5), (-23, -46), (36, 138), (55, 37), (1, 104), (-33, 151), (37, -122), (6, 3))]
    links = [(0, 1), (4, 0), (3, 7), (2, 8), (5, 6), (1, 5), (7, 2), (8, 1), (5, 3)]
    for f in range(n):
        g, spin = Grid(), f / n * TAU
        cs, ss = cos(spin), sin(spin)
        turn = lambda p: (p[0] * cs + p[2] * ss, p[1], p[2] * cs - p[0] * ss)
        for y in range(H):
            for x in range(W):
                nx, ny = (x - 29.5) / 20.5, (10.5 - y) / 10.2
                if nx * nx + ny * ny > 1:
                    continue
                nz = (1 - nx * nx - ny * ny) ** .5
                gx, gz = nx * cs - nz * ss, nx * ss + nz * cs
                from_eq, lon = atan2(ny, hypot(gx, gz)) * 180 / pi, atan2(gx, gz) * 180 / pi
                land = any(((from_eq - a) / c) ** 2 + (((lon - b + 180) % 360 - 180) / d) ** 2 < 1 for a, b, c, d in LAND)
                light = max(0, -.45 * nx + .35 * ny + .82 * nz)
                if land: g.put(x, y, ramp(light, ":;=+*#%@"))
                elif nz < .22: g.put(x, y, ".")
                elif light > .5 and (x + 2 * y) % 4 == 0: g.put(x, y, ".")
        for k, (a, b) in enumerate(links):
            p, q = hosts[a], hosts[b]
            head = (f / n * 3 + k / len(links)) % 1 * 1.5
            for i in range(41):
                s = i / 40
                if not head - .5 < s < head:
                    continue
                m = [p[j] * (1 - s) + q[j] * s for j in range(3)]
                size = hypot(*m) / (1 + .28 * sin(pi * s))
                vx, vy, vz = turn([c / size for c in m])
                if vz > 0 or vx * vx + vy * vy > 1:
                    g.put(round(29.5 + vx * 20.5), round(10.5 - vy * 10.2), "@" if head - s < .04 else "o" if head - s < .25 else "'", True)
        yield g


# ----------------------------------------------------------------- 13 overflow
def overflow():
    slots = [("return addr", "0x0000000000401337"), ("saved rbp", "0x00007ffe1f2e3d40"), ("canary", "// TODO: enable it"),
             ("buf[48]", ""), ("buf[32]", ""), ("buf[16]", ""), ("buf[0]", "")]
    width, frames = 18, []

    def scene(filled, note="", flash=False, stream=True):
        g, f = Grid(), len(frames)
        g.put(2, 0, "gets(buf);", True)
        g.put(14, 0, "// it's fine, who types more than 64 chars?")
        for i, (name, value) in enumerate(slots):
            y, k = 2 + i * 2, min(width, max(0, filled - (len(slots) - 1 - i) * width))
            g.put(18, y, "+" + "-" * 13 + "+" + "-" * (width + 2) + "+")
            hot = i < 3 and k > 0
            g.put(18, y + 1, "| " + name.ljust(12) + "| " + " " * (width + 1) + "|")
            g.put(34, y + 1, value[k:].rjust(width) if value else "")
            g.put(34, y + 1, "A" * k, hot and (f % 4 < 2 or not flash))
            if stream and 0 <= filled - (len(slots) - 1 - i) * width < width:
                for x in range(1, 16):
                    if (x - f) % 4 < 3: g.put(x, y + 1, "A")
                g.put(16, y + 1, ">")
        g.put(18, 16, "+" + "-" * 13 + "+" + "-" * (width + 2) + "+")
        g.put(18, 18, note, True)
        frames.append(g)
        return g

    for _ in range(8): scene(0, stream=False)
    for k in range(0, 7 * width + 1, 2):
        rows = k // width
        scene(k, "" if rows < 4 else "uh oh" if rows < 5 else "that was the frame pointer" if rows < 6 else "that was the way home")
    for i in range(12): scene(7 * width, "rip = 0x4141414141414141", True, False)
    for i in range(20):
        g = scene(7 * width, "rip = 0x4141414141414141", True, False)
        g.put(18, 20, "$ whoami"[:2 + i])
        if i > 9: g.put(30, 20, "root", True)
    return frames


# ------------------------------------------------------------------- 14 coffee
MUG = r"""
 .=============================.
 |'---------------------------'|____
 |                             |___ \
 |   while (awake) {           |   \ \
 |       coffee();             |    | |
 |       bugs++;               |    | |
 |   }                         |   / /
 |                             |__/ /
 |                             |___/
  \                           /
   '-------------------------'
 '================================='
"""


def coffee(n=60):
    for f in range(n):
        g, t = Grid(), f / n * TAU
        for y in range(10):
            up = (9 - y) / 9
            for x in range(W):
                v = 0
                for k, base in enumerate((19, 26, 33)):
                    mid = base + (1 + 4 * up) * sin(up * 5 - 2 * t + k * 2.1) + 2 * up * sin(up * 9 - 3 * t + k)
                    puff = .65 + .35 * sin(up * 11 - 4 * t + k * 1.7)
                    v += (1.05 - up) * puff * 2.718 ** (-((x - mid) / (1.1 + 2.2 * up)) ** 2)
                if v > .1:
                    g.put(x, y, ramp(min(.99, v), " .':~(s$8"))
        g.art(10, 10, MUG)
        for x in range(13, 39):                              # the surface shimmers
            g.put(x, 11, "~" if sin(x * .7 + 2 * t) > 0 else "-", True)
        g.put(27, 15, f"bugs = {99 + f // 6}" if f % 30 < 24 else "", True)
        yield g


# ---------------------------------------------------------- 15 morris worm, 1988
def morris():
    frames, step = [], 9
    start = (5, 0)                                          # released at MIT, top right
    nodes = {(c, r): abs(c - start[0]) + abs(r - start[1]) for c in range(6) for r in range(3)}
    notes = [(0, "2 nov 1988, 8:30 pm. released from MIT."), (20, "sendmail. fingerd. rsh. weak passwords."),
             (42, "already infected? 1 time in 7, copy anyway."), (68, "every machine is now very busy."),
             (92, "~6,000 hosts, a guess: 10% of 60,000."), (116, "first felony conviction under the CFAA.")]
    for f in range(144):
        g = Grid()
        g.put(2, 0, "the internet, 1988", solid=True)
        for (c, r), dist in nodes.items():
            x, y, hit = 2 + c * 10, 2 + r * 6, f >= dist * step + 4
            if c < 5: g.put(x + 7, y + 1, "...")
            if r < 2:
                for k in range(3): g.put(x + 3, y + 3 + k, ":")
            copies = min(99, 1 + max(0, f - dist * step - 14) ** 2 // 55) if hit else 0
            shake = (f + c) % 2 if copies > 40 else 0
            face = f"x{copies}".center(5) if copies > 1 else " ~~~ " if hit else (" vax " if (c + r) % 2 else "sun-3")
            for j, l in enumerate((".-----.", "|" + face + "|", "'-----'")):
                g.put(x + shake, y + j, l, hit, True)
            # the worm itself, crawling in from an infected neighbour
            t = f - (dist - 1) * step - 4
            if dist and 0 <= t < step:
                if c < 5:
                    g.put(x + 10 - t // 2, y + 1, "@~~"[:3] if t % 2 else "@-~", True)
                else:
                    g.put(x + 3, y - 3 + min(2, t // 3), "@", True)
        note = [n for at, n in notes if f >= at][-1]
        since = f - max(at for at, n in notes if f >= at)
        g.put(2, 20, note[:since * 3] + ("_" if f % 8 < 4 else ""))
        frames.append(g)
    return frames


# ------------------------------------------------------------- 16 darksword, 2025
def darksword():
    layers = [(8, "JavaScriptCore", "CVE-2025-43529", "18.7.3, 26.2"), (11, "dyld (PAC)", "CVE-2026-20700", "26.3"),
              (14, "GPU process", "CVE-2025-14174", "18.7.3, 26.2"), (17, "mediaplaybackd", "CVE-2025-43510", "18.7.2, 26.1"),
              (20, "kernel", "CVE-2025-43520", "18.7.2, 26.1")]
    rnd = random.Random(18)
    path = [4 + .5 * sin(i / 14 * TAU) for i in range(14)]
    for y, *_ in layers:                                    # each layer: pull back, strike, rest
        a = path[-1]
        path += [a - .5, a - .9, a - 1] + [a + (y + 1 - a) * k for k in (.5, 1)] + [y + 1] * 7
    path += [21] * 34
    for f, tip in enumerate(path):
        g, tip, end = Grid(), round(tip), f - (len(path) - 34)
        for i, (y, name, cve, fix) in enumerate(layers):
            cut = tip > y
            left, right = f"== {name} ".ljust(25, "="), f" {'fixed ' + fix if end > 6 + i * 3 else cve} ==".rjust(25, "=")
            g.put(0, y, left + "=" * 10 + right)
            if cut:
                g.put(25, y, " " * 10, solid=True)
                g.put(23, y, "=\\", True); g.put(35, y, "/=", True)
                age = f - next(k for k, p in enumerate(path) if round(p) > y)
                for _ in range(max(0, 10 - 2 * age)):
                    g.put(rnd.randrange(18, 42), y + rnd.randrange(-2, 2), rnd.choice("*'.,+"), True)
        for k in range(16):                                 # blade, from the tip up
            y = tip - k
            blade = ["\\ /", "\\|/"][k] if k < 2 else "|:|"
            shine = (f * 2 - k) % 40 < 2
            g.put(28, y, "|#|" if shine and k > 1 else blade, end >= 0 and end < 6, True)
        h = tip - 16
        g.put(21, h, "<=======#=======>", solid=True)
        for k in range(1, 5): g.put(28, h - k, "{X}" if k % 2 else "{=}", solid=True)
        g.put(27, h - 5, "(@@@)", True)
        if h < 3:
            g.put(0, 3, "DARKSWORD"); g.put(0, 4, "seen since nov 2025")
            g.put(44, 3, "iOS 18.4 - 18.7"); g.put(44, 4, "5 of its 6 CVEs" if end < 6 else "update.", end >= 6)
        yield g


# ---------------------------------------------------------------- 17 coruna, 2025
BIRD = ("  .-.\n ( o>\n /))|\n//_/\n  ^^", "  .-.\n=(( o>\n \\))|\n//_/\n  ^^")
FLY = ("\\\\  .-.\n \\\\( o>\n==))_)\n", "    .-.\n==_( o>\n //))_)\n//")


def coruna():
    flock = [("buffout", "13-15.1.1"), ("jacurutu", "15.2-15.5"), ("bluebird", "15.6-16.1.2"),
             ("terrorbird", "16.2-16.5.1"), ("cassowary", "16.6-17.2.1")]
    dial = [("13.0", 0), ("14.4", 0), ("15.1", 0), ("15.2", 1), ("15.5", 1), ("15.6", 2), ("16.1", 2),
            ("16.2", 3), ("16.5", 3), ("16.6", 4), ("17.0", 4), ("17.2.1", 4)]
    for f in range(132):
        g, k = Grid(), min(len(dial) - 1, max(0, f - 8) // 6)
        gone = f - 92
        ver, pick = dial[k]
        g.put(0, 0, "CORUNA"); g.put(24, 0, "5 chains, 23 exploits, iOS 13-17.2.1")
        locked = f >= 84
        g.art(20, 2, ".------------------.\n|                  |\n|                  |\n'------------------'")
        g.put(22, 3, "visitor: iPhone"); g.put(22, 4, "Lockdown Mode: on" if locked else f"iOS {ver}", locked)
        g.put(0, 15, ("(=)-" * 15)[:59])
        for i, (name, span) in enumerate(flock):
            x, on = 1 + i * 12, i == pick and f >= 8 and not locked
            if gone < i * 2:
                g.art(x + 1, 10 - (on and f % 6 < 2), BIRD[on and f % 4 < 2], on)
                if locked: g.put(x + 4, 8, "?!", True)
            else:
                t = gone - i * 2
                g.art(round(x + t * 1.8), round(9 - t * .75), FLY[t // 2 % 2])
            g.put(x, 17, name, on); g.put(x, 18, span, on)
        if 8 <= f < 80:
            bx = 1 + pick * 12 + 5
            for s in range(3): g.put(round(30 + (bx - 30) * ((f + s * 2) % 6 / 6)), 6 + ((f + s * 2) % 6) // 2, "v", True)
        note = ("a bird for every version." if f < 84 else "// if (lockdown) bail_out();" if f < 110 else "not effective on current iOS. so, update.")
        g.put(0, 21, note, f >= 110)
        yield g


# ------------------------------------------------------------ 18 heartbleed, 2014
def heartbleed(n=64):
    rnd = random.Random(160)
    leaks = ["user=admin", "-----BEGIN", "password=hunter2", "cookie: sid=", "session_key", "3f9a0c77e1", "dear diary,"]
    bits = [[rnd.choice("0123456789abcdef") for _ in range(W)] for _ in range(H)]
    drips = [(rnd.randrange(-13, 14), rnd.randrange(16), leaks[i % len(leaks)]) for i in range(11)]
    for f in range(n):
        g, beat = Grid(), f % 16 / 16
        size = 1 + .11 * (max(0, 1 - abs(beat - .1) / .1) + .6 * max(0, 1 - abs(beat - .34) / .1))
        inside = lambda x, y, s: (lambda u, v: (u * u + v * v - 1) ** 3 - u * u * v ** 3)((x - 29.5) / (13.5 * s), (7.6 - y) / (6.3 * s))
        for dx, off, leak in drips:                         # memory leaking out, letter by letter
            t = (f + off * 4) % 32
            for j, ch in enumerate(leak):
                y = 9 + t // 2 + j - len(leak) // 2
                if 9 < y < 19: g.put(30 + dx, y, ch, True)
        for y in range(H):
            for x in range(W):
                if inside(x, y, size) < 0:
                    rim = inside(x, y, size * .84) > 0
                    g.put(x, y, "#" if rim else bits[(y + f // 4) % H][x], rim or (x - 20) ** 2 / 9 + (y - 4) ** 2 < 2)
        g.put(21, 5, "  payload: 'hi'   ", solid=True)
        g.put(21, 6, "  length:  65535  ", solid=True)
        g.put(0, 19, "-" * W)
        g.put(2, 20, "april 2014, CVE-2014-0160")
        g.put(34, 20, "up to 64 KB per beat", beat < .3)
        yield g


# --------------------------------------------------------------- 19 stuxnet, 2010
def stuxnet():
    rnd = random.Random(1064)
    phase = 0
    plan = [(1064, 24), (1410, 40), (2, 24), (1064, 12)]
    at = 0
    for hz, count in plan:
        for i in range(count):
            g = Grid()
            phase += {1064: 1, 1410: 3, 2: .12}[hz]
            bad = hz != 1064
            g.art(0, 0, "." + "-" * 27 + ".\n|" + " " * 27 + "|\n|" + " " * 27 + "|\n'" + "-" * 27 + "'")
            g.put(2, 1, "control room sees"); g.put(2, 2, "1064 Hz   all normal :)")
            g.art(31, 0, "." + "-" * 27 + ".\n|" + " " * 27 + "|\n|" + " " * 27 + "|\n'" + "-" * 27 + "'")
            g.put(33, 1, "centrifuges feel"); g.put(33, 2, f"{hz} Hz" + ("   make it stop" if hz == 1410 else "      ...what?" if hz == 2 else "   too late" if at else "   all normal"), bad or at > 0)
            g.put(0, 5, "=" * W)
            for c in range(6):
                broken = at + i > 38 + (c * 5 % 6) * 6
                wob = rnd.choice((-1, 0, 1)) if hz == 1410 and i > 4 and not broken else 0
                x = 2 + c * 10 + wob
                g.put(x + 3, 5, "||"); 
                g.put(x + 1, 6, ".----.", broken, True)
                for y in range(7, 17):
                    body = "".join("|" if (k * 3 + int(phase * 2) + c) % 7 == 0 else ":" if hz == 1410 and k % 2 else " " for k in range(6))
                    if broken:
                        body = "".join(rnd.choice("  /\\x#.") for _ in range(6)) if 9 < y < 14 else body
                        lean = (y - 11) // 4
                        g.put(x + lean, y, "/" + body + "/", True, True)
                    else:
                        g.put(x, y, "|" + body + "|", bad and hz == 1410, True)
                g.put(x + 1, 17, "'----'", broken, True)
                g.put(x + 3, 18, "/\\" if not broken else "_.", broken)
                if broken and (at + i) % 6 < 3:
                    g.put(x + 2, 5, "*  *", True)
            g.put(0, 19, "=" * W)
            g.put(2, 20, "natanz, 2010" if at == 0 else "speed them up." if hz == 1410 else "slow them down." if hz == 2 else "the control room still sees 1064.")
            yield g
        at += count


PIECES = [  # id, title, caption, renderer, frames per second, still frame
    ("butterfly", "butterfly", "where JavaScriptCore keeps your properties", butterfly, 16, 0),
    ("snapshot", "disposable vm", "crash, rewind, deny everything", snapshot, 12, 0),
    ("fire", "this is fine", "friday, 17:59, deploy finished", fire, 12, 5),
    ("cat", "hacker cat", "persistence is a technique", cat, 8, -1),
    ("skull", "skull", "mess with the best", skull, 10, 50),
    ("ghost", "dangling pointer", "freed, not forgotten", ghost, 12, 10),
    ("rain", "hex rain", "keep looking, there is a word in it", rain, 12, 46),
    ("donut", "donut.c", "the classic, now with icing", donut, 14, 0),
    ("hollywood", "hollywood vs reality", "same job, different lighting", hollywood, 7, 60),
    ("neo", "wake up, neo", "knock, knock", neo, 11, 143),
    ("hole", "rabbit hole", "how deep it goes: O(n^2)", hole, 14, 0),
    ("globe", "the net", "live threat map, completely made up", globe, 11, 20),
    ("overflow", "stack overflow", "the original, not the website", overflow, 10, -1),
    ("coffee", "event loop", "blocking until caffeinated", coffee, 12, 0),
    ("morris", "the morris worm, 1988", "it was only meant to count", morris, 9, 70),
    ("darksword", "darksword, 2025", "one of these CVEs has a write-up on this blog", darksword, 10, 60),
    ("coruna", "coruna, 2025", "exploit codenames are real, the birds are ours", coruna, 9, 40),
    ("heartbleed", "heartbleed, 2014", "say hi, get everything", heartbleed, 14, 2),
    ("stuxnet", "stuxnet, 2010", "a payload measured in hertz", stuxnet, 9, 50),
]

def main():
    out = Path(__file__).resolve().parent / "static" / "art"
    out.mkdir(parents=True, exist_ok=True)
    for name, title, caption, render, fps, still in PIECES:
        frames = list(render())
        n = len(frames)
        body = "\n".join(g.html() for g in frames)
        line = f"// {title}: {caption} "
        typed = "".join(f'<i style="--i:{i}">{html.escape(ch)}</i>' for i, ch in enumerate(line))
        typed += f'<i class="cursor" style="--i:{len(line)}"></i>'
        # the parser drops a newline right after <pre>, hence the extra one
        (out / f"{name}.html").write_text(
            f'<div class="screen" role="img" aria-label="Animated ASCII art: {title}, {html.escape(caption)}">'
            f'<pre aria-hidden="true" style="--n:{n};--fps:{fps};--still:{still % n}">\n{body}\n</pre></div>\n'
            f'<p aria-hidden="true">{typed}</p>\n', "utf-8")
        print(f"{name}: {n} frames")


if __name__ == "__main__":
    main()
