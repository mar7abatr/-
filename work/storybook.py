"""«التعب» — hand-drawn storybook animation, 1080x1920 @30fps, timed to the voice-over.

usage:  python storybook.py stills 3 9.5 ...   -> work/stills/t_XX.png
        python storybook.py render out.mp4
"""
import math, os, sys, subprocess
import numpy as np, cairo
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "video-tools", "fonts")
F_BOLD = os.path.join(FONTS, "DIN NEXT™ ARABIC BOLD (1) (1).otf")
F_MED = os.path.join(FONTS, "DIN NEXT™ ARABIC MEDIUM .otf")

W, H, FPS = 1080, 1920, 30
DUR = 42.0333
N = int(round(DUR * FPS))
PI = math.pi
INK = (0.20, 0.13, 0.09)


# ------------------------------------------------------------------ math
def clamp(v, a=0.0, b=1.0): return a if v < a else b if v > b else v
def seg(t, a, b): return clamp((t - a) / (b - a))
def eio(p): return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
def eout(p): return 1 - (1 - p) ** 3
def ein(p): return p ** 3
def lerp(a, b, p): return a + (b - a) * p
def lerpc(a, b, p): return tuple(lerp(x, y, p) for x, y in zip(a, b))
def mulc(c, k): return tuple(min(1, x * k) for x in c)
def gray(c, k):
    l = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
    return tuple(lerp(x, l, k) for x in c)
def rnd(i, k=0):
    x = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return x - math.floor(x)


BOIL = [0]  # 12 fps line boil
SIL = [None]  # silhouette override colour (r,g,b,a)


# ------------------------------------------------------------------ geometry
def ell(cx, cy, rx, ry, n=30, a0=0.0, a1=2 * PI, rot=0.0):
    full = abs(a1 - a0 - 2 * PI) < 1e-6
    cr_, sr_ = math.cos(rot), math.sin(rot)
    out = []
    for i in range(n if full else n + 1):
        a = a0 + (a1 - a0) * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * cr_ - y * sr_, cy + x * sr_ + y * cr_))
    return out


def cr(pts, closed=True, n=6):
    out, L = [], len(pts)
    for i in (range(L) if closed else range(L - 1)):
        p0 = pts[(i - 1) % L] if closed else pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[(i + 1) % L]
        p3 = pts[(i + 2) % L] if closed else pts[min(i + 2, L - 1)]
        for j in range(n):
            u = j / n; u2 = u * u; u3 = u2 * u
            out.append(tuple(0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * u + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * u3) for k in (0, 1)))
    if not closed: out.append(pts[-1])
    return out


def wob(pts, closed, amp, seed, step=13):
    if amp <= 0: return list(pts)
    out, s, n = [], 0.0, len(pts)
    ph = seed * 1.37 + BOIL[0] * 2.3
    def d(ss):
        return (amp * (0.6 * math.sin(ss * 0.045 + ph) + 0.4 * math.sin(ss * 0.11 + ph * 1.9)),
                amp * (0.6 * math.cos(ss * 0.05 + ph * 1.3) + 0.4 * math.sin(ss * 0.13 + ph * 0.7)))
    for i in range(n if closed else n - 1):
        x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
        L = math.hypot(x1 - x0, y1 - y0)
        k = max(1, int(L / step))
        for j in range(k):
            u = j / k; dx, dy = d(s + L * u)
            out.append((x0 + (x1 - x0) * u + dx, y0 + (y1 - y0) * u + dy))
        s += L
    if not closed:
        dx, dy = d(s); out.append((pts[-1][0] + dx, pts[-1][1] + dy))
    return out


def path(ctx, pts, closed=True):
    ctx.move_to(*pts[0])
    for p in pts[1:]: ctx.line_to(*p)
    if closed: ctx.close_path()


def src(ctx, c, a=1.0):
    if len(c) == 4: ctx.set_source_rgba(c[0], c[1], c[2], c[3] * a)
    else: ctx.set_source_rgba(c[0], c[1], c[2], a)


def shape(ctx, pts, fill, lw=3.0, amp=2.2, seed=0, curve=False, ink=INK, ia=0.85, edge=0.3, closed=True):
    if curve: pts = cr(pts, closed)
    if SIL[0] is not None:
        path(ctx, wob(pts, True, amp, seed)); src(ctx, SIL[0]); ctx.fill(); return
    if fill is not None:
        path(ctx, wob(pts, True, amp, seed))
        src(ctx, fill); ctx.fill_preserve()
        if edge > 0:
            ctx.save(); ctx.clip_preserve()
            src(ctx, mulc(fill[:3], 0.72), edge * (fill[3] if len(fill) == 4 else 1)); ctx.set_line_width(lw * 4); ctx.stroke()
            ctx.restore()
        else: ctx.new_path()
    if lw > 0 and ia > 0:
        path(ctx, wob(pts, closed, amp, seed + 11), closed)
        src(ctx, ink, ia); ctx.set_line_width(lw); ctx.stroke()


def stroke(ctx, pts, lw=3.0, col=INK, a=0.85, amp=1.4, seed=0, curve=False):
    if curve: pts = cr(pts, False)
    path(ctx, wob(pts, False, amp, seed), False)
    if SIL[0] is not None: src(ctx, SIL[0])
    else: src(ctx, col, a)
    ctx.set_line_width(lw); ctx.stroke()


def tube(ctx, pts, w, col, lw=3.0, seed=0, ink=INK):
    p = wob(cr(pts, False, 5) if len(pts) > 2 else pts, False, 1.2, seed)
    if SIL[0] is not None:
        path(ctx, p, False); src(ctx, SIL[0]); ctx.set_line_width(w + 2 * lw); ctx.stroke(); return
    path(ctx, p, False); src(ctx, ink, 0.85); ctx.set_line_width(w + 2 * lw); ctx.stroke()
    path(ctx, p, False); src(ctx, col); ctx.set_line_width(w); ctx.stroke()


def glow(ctx, x, y, r, col, a):
    if a <= 0: return
    ctx.save(); ctx.set_operator(cairo.OPERATOR_SCREEN)
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *col, a); g.add_color_stop_rgba(0.4, *col, a * 0.35); g.add_color_stop_rgba(1, *col, 0)
    ctx.set_source(g); ctx.arc(x, y, r, 0, 2 * PI); ctx.fill(); ctx.restore()


def wash(ctx, x, y, rx, ry, col, a):
    ctx.save(); ctx.translate(x, y); ctx.scale(1, ry / rx)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, rx)
    g.add_color_stop_rgba(0, *col, a); g.add_color_stop_rgba(1, *col, 0)
    ctx.set_source(g); ctx.arc(0, 0, rx, 0, 2 * PI); ctx.fill(); ctx.restore()


def blotches(ctx, x0, y0, x1, y1, col, n, seed, r0, r1, a):
    for i in range(n):
        wash(ctx, lerp(x0, x1, rnd(i, seed)), lerp(y0, y1, rnd(i, seed + 1)), lerp(r0, r1, rnd(i, seed + 2)),
             lerp(r0, r1, rnd(i, seed + 3)) * 0.7, col, a * (0.5 + 0.5 * rnd(i, seed + 4)))


def ik(a, b, L1, L2, bend=1):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = clamp(math.hypot(dx, dy), 1e-3, L1 + L2 - 0.5)
    ang = math.atan2(dy, dx)
    c = clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1)
    th = math.acos(c)
    e = (a[0] + L1 * math.cos(ang + bend * th), a[1] + L1 * math.sin(ang + bend * th))
    return e, (a[0] + math.cos(ang) * d, a[1] + math.sin(ang) * d)


def camera(ctx, cx, cy, z, rot=0.0):
    ctx.translate(W / 2, H / 2); ctx.scale(z, z)
    if rot: ctx.rotate(rot)
    ctx.translate(-cx, -cy)


# ------------------------------------------------------------------ text (DIN Next Arabic via RAQM)
_TXT = {}
def text_surf(txt, size, col, font=F_BOLD):
    key = (txt, size, col, font)
    if key in _TXT: return _TXT[key]
    f = ImageFont.truetype(font, size, layout_engine=ImageFont.Layout.RAQM)
    bb = f.getbbox(txt, direction="rtl", language="ar")
    pad = 20
    w, h = bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), txt, font=f, fill=tuple(int(c * 255) for c in col) + (255,),
                            direction="rtl", language="ar")
    a = np.asarray(im).astype(np.float32)
    rng = np.random.default_rng(len(txt) + size)
    # dry-brush ink texture
    a[..., 3] *= np.clip(0.82 + 0.18 * rng.random((h, w)) + 0.1 * np.sin(np.arange(w) * 0.21)[None, :], 0, 1)
    al = a[..., 3:4] / 255
    pre = np.dstack([a[..., 2:3] * al, a[..., 1:2] * al, a[..., 0:1] * al, a[..., 3:4]]).astype(np.uint8)
    buf = np.ascontiguousarray(pre)
    s = cairo.ImageSurface.create_for_data(memoryview(buf), cairo.FORMAT_ARGB32, w, h, w * 4)
    _TXT[key] = (s, w, h, buf)
    return _TXT[key]


def draw_text(ctx, txt, size, col, cx, cy, reveal=1.0, alpha=1.0, rot=0.0, font=F_BOLD):
    if reveal <= 0 or alpha <= 0: return
    s, w, h, _ = text_surf(txt, size, col, font)
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(rot)
    ctx.set_source_surface(s, -w / 2, -h / 2)
    F = 60
    xr = lerp(w / 2 + F, -w / 2, reveal)  # written right-to-left
    g = cairo.LinearGradient(xr - F, 0, xr, 0)
    g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, alpha)
    ctx.mask(g); ctx.restore()


# ------------------------------------------------------------------ characters: seated storyteller (front)
def teller(ctx, x, y, s, t, kind="grandma", talk=1.0):
    young = kind != "grandma"
    dress = (0.47, 0.24, 0.20) if not young else (0.58, 0.20, 0.16)
    scarf = (0.97, 0.96, 0.92) if not young else (0.66, 0.58, 0.30)
    skin = (0.89, 0.69, 0.53) if not young else (0.86, 0.64, 0.47)
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    shape(ctx, [(-205, 12), (-195, -52), (-120, -84), (0, -72), (120, -84), (195, -52), (205, 12), (0, 30)], dress, curve=True, seed=1)
    shape(ctx, [(-120, -50), (-130, -200), (-102, -292), (-50, -312), (50, -312), (102, -292), (130, -200), (120, -50)], dress, curve=True, seed=2)
    shape(ctx, ell(0, -392, 94, 108), scarf, seed=3)
    shape(ctx, [(-94, -370), (-122, -300), (-146, -195), (-60, -150), (0, -178), (60, -150), (146, -195), (122, -300), (94, -370)],
          scarf, curve=True, seed=4)
    if young and SIL[0] is None:
        for i in range(9):
            a = PI * (0.15 + 0.7 * i / 8)
            ctx.set_source_rgba(0.6, 0.15, 0.12, 0.85); ctx.arc(-100 * math.cos(a) * 0 + 0, 0, 0, 0, 0)
            ctx.new_path()
            ctx.arc(lerp(-130, 130, i / 8), -185 + 25 * math.sin(a), 6, 0, 2 * PI); ctx.fill()
    # book in lap
    shape(ctx, [(-95, -105), (0, -88), (95, -105), (90, -40), (0, -28), (-90, -40)], (0.50, 0.17, 0.12), seed=6, lw=2.5)
    shape(ctx, [(-85, -108), (0, -92), (85, -108), (80, -50), (0, -38), (-80, -50)], (0.96, 0.90, 0.76), seed=7, lw=2)
    for i in range(4):
        stroke(ctx, [(-70, -90 + i * 12), (-15, -80 + i * 12)], 1.5, a=0.35, seed=i)
        stroke(ctx, [(15, -80 + i * 12), (70, -90 + i * 12)], 1.5, a=0.35, seed=i + 5)
    # left arm resting on the book
    e, wr = ik((-96, -275), (-55, -100), 105, 100, bend=-1)
    tube(ctx, [(-96, -275), e, wr], 46, dress, seed=8)
    shape(ctx, ell(wr[0] + 6, wr[1] + 2, 24, 17), skin, seed=9, lw=2.5)
    # face
    shape(ctx, ell(0, -385, 58, 70), skin, seed=5)
    if SIL[0] is None:
        wash(ctx, -32, -362, 20, 14, (0.9, 0.45, 0.4), 0.35); wash(ctx, 32, -362, 20, 14, (0.9, 0.45, 0.4), 0.35)
        if not young:
            for sx in (-1, 1):
                stroke(ctx, ell(sx * 22, -390, 13, 8, a0=PI, a1=2 * PI, n=10), 3)
                for k in range(3): stroke(ctx, [(sx * 38, -392 + k * 7 - 6), (sx * 48, -394 + k * 9 - 8)], 1.4, a=0.5, seed=k)
                stroke(ctx, ell(sx * 22, -408, 15, 5, a0=PI * 1.1, a1=PI * 1.9, n=8), 2.6, col=(0.75, 0.72, 0.68))
                stroke(ctx, [(sx * 18, -340), (sx * 26, -360)], 1.4, a=0.45)
        else:
            for sx in (-1, 1):
                ctx.set_source_rgb(0.15, 0.1, 0.08); ctx.arc(sx * 22, -388, 7, 0, 2 * PI); ctx.fill()
                ctx.set_source_rgb(1, 1, 1); ctx.arc(sx * 22 + 2, -391, 2, 0, 2 * PI); ctx.fill()
                stroke(ctx, ell(sx * 22, -404, 14, 4, a0=PI * 1.1, a1=PI * 1.9, n=8), 3.2, col=(0.2, 0.12, 0.08))
        stroke(ctx, [(0, -382), (5, -364), (-3, -360)], 2.2, a=0.7)
        m = abs(math.sin(t * 8.3)) * talk
        stroke(ctx, ell(0, -348, 17, 7, a0=0.15 * PI, a1=0.85 * PI, n=8), 2.6, col=(0.45, 0.18, 0.15))
        if m > 0.15:
            ctx.set_source_rgba(0.42, 0.14, 0.12, 0.9); ctx.save(); ctx.translate(0, -344); ctx.scale(1, 0.2 + 0.5 * m)
            ctx.arc(0, 0, 10, 0, 2 * PI); ctx.restore(); ctx.fill()
    # scarf band framing the face
    tube(ctx, ell(0, -386, 68, 80, a0=PI * 1.02, a1=PI * 1.98, n=16), 18, scarf, lw=2.5, seed=10)
    # gesturing right arm
    hx = 168 + 32 * math.sin(1.7 * t) * talk
    hy = -240 + 42 * math.sin(2.4 * t + 0.6) * talk - 30 * talk
    e, wr = ik((96, -275), (hx, hy), 100, 95, bend=1)
    tube(ctx, [(96, -275), e, wr], 44, dress, seed=12)
    ang = math.atan2(wr[1] - e[1], wr[0] - e[0])
    shape(ctx, ell(wr[0] + 10 * math.cos(ang), wr[1] + 10 * math.sin(ang), 23, 18, rot=ang), skin, seed=13, lw=2.5)
    for k in range(3):
        a = ang - 0.5 + k * 0.4
        stroke(ctx, [(wr[0] + 18 * math.cos(ang), wr[1] + 18 * math.sin(ang)),
                     (wr[0] + 18 * math.cos(ang) + 18 * math.cos(a), wr[1] + 18 * math.sin(ang) + 18 * math.sin(a))], 7,
               col=skin, a=1, seed=k)
    ctx.restore()


def kid_head_lying(ctx, x, y, s, o, girl, tilt, seed):
    ctx.save(); ctx.translate(x, y); ctx.rotate(tilt); ctx.scale(s, s)
    hair = (0.24, 0.14, 0.09)
    if girl: shape(ctx, [(-75, -20), (-60, -60), (0, -75), (60, -60), (85, -10), (110, 40), (60, 30), (-90, 35)], hair, curve=True, seed=seed)
    shape(ctx, ell(0, 0, 58, 60), (0.92, 0.72, 0.56), seed=seed + 1)
    shape(ctx, [(-60, -5), (-52, -45), (-10, -66), (35, -60), (60, -25), (58, -8), (30, -30), (0, -22), (-30, -28)], hair, curve=True, seed=seed + 2)
    wash(ctx, -30, 22, 15, 10, (0.95, 0.45, 0.4), 0.4); wash(ctx, 30, 22, 15, 10, (0.95, 0.45, 0.4), 0.4)
    for sx in (-1, 1):
        if o > 0.2:
            ctx.save(); ctx.translate(sx * 21, 5); ctx.scale(1, max(0.15, o))
            ctx.set_source_rgb(0.98, 0.96, 0.92); ctx.arc(0, 0, 10, 0, 2 * PI); ctx.fill()
            ctx.set_source_rgb(0.18, 0.11, 0.08); ctx.arc(0, 1, 6, 0, 2 * PI); ctx.fill()
            ctx.restore()
            stroke(ctx, ell(sx * 21, 5, 11, 11 * max(0.15, o), a0=PI, a1=2 * PI, n=8), 2.5)
        else:
            stroke(ctx, ell(sx * 21, 6, 11, 5, a0=0.1, a1=PI - 0.1, n=8), 2.6)
    stroke(ctx, ell(0, 34, 6, 3 + 2 * (1 - o), a0=0, a1=PI, n=6), 2.2, col=(0.5, 0.2, 0.15))
    ctx.restore()


def kid_back(ctx, x, y, s, t, girl, shirt, seed):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s); ctx.rotate(0.04 * math.sin(t * 1.3 + seed))
    shape(ctx, [(-135, 40), (-120, -60), (-70, -110), (70, -110), (120, -60), (135, 40)], shirt, curve=True, seed=seed)
    if girl:
        shape(ctx, [(-95, -60), (-80, -230), (0, -285), (80, -230), (95, -60), (0, -90)], (0.95, 0.94, 0.9), curve=True, seed=seed + 1)
    else:
        shape(ctx, ell(-70, -175, 14, 24), (0.88, 0.66, 0.5), seed=seed + 2)
        shape(ctx, ell(70, -175, 14, 24), (0.88, 0.66, 0.5), seed=seed + 3)
        shape(ctx, ell(0, -185, 72, 80), (0.22, 0.13, 0.08), seed=seed + 4)
        for k in range(5): stroke(ctx, [(-40 + k * 20, -250), (-45 + k * 22, -130)], 2, col=(0.4, 0.28, 0.2), a=0.5, seed=k)
    ctx.restore()


def sit_sil(ctx, x, y, s, adult, col):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    SIL[0] = col
    hh = -150 - 70 * adult
    shape(ctx, [(-70 - 20 * adult, 0), (-55 - 20 * adult, hh + 70), (-25, hh + 40), (25, hh + 40), (55 + 20 * adult, hh + 70), (70 + 20 * adult, 0)],
          None, curve=True, seed=90)
    shape(ctx, ell(0, hh, 36 + 6 * adult, 42 + 6 * adult), None, seed=91)
    SIL[0] = None
    ctx.restore()


def lantern(ctx, x, y, s, t, on=1.0):
    fl = 0.85 + 0.1 * math.sin(t * 11) + 0.05 * math.sin(t * 27 + 1)
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    shape(ctx, ell(0, 0, 55, 14), (0.35, 0.25, 0.15), seed=30)
    shape(ctx, [(-40, -5), (-44, -95), (44, -95), (40, -5)], lerpc((0.55, 0.45, 0.3), (0.98, 0.78, 0.40), on * fl), seed=31)
    if on > 0:
        shape(ctx, [(0, -30), (-11, -50), (0, -78 - 6 * math.sin(t * 13)), (11, -50)], (1.0, 0.85, 0.45), lw=0, curve=True, seed=32)
    for k in (-1, 1): stroke(ctx, [(k * 42, -5), (k * 44, -95)], 6, col=(0.25, 0.18, 0.12), a=1)
    shape(ctx, [(-50, -95), (0, -135), (50, -95)], (0.30, 0.22, 0.14), seed=33)
    stroke(ctx, ell(0, -150, 18, 18, n=14), 4, col=(0.25, 0.18, 0.12), a=1)
    ctx.restore()
    glow(ctx, x, y - 60 * s, 520 * s, (1.0, 0.72, 0.35), 0.55 * on * fl)
    glow(ctx, x, y - 55 * s, 120 * s, (1.0, 0.9, 0.6), 0.7 * on * fl)


# ------------------------------------------------------------------ room (scenes 1-2)
WIN = (770, 1030, 470, 860)  # x0,x1, arch centre y, sill y


def room(ctx, t, kind, light, shadow_grow=0.0, lantern_on=1.0):
    wallc = lerpc((0.82, 0.60, 0.36), (0.86, 0.72, 0.56), light)
    ctx.set_source_rgb(*wallc); ctx.paint()
    blotches(ctx, -300, -200, 1400, 1260, (0.62, 0.40, 0.22), 26, 3, 120, 340, 0.25)
    blotches(ctx, -300, -200, 1400, 1260, (0.98, 0.86, 0.64), 14, 7, 100, 260, 0.25)
    shape(ctx, [(-400, 1080), (1500, 1080), (1500, 1270), (-400, 1270)], mulc(wallc, 0.82), seed=40, lw=2, ia=0.4)
    for i in range(14): stroke(ctx, [(-300 + i * 130, 1095), (-240 + i * 130, 1255)], 1.5, a=0.15, seed=i)
    # shelf with pots
    shape(ctx, [(30, 560), (300, 560), (300, 582), (30, 582)], (0.45, 0.30, 0.18), seed=41)
    shape(ctx, [(70, 560), (60, 500), (80, 455), (120, 450), (140, 500), (130, 560)], (0.70, 0.40, 0.22), curve=True, seed=42)
    shape(ctx, [(170, 560), (165, 515), (200, 495), (240, 515), (235, 560)], (0.35, 0.45, 0.42), curve=True, seed=43)
    stroke(ctx, [(240, 520), (262, 505)], 5, seed=44)
    # hanging embroidered cloth
    shape(ctx, [(130, 240), (300, 240), (290, 420), (140, 420)], (0.88, 0.84, 0.74), seed=45)
    for i in range(6):
        for j in range(3):
            ctx.set_source_rgba(0.62, 0.15, 0.12, 0.8); ctx.move_to(165 + i * 24, 280 + j * 45)
            ctx.rel_line_to(9, 12); ctx.rel_line_to(-9, 12); ctx.rel_line_to(-9, -12); ctx.close_path(); ctx.fill()
    # window
    x0, x1, ay, sy = WIN
    cxw, r = (x0 + x1) / 2, (x1 - x0) / 2
    win = ell(cxw, ay, r, r, n=24, a0=PI, a1=2 * PI) + [(x1, sy), (x0, sy)]
    night_t, night_b = (0.10, 0.13, 0.27), (0.20, 0.22, 0.36)
    day_t, day_b = (0.62, 0.68, 0.78), (1.0, 0.78, 0.55)
    ctx.save(); path(ctx, win); ctx.clip()
    g = cairo.LinearGradient(0, ay - r, 0, sy)
    g.add_color_stop_rgb(0, *lerpc(night_t, day_t, light)); g.add_color_stop_rgb(1, *lerpc(night_b, day_b, light))
    ctx.set_source(g); ctx.paint()
    if light < 1:
        for i in range(14):
            ctx.set_source_rgba(1, 1, 0.9, (1 - light) * (0.5 + 0.5 * math.sin(t * 3 + i))); ctx.arc(x0 + rnd(i, 3) * 260, ay - r + rnd(i, 4) * 300, 2.2, 0, 2 * PI); ctx.fill()
        shape(ctx, ell(cxw + 60, ay - 40, 32, 32), (0.98, 0.95, 0.82, 1 - light), lw=0)
    glow(ctx, cxw - 30, sy - 20, 260, (1.0, 0.75, 0.45), 0.8 * light)
    shape(ctx, [(x0 - 20, sy), (x0 + 40, sy - 70), (x0 + 120, sy - 40), (x0 + 200, sy - 90), (x1 + 20, sy - 50), (x1 + 20, sy + 10)],
          lerpc((0.08, 0.08, 0.14), (0.62, 0.52, 0.48), light), lw=1.5, ia=0.4, seed=46)
    ctx.restore()
    shape(ctx, win, None, lw=14, ink=(0.40, 0.26, 0.15), ia=1, seed=47)
    stroke(ctx, [(cxw, ay - r), (cxw, sy)], 9, col=(0.40, 0.26, 0.15), a=1)
    stroke(ctx, [(x0, ay + 90), (x1, ay + 90)], 9, col=(0.40, 0.26, 0.15), a=1)
    shape(ctx, [(x0 - 30, sy), (x1 + 30, sy), (x1 + 20, sy + 26), (x0 - 20, sy + 26)], (0.48, 0.32, 0.2), seed=48)
    # wall shadows
    shcol = (0.26, 0.15, 0.08, 0.36 * lantern_on)
    if lantern_on > 0:
        ctx.push_group(); ctx.save(); ctx.translate(150, 1300); ctx.scale(1.5, 1.5)
        SIL[0] = shcol[:3] + (1,); teller(ctx, 0, 0, 1.0, t, kind); SIL[0] = None
        ctx.restore(); ctx.pop_group_to_source(); ctx.paint_with_alpha(shcol[3])
    if shadow_grow > 0:
        sc = lerp(1.0, 2.05, eio(shadow_grow))
        col = (0.26, 0.15, 0.08, 1)
        ctx.push_group()
        sit_sil(ctx, 600, 1265, sc, eio(shadow_grow), col)
        sit_sil(ctx, 720, 1265, sc * 0.93, eio(shadow_grow), col)
        ctx.pop_group_to_source(); ctx.paint_with_alpha(0.38 * min(1, shadow_grow * 4))
    # floor + rug
    ctx.rectangle(-400, 1262, 1900, 1100); ctx.set_source_rgb(*lerpc((0.42, 0.27, 0.17), (0.52, 0.38, 0.27), light)); ctx.fill()
    for i in range(8): stroke(ctx, [(-400, 1300 + i * 80), (1500, 1300 + i * 80 + 10)], 2, a=0.2, seed=i + 60)
    rug = [(-60, 1310), (1140, 1310), (1220, 2050), (-140, 2050)]
    shape(ctx, rug, (0.60, 0.20, 0.16), seed=49)
    ctx.save(); path(ctx, rug); ctx.clip()
    for i in range(26):
        ctx.set_source_rgba(0.88, 0.66, 0.30, 0.8)
        cx_ = -40 + i * 50
        ctx.move_to(cx_, 1335); ctx.rel_line_to(14, 16); ctx.rel_line_to(-14, 16); ctx.rel_line_to(-14, -16); ctx.close_path(); ctx.fill()
    stroke(ctx, [(-60, 1385), (1160, 1385)], 5, col=(0.88, 0.66, 0.3), a=0.8)
    ctx.restore()
    if light > 0:  # dawn light beam on the floor
        ctx.save(); ctx.set_operator(cairo.OPERATOR_SCREEN)
        path(ctx, [(x0, sy), (x1, sy), (x1 - 380, 1700), (x0 - 520, 1700)])
        g = cairo.LinearGradient(0, sy, 0, 1700)
        g.add_color_stop_rgba(0, 1, 0.82, 0.6, 0.28 * light); g.add_color_stop_rgba(1, 1, 0.82, 0.6, 0.0)
        ctx.set_source(g); ctx.fill(); ctx.restore()
    shape(ctx, ell(290, 1340, 215, 58), (0.74, 0.54, 0.24), seed=50)
    # stool + lantern
    shape(ctx, [(455, 1300), (595, 1300), (585, 1330), (465, 1330)], (0.42, 0.28, 0.16), seed=51)
    for k in (475, 575): stroke(ctx, [(k, 1330), (k, 1395)], 9, col=(0.35, 0.22, 0.12), a=1)


def scene_room_a(ctx, t):
    p = eio(seg(t, 0, 8.36))
    z = 1.0 + 0.15 * p
    cx, cy = lerp(540, 400, p) + 8 * math.sin(t * 0.7), lerp(1000, 950, p) + 6 * math.sin(t * 0.5)
    sg = seg(t, 8.5, 10.5)
    light = eio(seg(t, 9.0, 10.8))
    if t > 8.36:
        q = eio(seg(t, 8.36, 10.9))
        cx, cy, z = lerp(400, 820, q), lerp(950, 820, q), lerp(1.15, 1.12, q)
    camera(ctx, cx, cy, z)
    lon = 1.0 - 0.75 * light
    room(ctx, t, "grandma", light, shadow_grow=sg, lantern_on=lon)
    teller(ctx, 290, 1330, 1.05, t, "grandma", talk=1.0 if t < 8.4 else 0.3)
    lantern(ctx, 525, 1300, 1.0, t, on=lon)
    o1 = 1 - seg(t, 2.8, 6.4); o2 = 1 - seg(t, 4.2, 7.9)
    for bt in (2.2, 4.0):
        if bt < t < bt + 0.15: o1 = min(o1, 0.1)
    if 5.1 < t < 5.25: o2 = 0.1
    pillow = (0.93, 0.88, 0.78)
    shape(ctx, ell(650, 1585, 125, 52, rot=-0.08), pillow, seed=20)
    shape(ctx, ell(920, 1615, 125, 52, rot=0.08), pillow, seed=21)
    kid_head_lying(ctx, 650, 1548 + 6 * (1 - o1), 1.0, o1, False, -0.25 - 0.12 * (1 - o1), 100)
    kid_head_lying(ctx, 920, 1580 + 6 * (1 - o2), 0.95, o2, True, 0.2 + 0.1 * (1 - o2), 110)
    bl = [(470, 1640), (580, 1610), (720, 1650), (840, 1625), (1000, 1660), (1150, 1640), (1160, 2000), (440, 2000)]
    shape(ctx, bl, (0.68, 0.30, 0.22), curve=True, seed=22)
    ctx.save(); path(ctx, cr(bl)); ctx.clip()
    for i in range(6): stroke(ctx, [(430, 1690 + i * 55), (800, 1680 + i * 55), (1180, 1700 + i * 55)], 12, col=(0.88, 0.64, 0.32), a=0.6, seed=i + 70, curve=True)
    ctx.restore()
    # lantern-lit darkness
    dark = 1 - light * 0.85
    g = cairo.RadialGradient(525, 1240, 60, 525, 1240, 1250)
    g.add_color_stop_rgba(0, 0.05, 0.03, 0.05, 0); g.add_color_stop_rgba(0.4, 0.05, 0.03, 0.05, 0.25 * dark)
    g.add_color_stop_rgba(1, 0.05, 0.03, 0.05, 0.75 * dark)
    ctx.set_source(g); ctx.paint()
    if t < 0.8:
        ctx.identity_matrix(); ctx.set_source_rgba(0, 0, 0, 1 - eout(t / 0.8)); ctx.paint()


def scene_room_b(ctx, t):
    q = eio(seg(t, 10.2, 12.24))
    camera(ctx, 560, lerp(1080, 900, q), lerp(1.06, 1.1, q))
    room(ctx, t, "adult", 1.0, lantern_on=0.0)
    teller(ctx, 330, 1330, 1.05, t, "adult", talk=1.0)
    lantern(ctx, 560, 1300, 1.0, t, on=0.0)
    kid_back(ctx, 420, 1880, 1.15, t, False, (0.35, 0.45, 0.55), 120)
    kid_back(ctx, 770, 1900, 1.1, t, True, (0.70, 0.35, 0.25), 130)
    ctx.identity_matrix()
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgba(0, 1, 0.85, 0.65, 0.12); g.add_color_stop_rgba(1, 0, 0, 0, 0.1)
    ctx.set_source(g); ctx.paint()
    f = seg(t, 11.85, 12.24)
    if f > 0: ctx.set_source_rgba(0, 0, 0, f); ctx.paint()


# ------------------------------------------------------------------ side-view people
def man_pose(ph, run, s_lean=0.0):
    lean = math.radians(8 + 18 * run) + s_lean
    bob = -abs(math.sin(ph)) * (4 + 10 * run)
    hip = (0, -172 + bob)
    u = (math.sin(lean), -math.cos(lean)); n = (math.cos(lean), math.sin(lean))
    sh = (hip[0] + u[0] * 125, hip[1] + u[1] * 125)
    A = 0.32 + 0.30 * run
    legs = []
    for p in (ph, ph + PI):
        th = A * math.sin(p)
        bend = 0.1 + (0.2 + 0.9 * run) * max(0, math.cos(p))
        knee = (hip[0] + 88 * math.sin(th), hip[1] + 88 * math.cos(th))
        shn = th - bend
        ank = (knee[0] + 86 * math.sin(shn), knee[1] + 86 * math.cos(shn))
        legs.append((knee, ank))
    return dict(lean=lean, hip=hip, u=u, n=n, sh=sh, legs=legs)


def person_side(ctx, x, y, s, ph, run=0.0, kind="old", robe=(0.70, 0.64, 0.54), hands=None, cane=False,
                bundle=None, fear=0.0, dim=1.0):
    """kind: old | man | woman. hands: (near_target, far_target) in local coords or None (swing)."""
    P = man_pose(ph, run)
    u, n, hip, sh = P["u"], P["n"], P["hip"], P["sh"]
    skin = mulc((0.80, 0.60, 0.46), dim)
    robe = mulc(robe, dim)
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    (k1, a1), (k2, a2) = P["legs"]
    def leg(k, a, col):
        tube(ctx, [P["hip"], k, a], 17, col, lw=2.5, seed=3)
        shape(ctx, [(a[0] - 8, a[1] - 4), (a[0] + 24, a[1] - 2), (a[0] + 26, a[1] + 6), (a[0] - 8, a[1] + 6)], mulc((0.35, 0.24, 0.15), dim), lw=2, seed=4)
    shp = (sh[0] + n[0] * 4, sh[1] + n[1] * 4)
    def arm(target, col, bend):
        if target is None: return None
        e, wr = ik(shp, target, 78, 76, bend)
        tube(ctx, [shp, e, wr], 22, col, lw=2.5, seed=5)
        shape(ctx, ell(wr[0], wr[1], 11, 10), skin, lw=2, seed=6)
        return wr
    swing = 0.45 * (1 - run * 0.4) * math.sin(ph)
    if hands is None:
        far_t = (shp[0] - 90 * math.sin(swing) + 20, shp[1] + 135)
        near_t = (shp[0] + 90 * math.sin(swing) + 25, shp[1] + 135)
        if cane: near_t = (shp[0] + 62, shp[1] + 95)
    else: near_t, far_t = hands
    trou = mulc((0.40, 0.37, 0.34), dim)
    leg(k2, a2, mulc(trou, 0.8))
    arm(far_t, mulc(robe, 0.78), 1)
    if bundle == "back":
        bc = (sh[0] - n[0] * 40 + u[0] * -15, sh[1] - n[1] * 40 + u[1] * -15)
        shape(ctx, ell(bc[0], bc[1], 42, 46), mulc((0.55, 0.32, 0.28), dim), seed=7)
        stroke(ctx, [(bc[0] - 30, bc[1] - 10), (bc[0] + 30, bc[1] + 8)], 4, col=mulc((0.85, 0.65, 0.3), dim), a=1)
    hem = 0.0 if kind != "woman" else 50
    kx = [k1[0], k2[0]]; ky = max(k1[1], k2[1])
    body = [(sh[0] + n[0] * 20 + u[0] * 8, sh[1] + n[1] * 20 + u[1] * 8), (sh[0] + n[0] * 30 - u[0] * 25, sh[1] + n[1] * 30 - u[1] * 25),
            (hip[0] + n[0] * 34, hip[1] + n[1] * 34), (max(kx) + 36 + hem * 0.3, ky + 10 + hem), ((max(kx) + min(kx)) / 2, ky + 18 + hem), (min(kx) - 36 - hem * 0.3, ky + 12 + hem),
            (hip[0] - n[0] * 36, hip[1] - n[1] * 36), (sh[0] - n[0] * 32 + u[0] * 6, sh[1] - n[1] * 32 + u[1] * 6),
            (sh[0] - n[0] * 12 + u[0] * 12, sh[1] - n[1] * 12 + u[1] * 12)]
    leg(k1, a1, trou)
    shape(ctx, body, robe, curve=True, seed=8)
    if SIL[0] is None and dim > 0.8:
        for k in range(3):
            stroke(ctx, [(hip[0] + n[0] * (10 - k * 14), hip[1]), (lerp(hip[0], max(kx), 0.7) - k * 14, ky + 20)], 1.6, a=0.3, seed=k)
    hc = (sh[0] + u[0] * 50 + n[0] * 18, sh[1] + u[1] * 50 + n[1] * 18)
    tube(ctx, [(sh[0] + n[0] * 6, sh[1] + n[1] * 6), (hc[0] - 4, hc[1] + 22)], 18, skin, lw=2.5, seed=9)
    ctx.save(); ctx.translate(*hc); ctx.rotate(P["lean"] * 0.35); ctx.scale(1.22, 1.22)
    white = mulc((0.93, 0.92, 0.88), dim)
    if kind == "woman":
        sc = mulc(robe, 1.15) if robe[0] < 0.5 else mulc((0.92, 0.9, 0.85), dim)
        shape(ctx, [(-40, -8), (-30, -38), (0, -44), (26, -30), (30, 0), (10, 30), (-40, 60), (-55, 30)], sc, curve=True, seed=10)
        shape(ctx, ell(4, 2, 26, 30), skin, seed=11)
        tube(ctx, ell(0, 0, 32, 36, a0=PI * 0.95, a1=PI * 1.75, n=10), 12, sc, lw=2, seed=12)
    else:
        if kind == "old": shape(ctx, ell(-12, 6, 23, 25), white, seed=13)
        shape(ctx, ell(0, 0, 29, 33), skin, seed=14)
        shape(ctx, ell(-7, 3, 7, 10), skin, lw=2, seed=15)
        capc = white if kind == "old" else mulc((0.25, 0.18, 0.12), dim)
        shape(ctx, ell(-2, -10, 31, 24, a0=PI, a1=2 * PI, n=12), capc, seed=16)
        if kind == "man": shape(ctx, [(-8, 14), (24, 16), (28, 28), (8, 38), (-10, 26)], mulc((0.22, 0.15, 0.1), dim), curve=True, seed=17)
    shape(ctx, [(25, -6), (39, 8), (27, 12)], skin, lw=2, seed=18)
    if kind == "old":
        shape(ctx, [(16, 14), (33, 13), (37, 22), (24, 24), (12, 21)], white, curve=True, lw=2, seed=19)
        stroke(ctx, [(4, -16), (22, -14)], 4, col=white, a=1)
    if SIL[0] is None:
        if fear > 0.3:
            ctx.set_source_rgb(0.96, 0.94, 0.9); ctx.arc(16, -4, 6, 0, 2 * PI); ctx.fill()
            ctx.set_source_rgb(0.1, 0.07, 0.05); ctx.arc(18, -4, 2.5, 0, 2 * PI); ctx.fill()
        else:
            ctx.set_source_rgba(0.12, 0.08, 0.06, 1); ctx.arc(16, -3, 2.8, 0, 2 * PI); ctx.fill()
            stroke(ctx, [(10, -7), (22, -6)], 2.2)
        stroke(ctx, [(6, 10), (16, 20)], 1.4, a=0.5)
    ctx.restore()
    wr_near = arm(near_t, robe, 1)
    if cane and wr_near:
        stroke(ctx, [(wr_near[0] - 6, wr_near[1] - 12), (wr_near[0] + 18, 4)], 7, col=mulc((0.42, 0.28, 0.16), dim), a=1, seed=20)
    if bundle == "head":
        shape(ctx, ell(hc[0] - 2, hc[1] - 48, 40, 20), mulc((0.45, 0.42, 0.55), dim), seed=21)
    ctx.restore()
    return P


def kid_pose(ph, run):
    lean = 0.08 + 0.2 * run
    bob = -abs(math.sin(ph)) * (3 + 6 * run)
    hip = (0, -96 + bob)
    u = (math.sin(lean), -math.cos(lean)); n = (math.cos(lean), math.sin(lean))
    sh = (hip[0] + u[0] * 62, hip[1] + u[1] * 62)
    return dict(lean=lean, hip=hip, u=u, n=n, sh=sh)


def kid_side(ctx, x, y, s, ph, run, shirt, girl, hand_world=None, dim=1.0):
    P = kid_pose(ph, run)
    hip, u, n, sh = P["hip"], P["u"], P["n"], P["sh"]
    skin = mulc((0.88, 0.66, 0.50), dim); shirt = mulc(shirt, dim)
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    A = 0.4 + 0.35 * run
    legs = []
    for p in (ph + PI, ph):
        th = A * math.sin(p); bend = 0.1 + (0.3 + 0.9 * run) * max(0, math.cos(p))
        k = (hip[0] + 48 * math.sin(th), hip[1] + 48 * math.cos(th))
        a = (k[0] + 47 * math.sin(th - bend), k[1] + 47 * math.cos(th - bend))
        legs.append((k, a))
    pants = mulc((0.32, 0.30, 0.34), dim)
    def leg(k, a, c):
        tube(ctx, [hip, k, a], 14, c, lw=2.5, seed=31)
        shape(ctx, [(a[0] - 6, a[1] - 4), (a[0] + 16, a[1] - 3), (a[0] + 17, a[1] + 5), (a[0] - 6, a[1] + 5)], mulc((0.3, 0.2, 0.14), dim), lw=2, seed=32)
    leg(*legs[0], mulc(pants, 0.8))
    sw = 0.6 * math.sin(ph)
    tube(ctx, [sh, (sh[0] - 30 * math.sin(sw) - 5, sh[1] + 30), (sh[0] - 50 * math.sin(sw) - 5, sh[1] + 55)], 12, mulc(shirt, 0.8), lw=2.5, seed=33)
    body = [(sh[0] + n[0] * 16, sh[1] + n[1] * 16), (hip[0] + n[0] * 20, hip[1] + n[1] * 20 + 12), (hip[0] - n[0] * 20, hip[1] - n[1] * 20 + 12),
            (sh[0] - n[0] * 16, sh[1] - n[1] * 16)]
    leg(*legs[1], pants)
    shape(ctx, body, shirt, curve=False, seed=34)
    hc = (sh[0] + u[0] * 34 + n[0] * 6, sh[1] + u[1] * 34 + n[1] * 6)
    hair = mulc((0.22, 0.13, 0.08), dim)
    if girl: shape(ctx, [(hc[0] - 34, hc[1] - 6), (hc[0] - 52, hc[1] + 10 + 6 * math.sin(ph)), (hc[0] - 30, hc[1] + 30), (hc[0] - 10, hc[1])], hair, curve=True, seed=35)
    shape(ctx, ell(hc[0], hc[1], 27, 28), skin, seed=36)
    shape(ctx, ell(hc[0] - 3, hc[1] - 6, 28, 22, a0=PI * 0.9, a1=PI * 2.05, n=12), hair, seed=37)
    shape(ctx, [(hc[0] + 24, hc[1] - 2), (hc[0] + 32, hc[1] + 6), (hc[0] + 24, hc[1] + 9)], skin, lw=1.8, seed=38)
    if SIL[0] is None:
        ctx.set_source_rgb(0.1, 0.07, 0.05); ctx.arc(hc[0] + 13, hc[1] - 1, 2.6, 0, 2 * PI); ctx.fill()
        stroke(ctx, [(hc[0] + 14, hc[1] + 14), (hc[0] + 20, hc[1] + 13)], 2, col=(0.4, 0.15, 0.1))
    if hand_world is not None:
        tgt = ((hand_world[0] - x) / s, (hand_world[1] - y) / s)
        e, wr = ik(sh, tgt, 36, 34, 1 if tgt[0] > sh[0] else -1)
        tube(ctx, [sh, e, wr], 12, shirt, lw=2.5, seed=39)
        shape(ctx, ell(wr[0], wr[1], 8, 8), skin, lw=2, seed=40)
    ctx.restore()


def cart(ctx, x, y, s, wa, dim=1.0):
    ctx.save(); ctx.translate(x, y); ctx.scale(s, s)
    wood = mulc((0.55, 0.38, 0.22), dim)
    shape(ctx, [(-90, -95), (75, -95), (80, -40), (-85, -40)], wood, seed=50)
    for k in range(3): stroke(ctx, [(-85, -80 + k * 14), (78, -80 + k * 14)], 1.6, a=0.5, seed=k)
    shape(ctx, [(-80, -95), (-70, -150), (-20, -175), (40, -170), (70, -130), (65, -95)], mulc((0.58, 0.28, 0.24), dim), curve=True, seed=51)
    for k in range(4): stroke(ctx, [(-60 + k * 35, -100), (-50 + k * 35, -160)], 3, col=mulc((0.90, 0.70, 0.35), dim), a=0.8, seed=k)
    shape(ctx, [(30, -175), (48, -200), (60, -178)], mulc((0.58, 0.28, 0.24), dim), seed=52)
    shape(ctx, ell(-35, -112, 22, 26), mulc((0.68, 0.42, 0.25), dim), seed=53)
    for wx in (-45, 45):
        shape(ctx, ell(wx, -32, 32, 32), mulc((0.42, 0.28, 0.16), dim), seed=54, lw=4)
        for k in range(4):
            a = wa + k * PI / 4
            stroke(ctx, [(wx - 28 * math.cos(a), -32 - 28 * math.sin(a)), (wx + 28 * math.cos(a), -32 + 28 * math.sin(a))], 3, a=0.9)
    ctx.restore()


# ------------------------------------------------------------------ exterior pieces
def broken_top(x, base, w, h, seed, jag=0.25):
    pts = [(x, base), (x, base - h * (0.85 + 0.15 * rnd(seed, 1)))]
    k = 4
    for i in range(1, k):
        pts.append((x + w * i / k, base - h * (1 - jag * rnd(seed, i + 2))))
    pts += [(x + w, base - h * (0.7 + 0.3 * rnd(seed, 9))), (x + w, base)]
    return pts


def smoke_thread(ctx, x, y, t, seed, h=520, a=0.35, col=(0.45, 0.43, 0.42)):
    for i in range(14):
        u = (i / 14 + t * 0.07 + rnd(seed, 3)) % 1.0
        px = x + u * 150 + math.sin(u * 5 + t * 0.8 + seed) * 28 * u
        wash(ctx, px, y - u * h, 12 + 70 * u, (12 + 70 * u) * 0.8, col, a * 1.6 * math.sin(PI * u) ** 0.7)


def open_book(ctx, cx, cy, pw, ph_, paper_l, paper_r, left_cb=None, right_cb=None, cover=(0.45, 0.17, 0.12), draw_left=True, draw_right=True):
    shape(ctx, [(cx - pw - 22, cy - ph_ / 2 + 6), (cx, cy - ph_ / 2 + 26), (cx + pw + 22, cy - ph_ / 2 + 6),
                (cx + pw + 22, cy + ph_ / 2 + 20), (cx, cy + ph_ / 2 + 38), (cx - pw - 22, cy + ph_ / 2 + 20)], cover, seed=60)
    for side, paper, cb, on in ((-1, paper_l, left_cb, draw_left), (1, paper_r, right_cb, draw_right)):
        if not on: continue
        page(ctx, cx, cy, pw, ph_, side, paper, cb)


def page_pts(cx, cy, pw, ph_, side):
    top = cr([(cx + side * pw, cy - ph_ / 2), (cx + side * pw * 0.5, cy - ph_ / 2 - 8), (cx + side * 3, cy - ph_ / 2 + 16)], False, 8)
    bot = cr([(cx + side * 3, cy + ph_ / 2 + 22), (cx + side * pw * 0.5, cy + ph_ / 2 + 6), (cx + side * pw, cy + ph_ / 2 + 2)], False, 8)
    return top + bot


def page(ctx, cx, cy, pw, ph_, side, paper, cb=None):
    for k in range(3, 0, -1):  # page stack
        pts = page_pts(cx, cy + k * 3, pw + k * 3, ph_, side)
        shape(ctx, pts, mulc(paper, 0.88), lw=1.5, ia=0.5, seed=61 + k, edge=0)
    pts = page_pts(cx, cy, pw, ph_, side)
    shape(ctx, pts, paper, lw=2.2, seed=64, edge=0.12)
    ctx.save(); path(ctx, pts); ctx.clip()
    g = cairo.LinearGradient(cx, 0, cx + side * pw * 0.28, 0)
    g.add_color_stop_rgba(0, 0.25, 0.15, 0.08, 0.35); g.add_color_stop_rgba(1, 0.25, 0.15, 0.08, 0)
    ctx.set_source(g); ctx.paint()
    if cb: cb(ctx, cx + side * pw / 2, cy + 8, pw, ph_)
    ctx.restore()


def ink_lines(ctx, x, y, pw, ph_, k, n=7, a=0.35):
    for i in range(n):
        yy = y - ph_ * 0.32 + i * ph_ * 0.1
        stroke(ctx, [(x + pw * 0.36, yy), (x - pw * (0.36 - 0.25 * rnd(i, k * 7)), yy + 2)], 3, a=a, seed=i + k)


# ------------------------------------------------------------------ scene 3: book from darkness, road behind
def scene_ext_book(ctx, t):
    p = eio(seg(t, 12.5, 16.6))
    z = lerp(1.8, 1.0, p)
    camera(ctx, 540, lerp(1470, 960, p), z)
    hy = 1000
    g = cairo.LinearGradient(0, -600, 0, hy)
    g.add_color_stop_rgb(0, 0.50, 0.54, 0.64); g.add_color_stop_rgb(0.65, 0.88, 0.74, 0.62); g.add_color_stop_rgb(1, 0.98, 0.83, 0.62)
    ctx.rectangle(-1000, -1000, 3200, hy + 1000); ctx.set_source(g); ctx.fill()
    glow(ctx, 720, hy - 10, 420, (1.0, 0.78, 0.5), 0.6)
    shape(ctx, ell(720, hy - 30, 60, 60), (1.0, 0.86, 0.62), lw=0, seed=70)
    blotches(ctx, -200, 100, 1300, 700, (0.95, 0.85, 0.75), 10, 11, 150, 300, 0.3)
    for i in range(-8, 16):
        bx = i * 95 + rnd(i, 5) * 30; bw = 60 + rnd(i, 6) * 60; bh = 40 + rnd(i, 7) * 140
        shape(ctx, broken_top(bx, hy + 4, bw, bh, i), (0.62, 0.55, 0.55), lw=1.6, ia=0.35, amp=1.2, seed=i, edge=0.1)
        if i % 5 == 1: smoke_thread(ctx, bx + bw / 2, hy - bh, t, i, h=380, a=0.28)
    ctx.rectangle(-1000, hy, 3200, 2000); g = cairo.LinearGradient(0, hy, 0, 2400)
    g.add_color_stop_rgb(0, 0.76, 0.62, 0.46); g.add_color_stop_rgb(1, 0.48, 0.36, 0.26); ctx.set_source(g); ctx.fill()
    road = [(520, hy), (560, hy), (1100, 2300), (-20, 2300)]
    shape(ctx, road, (0.84, 0.72, 0.56), seed=71, lw=2, ia=0.4)
    for k in (-1, 1): stroke(ctx, [(540 + k * 6, hy + 8), (540 + k * 260, 2300)], 3, a=0.25, seed=k + 72)
    for i in range(30):
        x = lerp(-200, 1300, rnd(i, 80)); y = lerp(hy + 60, 2300, rnd(i, 81) ** 0.7)
        shape(ctx, ell(x, y, 8 + 14 * rnd(i, 82), 5 + 8 * rnd(i, 82)), (0.55, 0.45, 0.36), lw=1.5, seed=i)
    # distant old man with cane
    SIL[0] = (0.25, 0.20, 0.20, 0.85)
    person_side(ctx, 548, hy + 46, 0.16, t * 3.0, 0.0, "old", cane=True)
    SIL[0] = None
    # the open book
    rev = eout(seg(t, 16.7, 17.25))
    def left(ctx, x, y, pw, ph_):
        SIL[0] = (0.25, 0.15, 0.1, 0.75)
        person_side(ctx, x - 20, y + 120, 0.6, 1.0, 0.0, "old", cane=True)
        SIL[0] = None
        stroke(ctx, [(x - pw * 0.4, y + 125), (x + pw * 0.4, y + 120)], 3, a=0.6)
    def right(ctx, x, y, pw, ph_):
        draw_text(ctx, "التعب", 150, (0.32, 0.12, 0.07), x, y - 10, reveal=rev, rot=-0.03)
        stroke(ctx, [(x + pw * 0.3, y + 90), (x - pw * 0.3 * (2 * rev - 1), y + 96)], 4, col=(0.45, 0.15, 0.1), a=0.7 * rev)
    open_book(ctx, 540, 1480, 420, 540, (0.96, 0.90, 0.76), (0.96, 0.90, 0.76), left, right)
    ctx.identity_matrix()
    d = 1 - eout(seg(t, 12.3, 15.0))
    if d > 0:
        r = lerp(380, 1800, 1 - d)
        bx, by = W / 2, H / 2 + (1480 - lerp(1470, 960, p)) * z
        g = cairo.RadialGradient(bx, by, r * 0.35, bx, by, r)
        g.add_color_stop_rgba(0, 0, 0, 0, d * 0.25); g.add_color_stop_rgba(1, 0, 0, 0, min(1, d * 1.3))
        ctx.set_source(g); ctx.paint()
        f = 1 - seg(t, 12.24, 12.9)
        ctx.set_source_rgba(0, 0, 0, f); ctx.paint()


# ------------------------------------------------------------------ scene 4: top-down book, pages lose colour
def paper_k(k): return lerpc((0.97, 0.91, 0.76), (0.75, 0.74, 0.71), k)


def page_art(ctx, x, y, pw, ph_, k):
    x0, y0, w, h = x - pw * 0.40, y - ph_ * 0.40, pw * 0.8, ph_ * 0.8
    shape(ctx, [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], gray((0.98, 0.80, 0.50), k), lw=2.5, seed=80, edge=0.2)
    ctx.save(); ctx.rectangle(x0, y0, w, h); ctx.clip()
    if k < 0.8: shape(ctx, ell(x0 + w * 0.75, y0 + h * 0.22, 40, 40), gray((0.98, 0.58, 0.22), k) + (1 - k,), lw=2, ia=1 - k, seed=81)
    if k > 0.3:
        for c in range(3): shape(ctx, ell(x0 + w * (0.2 + 0.3 * c), y0 + h * 0.18, 70, 28), (0.55, 0.55, 0.56, min(1, (k - 0.3) * 2)), lw=0, seed=82 + c)
    shape(ctx, [(x0 - 10, y0 + h * 0.75), (x0 + w * 0.4, y0 + h * 0.68), (x0 + w + 10, y0 + h * 0.72), (x0 + w + 10, y0 + h + 10), (x0 - 10, y0 + h + 10)],
          gray((0.66, 0.60, 0.30), k), lw=2, seed=85)
    hx, hb = x0 + w * 0.55, y0 + h * 0.74
    hh = 130 * (1 - 0.45 * k)
    shape(ctx, broken_top(hx, hb, 120, hh, 7, jag=0.05 + 0.6 * k), gray((0.94, 0.86, 0.70), k), lw=2.5, seed=86)
    if k < 0.4: shape(ctx, ell(hx + 60, hb - hh, 45, 40, a0=PI, a1=2 * PI, n=12), gray((0.35, 0.55, 0.6), k), lw=2.5, seed=87)
    shape(ctx, [(hx + 45, hb), (hx + 45, hb - 50), (hx + 75, hb - 50), (hx + 75, hb)], gray((0.45, 0.28, 0.18), k), lw=2, seed=88)
    tx, tb = x0 + w * 0.22, y0 + h * 0.76
    stroke(ctx, [(tx, tb), (tx + 4, tb - 80), (tx - 20, tb - 130)], 12, col=gray((0.42, 0.30, 0.20), k), a=1)
    stroke(ctx, [(tx + 4, tb - 80), (tx + 34, tb - 125)], 8, col=gray((0.42, 0.30, 0.20), k), a=1)
    if k < 0.85:
        for c in range(5): shape(ctx, ell(tx - 10 + 26 * math.cos(c * 1.3), tb - 135 + 18 * math.sin(c * 1.7), 34, 22), gray((0.42, 0.56, 0.26), k) + (1 - k,), lw=1.5, ia=1 - k, seed=89 + c)
    if k > 0.6:
        for i in range(26):
            rx = x0 + rnd(i, 90) * w; ry = y0 + rnd(i, 91) * h
            stroke(ctx, [(rx, ry), (rx - 10, ry + 40)], 2, col=(0.4, 0.4, 0.42), a=(k - 0.6) * 2)
    ctx.restore()


def scene_top_book(ctx, t):
    z = lerp(1.0, 1.08, seg(t, 17.3, 23.9))
    camera(ctx, 540, 960, z, rot=-0.025)
    ctx.set_source_rgb(0.30, 0.20, 0.13); ctx.paint()
    for i in range(-2, 12):
        shape(ctx, [(-200, i * 200), (1300, i * 200 + 8), (1300, i * 200 + 196), (-200, i * 200 + 190)], (0.33 + 0.04 * rnd(i, 3), 0.22, 0.14), lw=2, ia=0.5, seed=i, edge=0.15)
        for j in range(3): stroke(ctx, [(-200, i * 200 + 40 + j * 55), (500, i * 200 + 50 + j * 50), (1300, i * 200 + 35 + j * 58)], 1.5, a=0.2, curve=True, seed=i * 3 + j)
    glow(ctx, 200, 300, 900, (1.0, 0.8, 0.55), 0.25)
    cx, cy, pw, ph_ = 540, 960, 470, 700
    t_flip0, fd, nfl = 19.85, 0.2, 6
    if t < t_flip0:
        kl, kr = 0.0, 0.0
    elif t < t_flip0 + fd * nfl:
        j = int((t - t_flip0) / fd); kl = (j + 1) / nfl; kr = j / nfl
    else:
        kl, kr = 1.0, 1.0
    rev1 = eout(seg(t, 18.4, 19.5)); rev2 = eout(seg(t, 21.0, 22.5))
    def left(ctx, x, y, pw_, ph2): page_art(ctx, x, y, pw_, ph2, kl)
    def right(ctx, x, y, pw_, ph2):
        if t < t_flip0:
            draw_text(ctx, "كان يا مكان", 96, (0.50, 0.18, 0.10), x, y - 40, reveal=rev1)
            for s_ in (-1, 1): stroke(ctx, ell(x + s_ * 150, y + 70, 18, 18, n=10), 3, col=(0.75, 0.5, 0.2), a=0.8)
            stroke(ctx, [(x + 120, y + 70), (x - 120, y + 70)], 3, col=(0.75, 0.5, 0.2), a=0.8)
        elif t < t_flip0 + fd * nfl:
            ink_lines(ctx, x, y, pw_, ph2, int(kr * 10), a=0.35 * (1 - kr))
        else:
            draw_text(ctx, "ليت ما كان", 96, (0.22, 0.22, 0.23), x, y - 40, reveal=rev2)
            stroke(ctx, [(x + 120, y + 70), (x - 120, y + 70)], 3, col=(0.35, 0.35, 0.36), a=0.7 * rev2)
    close = eio(seg(t, 23.2, 23.85))
    cover = (0.42, 0.16, 0.11)
    open_book(ctx, cx, cy, pw, ph_, paper_k(kl), paper_k(kr), left, right, cover=cover if close < 0.5 else (0.3, 0.2, 0.13, 0),
              draw_right=close == 0)
    if close >= 0.5:  # cover of the right half is now under the closing board: repaint the table there
        pass
    if t_flip0 <= t < t_flip0 + fd * nfl:
        j = int((t - t_flip0) / fd); u = (t - t_flip0 - j * fd) / fd
        th = eio(u) * PI
        k = math.cos(th)
        ctx.save(); ctx.translate(cx, 0); ctx.scale(abs(k) + 0.001 if k > 0 else -(abs(k) + 0.001), 1); ctx.translate(-cx, 0)
        if k > 0:
            page(ctx, cx, cy, pw, ph_, -1, paper_k(j / nfl), lambda c, x, y, a, b: page_art(c, x, y, a, b, j / nfl))
        else:
            ctx.scale(-1, 1); ctx.translate(-2 * cx, 0)
            page(ctx, cx, cy, pw, ph_, 1, paper_k((j + 1) / nfl), lambda c, x, y, a, b: ink_lines(c, x, y, a, b, j))
        ctx.restore()
        wash(ctx, cx + (-1 if k > 0 else 1) * pw * abs(k), cy, 60, ph_ * 0.6, (0.1, 0.05, 0.02), 0.35 * math.sin(th))
    if close > 0:
        th = close * PI; k = math.cos(th)
        ctx.save(); ctx.translate(cx, 0); ctx.scale(k if abs(k) > 0.001 else 0.001, 1); ctx.translate(-cx, 0)
        if k > 0:
            page(ctx, cx, cy, pw, ph_, 1, paper_k(1.0), lambda c, x, y, a, b: draw_text(c, "ليت ما كان", 96, (0.22, 0.22, 0.23), x, y - 40))
        else:
            shape(ctx, [(cx, cy - ph_ / 2 - 4), (cx + pw + 22, cy - ph_ / 2 + 6), (cx + pw + 22, cy + ph_ / 2 + 20), (cx, cy + ph_ / 2 + 30)],
                  cover, seed=66)
            stroke(ctx, [(cx + 40, cy - ph_ / 2 + 30), (cx + 40, cy + ph_ / 2)], 3, col=(0.6, 0.4, 0.2), a=0.6)
            shape(ctx, ell(cx + pw / 2 + 10, cy, 70, 70), None, lw=3, ink=(0.75, 0.55, 0.25), ia=0.7, seed=67)
        ctx.restore()
        wash(ctx, cx - pw * 0.5, cy, pw * 0.8, ph_ * 0.6, (0.05, 0.03, 0.02), 0.35 * math.sin(th))


# ------------------------------------------------------------------ scene 5 / 7b: old man portrait
def portrait(ctx, t, fear=0.0, blink=0.0, sweat_t=0.0):
    skin = (0.80, 0.60, 0.46)
    shape(ctx, ell(358, 800, 30, 52), skin, seed=200)
    shape(ctx, ell(722, 800, 30, 52), skin, seed=201)
    shape(ctx, [(470, 990), (610, 990), (628, 1190), (452, 1190)], mulc(skin, 0.9), seed=202)
    stroke(ctx, [(500, 1030), (490, 1160)], 2.5, a=0.5); stroke(ctx, [(580, 1030), (592, 1160)], 2.5, a=0.5)
    robe = (0.70, 0.64, 0.54)
    shape(ctx, [(-60, 1960), (-30, 1380), (160, 1200), (420, 1130), (540, 1300), (660, 1130), (920, 1200), (1110, 1380), (1140, 1960)], robe, curve=True, seed=203)
    shape(ctx, [(640, 1160), (900, 1210), (1080, 1400), (1100, 1960), (820, 1960), (760, 1500)], (0.82, 0.80, 0.76), curve=True, seed=204)
    stroke(ctx, [(420, 1140), (540, 1310), (660, 1140)], 3.5)
    for i in range(6): stroke(ctx, [(200 + i * 60, 1400 + i * 30), (230 + i * 50, 1700 + i * 20)], 1.6, a=0.25, seed=i)
    head = [(540, 548), (672, 600), (720, 735), (706, 880), (652, 990), (592, 1036), (540, 1046), (488, 1036), (428, 990), (374, 880), (360, 735), (408, 600)]
    shape(ctx, head, skin, curve=True, seed=205)
    if SIL[0] is None:
        wash(ctx, 430, 900, 50, 70, (0.55, 0.35, 0.25), 0.28); wash(ctx, 650, 900, 50, 70, (0.55, 0.35, 0.25), 0.28)
        wash(ctx, 540, 700, 150, 60, (0.95, 0.75, 0.6), 0.2)
    shape(ctx, ell(540, 640, 168, 98, a0=PI, a1=2 * PI, n=16), (0.93, 0.92, 0.88), seed=206)
    for i in range(14): ctx.set_source_rgba(0.6, 0.58, 0.55, 0.6); ctx.arc(400 + i * 21, 600 + 12 * math.sin(i), 2.5, 0, 2 * PI); ctx.fill()
    for sx in (-1, 1):
        for k in range(5): stroke(ctx, [(540 + sx * 172, 660 + k * 8), (540 + sx * (182 - k * 2), 740 + k * 10)], 4, col=(0.95, 0.95, 0.93), a=1, seed=k)
    for k, yy in enumerate((668, 692, 715)):
        stroke(ctx, [(450, yy + 4), (500, yy - 3), (540, yy + 2), (590, yy - 4), (632, yy + 3)], 2.6, a=0.55, seed=k, curve=True)
    for sx in (-1, 1):
        ex = 540 + sx * 75; ey = 790
        lid = clamp(lerp(0.50, 0.05, fear) + blink)
        inner = ex - sx * 40; outer = ex + sx * 40
        bro = [(outer, 745 - 25 * fear + 8 * (1 - fear)), (ex, 730 - 30 * fear), (inner, 738 - 45 * fear)]
        shape(ctx, cr(bro, False) + [(inner, 750 - 45 * fear), (ex, 744 - 30 * fear), (outer, 755 - 25 * fear)], (0.92, 0.92, 0.9), lw=2, seed=210 + sx)
        eye = ell(ex, ey, 40, 18 + 6 * fear, n=20)
        shape(ctx, eye, (0.95, 0.91, 0.85), lw=2.4, seed=212 + sx, edge=0.1)
        if SIL[0] is None:
            ctx.save(); path(ctx, eye); ctx.clip()
            ctx.set_source_rgb(0.32, 0.21, 0.13); ctx.arc(ex + sx * 2, ey + 2, 15 - 3 * fear, 0, 2 * PI); ctx.fill()
            ctx.set_source_rgb(0.06, 0.04, 0.03); ctx.arc(ex + sx * 2, ey + 2, 6 - 2 * fear, 0, 2 * PI); ctx.fill()
            ctx.set_source_rgb(1, 1, 1); ctx.arc(ex + sx * 2 + 5, ey - 3, 3, 0, 2 * PI); ctx.fill()
            ly = ey - 25 + 50 * lid
            ctx.rectangle(ex - 50, ey - 40, 100, ly - (ey - 40)); ctx.set_source_rgb(0.74, 0.54, 0.41); ctx.fill()
            ctx.restore()
            stroke(ctx, [(ex - 40, ey), (ex, ey - 25 + 50 * lid + 2), (ex + 40, ey)], 3.2, curve=True, seed=214 + sx)
            stroke(ctx, ell(ex, ey - 6, 44, 30, a0=PI * 1.15, a1=PI * 1.85, n=10), 2, a=0.5, seed=216 + sx)
            stroke(ctx, ell(ex, ey + 14, 36, 16, a0=0.2, a1=PI - 0.2, n=10), 2, a=0.5, seed=218 + sx)
            stroke(ctx, ell(ex, ey + 24, 34, 18, a0=0.3, a1=PI - 0.3, n=10), 1.6, a=0.35, seed=220 + sx)
            for k in range(3): stroke(ctx, [(outer + sx * 4, ey - 6 + k * 9), (outer + sx * 24, ey - 12 + k * 13)], 1.6, a=0.5, seed=k)
    stroke(ctx, [(528, 790), (522, 860), (512, 885)], 2.6, a=0.6, curve=True)
    stroke(ctx, [(504, 880), (520, 902), (545, 908), (570, 898), (578, 880)], 2.8, curve=True)
    for sx in (-1, 1): stroke(ctx, [(540 + sx * 45, 888), (540 + sx * 72, 950), (540 + sx * 74, 995)], 2.4, a=0.55, curve=True, seed=sx)
    mo = 0.0 + fear
    if mo > 0.1:
        shape(ctx, ell(540, 988, 28, 8 + 16 * mo), (0.30, 0.08, 0.06), lw=2.5, seed=225)
    else:
        stroke(ctx, [(505, 985), (540, 980), (575, 986)], 3, curve=True)
    must = [(540, 918), (582, 910), (628, 928), (656, 962), (618, 958), (578, 948), (540, 954), (502, 948), (462, 958), (424, 962), (452, 928), (498, 910)]
    shape(ctx, must, (0.95, 0.94, 0.90), curve=True, seed=226)
    for i in range(10): stroke(ctx, [(460 + i * 18, 925), (452 + i * 20, 952)], 1.4, col=(0.6, 0.58, 0.55), a=0.6, seed=i)
    if SIL[0] is None:
        for i in range(40):
            ctx.set_source_rgba(0.9, 0.9, 0.88, 0.8); ctx.arc(480 + rnd(i, 3) * 120, 1000 + rnd(i, 4) * 35, 1.6, 0, 2 * PI); ctx.fill()
        for i in range(70):
            ctx.set_source_rgba(0.50, 0.40, 0.30, 0.45); ctx.arc(rnd(i, 5) * 1080, 600 + rnd(i, 6) * 1300, 1.5 + 2.5 * rnd(i, 7), 0, 2 * PI); ctx.fill()
        for i, (sx_, sy_) in enumerate(((500, 660), (612, 700), (700, 770), (395, 760), (560, 735))):
            yy = sy_ + 35 * ((sweat_t * 0.4 + rnd(i, 9)) % 1.0)
            shape(ctx, [(sx_, yy - 12), (sx_ + 7, yy + 2), (sx_, yy + 8), (sx_ - 7, yy + 2)], (0.82, 0.88, 0.95, 0.85), lw=1.5, ia=0.5, curve=True, seed=230 + i)
            ctx.set_source_rgba(1, 1, 1, 0.9); ctx.arc(sx_ - 2, yy, 2, 0, 2 * PI); ctx.fill()


def scene_portrait(ctx, t):
    p = eio(seg(t, 23.96, 27.4))
    camera(ctx, 540, lerp(900, 800, p), lerp(1.0, 1.35, p))
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, 0.86, 0.83, 0.76); g.add_color_stop_rgb(1, 0.70, 0.64, 0.56)
    ctx.rectangle(-1000, -1000, 3000, 4000); ctx.set_source(g); ctx.fill()
    blotches(ctx, -200, 0, 1300, 1900, (0.62, 0.56, 0.5), 18, 21, 150, 320, 0.35)
    for i in range(-3, 12): shape(ctx, broken_top(i * 110, 1250, 90, 120 + 120 * rnd(i, 3), i), (0.70, 0.66, 0.62, 0.7), lw=1.5, ia=0.25, seed=i)
    blink = 1.0 if 25.4 < t < 25.53 else 0.0
    portrait(ctx, t, 0.0, blink, sweat_t=t)
    ctx.identity_matrix()
    draw_text(ctx, "70", 240, (0.28, 0.17, 0.10), 830, 420, reveal=eout(seg(t, 26.3, 26.9)), rot=-0.06)
    r = eout(seg(t, 26.6, 27.1))
    if r > 0: stroke(ctx, ell(830, 430, 150 * r + 10, 110 * r + 10, a0=-PI * 0.3, a1=-PI * 0.3 + 2 * PI * r, n=24), 4, col=(0.28, 0.17, 0.10), a=0.7)


# ------------------------------------------------------------------ road world (scenes 6-8)
CROWD = []
for i in range(-8, 30):
    kind = ["man", "woman", "kid", "woman", "man", "kid", "woman"][i % 7]
    CROWD.append(dict(x0=i * 175 + rnd(i, 1) * 70, y=598 + rnd(i, 2) * 30 - 15, s=0.82 + 0.18 * rnd(i, 3), v=55 + 20 * rnd(i, 4),
                      kind=kind, col=[(0.55, 0.50, 0.45), (0.30, 0.30, 0.38), (0.50, 0.30, 0.25), (0.40, 0.42, 0.35), (0.62, 0.58, 0.50)][i % 5],
                      bundle=["back", None, "head", None, "back"][i % 5] if kind != "kid" else None, ph=rnd(i, 5) * 6))
OLD_X0 = 760


def rain_streaks(ctx, t, amt, seed=0):
    if amt <= 0: return
    n = int(170 * amt)
    for i in range(n):
        sp = 2600 + 900 * rnd(i, seed + 1)
        y = (rnd(i, seed + 2) * 2300 + t * sp) % 2300 - 200
        x = rnd(i, seed + 3) * 1300 - 120 + y * 0.18
        L = 80 + 120 * rnd(i, seed + 4)
        ctx.set_source_rgba(0.42, 0.42, 0.44, 0.55 * amt); ctx.set_line_width(2 + 2 * rnd(i, seed + 5))
        ctx.move_to(x, y); ctx.line_to(x - L * 0.18, y - L); ctx.stroke()


def dust_puffs(ctx, t, xs, y, amt, seed=0):
    if amt <= 0: return
    for i, x in enumerate(xs):
        for k in range(3):
            age = (t * 1.6 + rnd(i * 3 + k, seed)) % 1.0
            wash(ctx, x + (rnd(i * 3 + k, seed + 1) - 0.5) * 120 - age * 40, y - 10 - age * 40, 30 + 70 * age, 30 + 70 * age,
                 (0.62, 0.55, 0.46), 0.5 * amt * (1 - age))


def road_world(ctx, t, camx, camy, z, sunset=0.0, snipers=0.0, crowd_run=0.0, crowd=True, old=True, group=None, rain=0.0, shake=(0, 0)):
    def layer(f):
        ctx.save(); ctx.translate(W / 2 + shake[0], H / 2 + shake[1]); ctx.scale(z, z); ctx.translate(-camx * f, -camy * f)
    def vis(f, m=400):
        half = W / 2 / z + m
        return camx * f - half, camx * f + half
    hy = H / 2 + shake[1] + (0 - camy * 0.25) * z
    top = lerpc((0.74, 0.76, 0.78), (0.40, 0.34, 0.40), sunset)
    hor = lerpc((0.92, 0.89, 0.82), (0.92, 0.55, 0.36), sunset)
    g = cairo.LinearGradient(0, hy - 1500 * z, 0, hy)
    g.add_color_stop_rgb(0, *top); g.add_color_stop_rgb(1, *hor)
    ctx.set_source(g); ctx.paint()
    sx_, sy_ = 760, hy - lerp(700, 60, sunset) * z
    glow(ctx, sx_, sy_, 500 * z + 200, lerpc((1, 0.95, 0.85), (1, 0.6, 0.3), sunset), 0.5)
    shape(ctx, ell(sx_, sy_, 55 * z + 10, 55 * z + 10), lerpc((1, 0.97, 0.9), (1.0, 0.62, 0.38), sunset) + (0.9,), lw=0, seed=300)
    blotches(ctx, -100, hy - 1400 * z, 1200, hy - 100 * z, (0.98, 0.95, 0.9), 8, 31, 150, 350, 0.25)
    # far ruins
    layer(0.25)
    x0, x1 = vis(0.25)
    farc = lerpc((0.68, 0.67, 0.66), (0.62, 0.46, 0.44), sunset)
    for i in range(int(x0 // 150) - 1, int(x1 // 150) + 2):
        bx = i * 150 + rnd(i, 1) * 40; bw = 90 + rnd(i, 2) * 80; bh = 80 + rnd(i, 3) * 200
        shape(ctx, broken_top(bx, 8, bw, bh, i), farc, lw=2, ia=0.3, amp=1.5, seed=i, edge=0.12)
        if i % 4 == 0: smoke_thread(ctx, bx + bw / 2, -bh, t, i, h=600, a=0.3)
    ctx.restore()
    ctx.rectangle(-10, hy, W + 20, H - hy + 20)
    g = cairo.LinearGradient(0, hy, 0, hy + 1400 * z)
    g.add_color_stop_rgb(0, *lerpc((0.74, 0.66, 0.56), (0.66, 0.48, 0.38), sunset)); g.add_color_stop_rgb(1, *lerpc((0.55, 0.46, 0.36), (0.42, 0.30, 0.24), sunset))
    ctx.set_source(g); ctx.fill()
    # mid buildings (rooftop watchers live here)
    layer(0.55)
    x0, x1 = vis(0.55)
    midc = lerpc((0.60, 0.57, 0.54), (0.50, 0.38, 0.36), sunset)
    for i in range(int(x0 // 280) - 1, int(x1 // 280) + 2):
        tall = i % 3 == 1
        bx = i * 280 + rnd(i, 11) * 60; bw = 200 + rnd(i, 12) * 110; bh = (650 + 120 * rnd(i, 13)) if tall else (260 + 300 * rnd(i, 14))
        pts = [(bx, 220), (bx, 220 - bh), (bx + bw, 220 - bh), (bx + bw, 220)] if tall else broken_top(bx, 220, bw, bh, i + 50, jag=0.4)
        shape(ctx, pts, midc, lw=2.4, ia=0.5, seed=i + 7, edge=0.2)
        for r_ in range(int(bh // 110)):
            for c in range(int(bw // 80)):
                if rnd(i * 31 + r_ * 7 + c, 15) < 0.75:
                    wx, wy = bx + 30 + c * 80, 220 - bh + 50 + r_ * 110
                    shape(ctx, [(wx, wy), (wx + 34, wy), (wx + 34, wy + 48), (wx, wy + 48)], mulc(midc, 0.45), lw=1.5, ia=0.4, amp=1.5, seed=r_ + c, edge=0)
        if tall:
            stroke(ctx, [(bx - 6, 220 - bh), (bx + bw + 6, 220 - bh)], 7, col=mulc(midc, 0.6), a=1)
            if snipers > 0:
                for k in range(2):
                    px = bx + bw * (0.3 + 0.45 * k)
                    py = 220 - bh
                    sc = (0.16, 0.15, 0.17)
                    shape(ctx, ell(px, py - 22, 13, 15), sc, lw=0, seed=k)
                    shape(ctx, [(px - 26, py), (px - 18, py - 12), (px + 18, py - 12), (px + 26, py)], sc, lw=0, seed=k + 3)
                    stroke(ctx, [(px + 8, py - 14), (px + 60, py - 18)], 4, col=sc, a=1)
                    fl = max(0.0, math.sin(t * (2.2 + rnd(i, k + 20)) + rnd(i, k + 21) * 9)) ** 14 * snipers
                    if fl > 0.02:
                        glow(ctx, px + 40, py - 18, 80, (1, 1, 0.92), fl)
                        ctx.set_source_rgba(1, 1, 0.95, fl); ctx.set_line_width(2.5)
                        ctx.move_to(px + 18, py - 18); ctx.line_to(px + 62, py - 18); ctx.move_to(px + 40, py - 40); ctx.line_to(px + 40, py + 4); ctx.stroke()
        elif rnd(i, 16) < 0.4: smoke_thread(ctx, bx + bw * 0.5, 220 - bh, t, i + 3, h=500, a=0.25)
    ctx.restore()
    # rubble mounds
    layer(0.75)
    x0, x1 = vis(0.75)
    for i in range(int(x0 // 230) - 1, int(x1 // 230) + 2):
        bx = i * 230 + rnd(i, 41) * 80
        shape(ctx, [(bx - 140, 400), (bx - 60, 330 - 40 * rnd(i, 42)), (bx + 20, 350), (bx + 90, 320 - 30 * rnd(i, 43)), (bx + 170, 400)],
              lerpc((0.62, 0.56, 0.48), (0.55, 0.42, 0.34), sunset), curve=True, lw=2, ia=0.45, seed=i + 40)
        for k in range(3):
            stroke(ctx, [(bx - 60 + k * 50, 360), (bx - 40 + k * 50, 345)], 6, col=(0.4, 0.36, 0.33), a=0.7)
    ctx.restore()
    # road
    layer(1.0)
    x0, x1 = vis(1.0, 800)
    roadc = lerpc((0.82, 0.73, 0.60), (0.76, 0.58, 0.46), sunset)
    shape(ctx, [(x0, 470), (x1, 478), (x1, 690), (x0, 684)], roadc, lw=2, ia=0.4, seed=400, amp=3)
    for k in range(3): stroke(ctx, [(x0, 520 + k * 55), (x1, 525 + k * 55)], 3, a=0.18, seed=k + 401)
    for i in range(int(x0 // 60), int(x1 // 60) + 1):
        if rnd(i, 402) < 0.5:
            shape(ctx, ell(i * 60, 480 + rnd(i, 403) * 200, 6 + 8 * rnd(i, 404), 4 + 5 * rnd(i, 404)), (0.55, 0.47, 0.38), lw=1.2, seed=i)
    feet = []
    if crowd:
        movers = []
        for c in CROWD:
            spd = c["v"] * (1 + 3.0 * crowd_run)
            x = c["x0"] + c["v"] * min(t, 32.76) + spd * max(0, t - 32.76) - 2000
            movers.append((c["y"], x, c))
        if old: movers.append((600, OLD_X0 + 42 * min(t, 32.76) + 120 * max(0, t - 32.76), None))
        for y, x, c in sorted(movers, key=lambda m: m[0]):
            if not (x0 < x < x1): continue
            tq = math.floor(t * 12) / 12
            if c is None:
                person_side(ctx, x, y, 1.0, tq * 3.4 + 0.5, crowd_run, "old", cane=crowd_run < 0.5, bundle="back", fear=crowd_run)
            elif c["kind"] == "kid":
                kid_side(ctx, x, y, c["s"], tq * 5.0 * (1 + crowd_run) + c["ph"], crowd_run, c["col"], c["x0"] % 2 > 1, dim=0.9)
            else:
                person_side(ctx, x, y, c["s"], tq * 3.8 * (1 + crowd_run) + c["ph"], crowd_run, c["kind"], robe=c["col"], bundle=c["bundle"], dim=0.88)
            feet.append(x)
    if group is not None: feet += group(ctx)
    dust_puffs(ctx, t, feet, 620, rain if group is None else max(rain, 0.6), seed=7)
    ctx.restore()
    # foreground
    layer(1.5)
    x0, x1 = vis(1.5, 600)
    for i in range(int(x0 // 170) - 1, int(x1 // 170) + 2):
        bx = i * 170 + rnd(i, 51) * 70
        if rnd(i, 53) < 0.55:
            sz = 0.5 + 0.6 * rnd(i, 54)
            shape(ctx, [(bx - 70 * sz, 1010), (bx - 40 * sz, 1010 - 90 * sz), (bx + 30 * sz, 1010 - 100 * sz), (bx + 80 * sz, 1010)],
                  lerpc((0.52, 0.45, 0.36), (0.42, 0.30, 0.24), sunset), curve=True, lw=3, seed=i + 500)
        for k in range(4):
            stroke(ctx, [(bx + 90 + k * 8, 1010), (bx + 80 + k * 14 + 8 * math.sin(t * 2 + k), 940 - 20 * rnd(i, k))], 3, col=(0.48, 0.42, 0.25), a=0.9, seed=k)
    ctx.restore()
    rain_streaks(ctx, t, rain)


def scene_road6(ctx, t):
    p = eio(seg(t, 27.1, 30.0)); q = eio(seg(t, 29.6, 31.68))
    camx = lerp(600, 1350, p) + 40 * q
    camy = lerp(380, -520, q)
    road_world(ctx, t, camx, camy, 1.15, snipers=seg(t, 29.9, 30.6))


def scene_s7(ctx, t):
    if t < 33.25:
        ox = OLD_X0 + 42 * min(t, 32.76) + 120 * max(0, t - 32.76)
        pi_ = eout(seg(t, 32.76, 32.76 + 5 / FPS))
        z = lerp(1.3, 1.85, pi_)
        cy = lerp(370, 330, pi_)
        sh = (0, 0)
        if 32.76 <= t < 32.76 + 10 / FPS:
            a = 22 * (1 - (t - 32.76) / (10 / FPS))
            sh = (a * (rnd(int(t * 30), 1) - 0.5) * 2, a * (rnd(int(t * 30), 2) - 0.5) * 2)
        road_world(ctx, t, ox + 30, cy, z, snipers=0.6, crowd_run=seg(t, 32.76, 33.1), rain=eio(seg(t, 32.45, 32.95)), shake=sh)
    else:
        a = 10 * max(0, 1 - (t - 33.25) / 0.3)
        ctx.translate(a * (rnd(int(t * 30), 3) - 0.5) * 2, a * (rnd(int(t * 30), 4) - 0.5) * 2)
        camera(ctx, 540, 820, lerp(1.25, 1.4, seg(t, 33.25, 33.8)))
        ctx.set_source_rgb(0.62, 0.58, 0.55); ctx.paint()
        blotches(ctx, -200, 0, 1300, 1900, (0.45, 0.42, 0.42), 14, 41, 150, 320, 0.4)
        portrait(ctx, t, fear=1.0, sweat_t=t)
        ctx.identity_matrix()
        rain_streaks(ctx, t, 0.9, seed=5)
        dust_puffs(ctx, t, [200, 540, 880], 1750, 0.7, seed=9)


GROUP_X0 = 5200
def s8_dist(t):
    u = max(0, t - 33.8)
    return 230 * u + 34 * u * u


def scene_s8(ctx, t):
    d = s8_dist(t)
    mx = GROUP_X0 + d
    po = eio(seg(t, 39.2, 41.2))
    z = lerp(1.7, 0.45, po)
    camx = mx + 40 - 20 * po + 10 * math.sin(t * 1.1)
    camy = lerp(372, 260, po)
    tq = math.floor(t * 12) / 12
    dq = s8_dist(tq)
    run = 0.85
    def group(ctx):
        ph = dq / 150 * 2 * PI
        P = man_pose(ph, run)
        sh = (P["sh"][0] + P["n"][0] * 4, P["sh"][1] + P["n"][1] * 4)
        near_t = (85, -148 + P["hip"][1] + 172)
        far_t = (-30, -160 + P["hip"][1] + 172)
        _, wn = ik(sh, near_t, 78, 76, 1); _, wf = ik(sh, far_t, 78, 76, 1)
        ky = 600
        kph = dq / 95 * 2 * PI
        kid_side(ctx, mx - 78, ky - 16, 0.95, kph + 1.3, 1.0, (0.62, 0.30, 0.24), True, hand_world=(mx + wf[0], ky + wf[1]), dim=0.8)
        cx_ = mx - 270
        rope_a = (cx_ + 80, ky - 70); rope_b = (mx + P["hip"][0] - 25, ky + P["hip"][1] + 10)
        ctx.set_source_rgba(0.35, 0.25, 0.15, 1); ctx.set_line_width(5)
        ctx.move_to(*rope_a); ctx.curve_to(rope_a[0] + 60, rope_a[1] + 30, rope_b[0] - 60, rope_b[1] + 30, *rope_b); ctx.stroke()
        cart(ctx, cx_, ky + 6, 0.95, -dq / 32)
        person_side(ctx, mx, ky, 1.0, ph, run, "old", hands=(near_t, far_t), bundle=None, fear=0.4)
        kid_side(ctx, mx + 118, ky + 22, 1.0, kph, 1.0, (0.30, 0.42, 0.55), False, hand_world=(mx + wn[0], ky + wn[1]))
        return [mx - 40, mx + 40, mx + 120, mx - 80, cx_ - 40, cx_ + 40]
    road_world(ctx, t, camx, camy, z, sunset=eio(seg(t, 34.0, 39.5)), snipers=0.4 * (1 - seg(t, 34, 36)), crowd=False,
               group=group, rain=0.6 * (1 - seg(t, 33.8, 36.0)))
    ctx.identity_matrix()
    f = eio(seg(t, 40.7, 41.25))
    if f > 0: ctx.set_source_rgba(0, 0, 0, f); ctx.paint()
    draw_text(ctx, "التعب", 230, (0.93, 0.89, 0.80), W / 2, H / 2 - 20, reveal=eout(seg(t, 41.05, 41.65)))


# ------------------------------------------------------------------ frame assembly + grade
SCENES = dict(room_a=scene_room_a, room_b=scene_room_b, ext_book=scene_ext_book, top_book=scene_top_book,
              portrait=scene_portrait, road6=scene_road6, s7=scene_s7, s8=scene_s8)


def render_scene(name, t):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_source_rgb(0, 0, 0); ctx.paint()
    SCENES[name](ctx, t)
    surf.flush()
    a = np.ndarray((H, W, 4), np.uint8, surf.get_data())
    return a[..., [2, 1, 0]].astype(np.float32) * (1 / 255)


TIMELINE = [(0, 10.9, "room_a"), (10.2, 12.24, "room_b"), (12.24, 17.75, "ext_book"), (17.45, 23.96, "top_book"),
            (23.96, 27.5, "portrait"), (27.1, 31.68, "road6"), (31.68, 33.8, "s7"), (33.8, 99, "s8")]
DISSOLVE = {("room_a", "room_b"): (10.2, 10.9), ("ext_book", "top_book"): (17.45, 17.75), ("portrait", "road6"): (27.1, 27.5)}

GRADE = [(0, 1.05, (1.05, 0.98, 0.88), 1.0), (8.4, 1.05, (1.05, 0.98, 0.88), 1.0), (12.0, 1.0, (1.03, 0.98, 0.92), 1.0),
         (17.3, 0.95, (1.02, 0.98, 0.93), 1.0), (23.9, 0.9, (1.0, 0.98, 0.95), 1.0), (23.97, 0.62, (0.99, 0.97, 0.95), 1.0),
         (27.3, 0.52, (0.96, 0.97, 0.98), 1.0), (31.6, 0.46, (0.94, 0.96, 0.98), 0.96), (32.7, 0.46, (0.94, 0.96, 0.98), 0.96),
         (32.9, 0.42, (1.12, 0.86, 0.84), 0.84), (33.8, 0.42, (1.12, 0.86, 0.84), 0.84), (34.5, 0.5, (0.97, 0.95, 0.95), 0.93),
         (39.0, 0.56, (1.06, 0.91, 0.82), 0.88), (42.1, 0.5, (1.0, 0.9, 0.82), 0.82)]


def grade_at(t):
    for (t0, s0, c0, b0), (t1, s1, c1, b1) in zip(GRADE, GRADE[1:]):
        if t0 <= t <= t1:
            p = (t - t0) / (t1 - t0)
            return lerp(s0, s1, p), lerpc(c0, c1, p), lerp(b0, b1, p)
    return GRADE[-1][1:]


_FX = {}
def fx():
    if _FX: return _FX
    rng = np.random.default_rng(3)
    def up(h, w, k):
        a = rng.random((h, w)).astype(np.float32)
        return np.asarray(Image.fromarray(a, "F").resize((W, H), Image.BICUBIC))
    paper = 1 - 0.07 * up(24, 14, 0) - 0.04 * up(120, 68, 1) - 0.035 * rng.random((H, W)).astype(np.float32)
    fib = np.zeros((H, W), np.float32)
    for _ in range(500):
        x, y = rng.integers(0, W), rng.integers(0, H); L = rng.integers(10, 40); dx, dy = rng.normal(0, 1, 2)
        for k in range(L):
            xx, yy = int(x + dx * k * 0.7), int(y + dy * k * 0.7)
            if 0 <= xx < W and 0 <= yy < H: fib[yy, xx] = 1
    paper -= 0.05 * fib
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
    vig = 1 - 0.42 * np.clip(r, 0, 1.4) ** 2.6
    _FX["mul"] = (paper * vig)[..., None].astype(np.float32)
    _FX["grain"] = [rng.normal(0, 0.022, (H, W, 1)).astype(np.float32) for _ in range(4)]
    return _FX


def frame(t):
    BOIL[0] = int(t * 12) % 3
    active = [name for a, b, name in TIMELINE if a <= t < b]
    img = None
    if len(active) == 2 and tuple(active) in DISSOLVE:
        a, b = DISSOLVE[tuple(active)]
        p = eio(seg(t, a, b))
        img = render_scene(active[0], t) * (1 - p) + render_scene(active[1], t) * p
    else:
        img = render_scene(active[-1], t)
    sat, tint, bri = grade_at(t)
    lum = img @ np.array([0.3, 0.59, 0.11], np.float32)
    img = lum[..., None] + (img - lum[..., None]) * sat
    img *= np.array(tint, np.float32) * bri
    F = fx()
    img = img * F["mul"] + F["grain"][int(t * 12) % 4]
    return (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)


def _job(i): return frame(i / FPS).tobytes()


if __name__ == "__main__":
    if sys.argv[1] == "stills":
        os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
        for s in sys.argv[2:]:
            Image.fromarray(frame(float(s))).save(os.path.join(HERE, "stills", f"t_{float(s):05.2f}.png"))
            print("ok", s, flush=True)
    else:
        fx()
        from multiprocessing import Pool
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                               "-i", "-", "-c:v", "libx264", "-preset", "slow", "-b:v", "14M", "-maxrate", "18M", "-bufsize", "30M",
                               "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart", sys.argv[2]], stdin=subprocess.PIPE)
        with Pool(4) as pool:
            for i, fr in enumerate(pool.imap(_job, range(N), chunksize=4)):
                ff.stdin.write(fr)
                if i % 60 == 0: print(i, flush=True)
        ff.stdin.close(); ff.wait(); print("done")
