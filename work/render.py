"""Al-Wafa hospital news reel (1080x1920, 30 fps). Scenes are keyed to the voice-over word timestamps."""
import math, os, pickle, sys
import numpy as np
import cairo
from PIL import Image, ImageFont, ImageDraw, ImageFilter

W, H, FPS = 1080, 1920, 30
DUR = 26.8
N = int(round(DUR * FPS))
WORK = os.path.dirname(os.path.abspath(__file__))
FONTDIR = os.path.join(WORK, "..", "video-tools", "fonts")


def hexc(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


OLIVE = hexc("896829")
DARK = hexc("1D1D1D")
HL = hexc("C7973B")
HL8 = (0xC7, 0x97, 0x3B)
OL8 = (0x89, 0x68, 0x29)
SEA = (0.075, 0.075, 0.075)
LAND = (0.135, 0.135, 0.135)
CUT = (0.09, 0.09, 0.09)

# ---------------------------------------------------------------- easing
def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v
def seg(t, a, b):
    return clamp((t - a) / (b - a))
def eio(p):
    return 4 * p * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
def eout(p):
    return 1 - (1 - p) ** 3
def ein(p):
    return p ** 3
def eback(p, s=1.7):
    p -= 1
    return 1 + p * p * ((s + 1) * p + s)
def lerp(a, b, p):
    return a + (b - a) * p
def rnd(i, k=0):
    x = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return x - math.floor(x)
def bump(t, times, dur=0.25, amt=0.06):
    b = 0
    for ti in times:
        a = t - ti
        if 0 <= a < dur:
            b = max(b, amt * math.sin(math.pi * a / dur))
    return b

def pchip(ts, ys):
    ts = np.asarray(ts, float); ys = np.asarray(ys, float)
    h = np.diff(ts); d = np.diff(ys) / h
    m = np.zeros_like(ys)
    for k in range(1, len(ys) - 1):
        if d[k - 1] * d[k] > 0:
            w1 = 2 * h[k] + h[k - 1]; w2 = h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    def f(t):
        if t <= ts[0]: return ys[0]
        if t >= ts[-1]: return ys[-1]
        k = int(np.searchsorted(ts, t) - 1)
        s = (t - ts[k]) / h[k]
        h00 = 2 * s ** 3 - 3 * s ** 2 + 1; h10 = s ** 3 - 2 * s ** 2 + s
        h01 = -2 * s ** 3 + 3 * s ** 2; h11 = s ** 3 - s ** 2
        return h00 * ys[k] + h10 * h[k] * m[k] + h01 * ys[k + 1] + h11 * h[k] * m[k + 1]
    return f

# ---------------------------------------------------------------- text
FONTS = {"black": f"{FONTDIR}/DINNext-Black.otf", "bold": f"{FONTDIR}/DINNext-Bold.ttf",
         "medium": f"{FONTDIR}/DINNext-Medium.otf", "regular": f"{FONTDIR}/DINNext-Regular.otf"}
_tc = {}

def pil_to_surface(im):
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    al = a[..., 3:4] / 255.0
    rgb = a[..., :3] * al
    bgra = np.dstack([rgb[..., 2], rgb[..., 1], rgb[..., 0], a[..., 3]]).astype(np.uint8)
    h, w = bgra.shape[:2]
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    buf = np.zeros((h, stride), np.uint8); buf[:, :w * 4] = bgra.reshape(h, w * 4)
    return cairo.ImageSurface.create_for_data(bytearray(buf.tobytes()), cairo.FORMAT_ARGB32, w, h, stride)

def text_surface(s, font, size, color=(255, 255, 255), ltr=False):
    key = (s, font, size, color, ltr)
    if key in _tc: return _tc[key]
    if len(_tc) > 300: _tc.clear()
    f = ImageFont.truetype(FONTS[font], size, layout_engine=ImageFont.Layout.RAQM)
    kw = dict(direction="ltr") if ltr else dict(direction="rtl", language="ar")
    bbox = f.getbbox(s, **kw)
    pad = 12
    w = bbox[2] - bbox[0] + pad * 2; h = bbox[3] - bbox[1] + pad * 2
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - bbox[0], pad - bbox[1]), s, font=f, fill=color + (255,), **kw)
    r = (pil_to_surface(im), w, h, pad)
    _tc[key] = r
    return r

def text_w(s, font, size, ltr=False):
    return text_surface(s, font, size, ltr=ltr)[1] - 24

def draw_text(ctx, s, font, size, x, y, align="center", alpha=1.0, color=(255, 255, 255), scale=1.0, ltr=False, wipe=1.0, glow=0.0):
    """(x, y) = anchor at the vertical centre; wipe reveals right-to-left (Arabic reading order)."""
    if alpha <= 0.003 or wipe <= 0: return
    surf, w, h, pad = text_surface(s, font, size, color, ltr)
    if align == "right": x0 = -w + pad
    elif align == "left": x0 = -pad
    else: x0 = -w / 2
    ctx.save(); ctx.translate(x, y); ctx.scale(scale, scale)
    if glow > 0:
        g = cairo.RadialGradient(x0 + w / 2, 0, 0, x0 + w / 2, 0, w * 0.6)
        g.add_color_stop_rgba(0, *OLIVE, 0.35 * glow * alpha); g.add_color_stop_rgba(1, *OLIVE, 0)
        ctx.save(); ctx.scale(1, 0.45); ctx.set_source(g); ctx.arc(x0 + w / 2, 0, w * 0.6, 0, 2 * math.pi); ctx.fill(); ctx.restore()
    if wipe < 1:
        ctx.rectangle(x0 + w * (1 - wipe), -h / 2 - 5, w * wipe + 5, h + 10); ctx.clip()
    ctx.set_source_surface(surf, x0, -h / 2); ctx.paint_with_alpha(alpha)
    if 0 < wipe < 1:
        ctx.set_source_rgba(*HL, alpha); ctx.rectangle(x0 + w * (1 - wipe) - 2, -h / 2 + 8, 4, h - 16); ctx.fill()
    ctx.restore()

# ---------------------------------------------------------------- media
def rgb_surface(im):
    a = np.asarray(im.convert("RGB"))
    h, w = a.shape[:2]
    bgra = np.dstack([a[..., 2], a[..., 1], a[..., 0], np.full((h, w), 255, np.uint8)])
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    buf = np.zeros((h, stride), np.uint8); buf[:, :w * 4] = bgra.reshape(h, w * 4)
    return cairo.ImageSurface.create_for_data(bytearray(buf.tobytes()), cairo.FORMAT_ARGB32, w, h, stride)

_hosp = Image.open(f"{WORK}/hospital.jpg").convert("RGB")
HOSP_IMG = rgb_surface(_hosp)
HOSP_WH = _hosp.size
_bg = _hosp.resize((540, int(540 * _hosp.size[1] / _hosp.size[0]))).filter(ImageFilter.GaussianBlur(10))
_bga = np.asarray(_bg).astype(np.float32)
_lum = _bga.mean(axis=2, keepdims=True)
_bga = (_lum * 0.55 + _bga * 0.45) * np.array([1.0, 0.86, 0.62]) * 0.42  # desaturated, warm olive tint, dark
HOSP_BG = rgb_surface(Image.fromarray(np.clip(_bga, 0, 255).astype(np.uint8)))
HOSP_BG_WH = _bg.size

_jets = Image.open(f"{WORK}/jets.png").convert("RGBA")
def _crop_alpha(im):
    return im.crop(im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox())
JET_TOP_IM = _crop_alpha(_jets.crop((0, 0, _jets.width, 470)))     # belly view
JET_SIDE_IM = _crop_alpha(_jets.crop((0, 470, _jets.width, _jets.height)))  # side profile
JET_TOP = (pil_to_surface(JET_TOP_IM), *JET_TOP_IM.size)
JET_SIDE = (pil_to_surface(JET_SIDE_IM), *JET_SIDE_IM.size)
_sh = JET_TOP_IM.getchannel("A").filter(ImageFilter.GaussianBlur(6))
JET_TOP_SHADOW = (pil_to_surface(Image.merge("RGBA", (Image.new("L", _sh.size, 0),) * 3 + (_sh,))), *_sh.size)

def draw_sprite(ctx, spr, x, y, scale, rot=0.0, alpha=1.0, blur_dx=0.0):
    surf, w, h = spr
    n = 4 if blur_dx else 1
    for k in range(n):
        ctx.save(); ctx.translate(x + blur_dx * k / max(1, n - 1), y); ctx.rotate(rot); ctx.scale(scale, scale)
        ctx.set_source_surface(surf, -w / 2, -h / 2)
        ctx.paint_with_alpha(alpha * (1.0 if k == 0 else 0.22))
        ctx.restore()

# ---------------------------------------------------------------- shared graphics
def corner_frame(ctx, x, y, w, h, alpha, L=28, lw=3, col=HL):
    if alpha <= 0: return
    ctx.set_source_rgba(*col, alpha); ctx.set_line_width(lw)
    for cx_, cy_, sx, sy in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        ctx.move_to(cx_, cy_ + sy * L); ctx.line_to(cx_, cy_); ctx.line_to(cx_ + sx * L, cy_); ctx.stroke()

def panel(ctx, x, y, w, h, alpha, fill=0.9):
    if alpha <= 0: return
    ctx.set_source_rgba(*DARK, fill * alpha); ctx.rectangle(x, y, w, h); ctx.fill()
    ctx.set_source_rgba(*OLIVE, 0.9 * alpha); ctx.set_line_width(1.5); ctx.rectangle(x + .75, y + .75, w - 1.5, h - 1.5); ctx.stroke()
    ctx.set_source_rgba(*OLIVE, alpha); ctx.rectangle(x + w - 8, y, 8, h); ctx.fill()  # RTL accent bar
    corner_frame(ctx, x - 9, y - 9, w + 18, h + 18, alpha * 0.9)

def panel_in(ctx, x, y, w, h, p, fill=0.9):
    """panel that wipes open from its right edge"""
    if p <= 0: return
    ww = w * eout(p)
    ctx.save(); ctx.rectangle(x + w - ww - 12, y - 14, ww + 26, h + 28); ctx.clip()
    panel(ctx, x, y, w, h, min(1, p * 2), fill)
    ctx.restore()

def reticle(ctx, x, y, r, rot, alpha, lw=2.5):
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot)
    ctx.set_source_rgba(*HL, alpha); ctx.set_line_width(lw)
    L = r * 0.4
    for i in range(4):
        ctx.save(); ctx.rotate(i * math.pi / 2)
        ctx.move_to(r, r - L); ctx.line_to(r, r); ctx.line_to(r - L, r); ctx.stroke(); ctx.restore()
    ctx.restore()

def glow_dot(ctx, x, y, r, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.9 * a); g.add_color_stop_rgba(0.35, *HL, 0.6 * a); g.add_color_stop_rgba(1, *HL, 0)
    ctx.set_source(g); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.fill()

def light_sweep(ctx, t, t0, dur, x, y, w, h, a=0.16):
    q = seg(t, t0, t0 + dur)
    if not 0 < q < 1: return
    ctx.save(); ctx.rectangle(x, y, w, h); ctx.clip()
    cx = x - 300 + (w + 600) * eio(q)
    g = cairo.LinearGradient(cx - 160, y, cx + 160, y + h * 0.25)
    g.add_color_stop_rgba(0, 1, 1, 1, 0); g.add_color_stop_rgba(0.5, 1, 0.95, 0.8, a); g.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_operator(cairo.OPERATOR_ADD); ctx.set_source(g); ctx.paint(); ctx.restore()

def sparks(ctx, x, y, age, n=14, size=1.0):
    if age < 0 or age > 0.7: return
    a = 1 - age / 0.7
    ctx.save(); ctx.set_operator(cairo.OPERATOR_ADD)
    g = cairo.RadialGradient(x, y, 0, x, y, 70 * size)
    g.add_color_stop_rgba(0, 1, 0.95, 0.8, 0.9 * a); g.add_color_stop_rgba(1, *HL, 0)
    ctx.set_source(g); ctx.arc(x, y, 70 * size, 0, 2 * math.pi); ctx.fill()
    for k in range(n):
        ang = rnd(k, x) * 2 * math.pi
        v = (120 + 260 * rnd(k, y)) * size
        px = x + math.cos(ang) * v * age; py = y + math.sin(ang) * v * age + 380 * age * age
        ctx.set_source_rgba(1, 0.85, 0.5, a); ctx.set_line_width(2.2)
        ctx.move_to(px, py); ctx.line_to(px - math.cos(ang) * 14, py - math.sin(ang) * 14 - 6 * age); ctx.stroke()
    ctx.restore()

# ---------------------------------------------------------------- icons (unit box -50..50)
def icon_elder(ctx, fg, cut=CUT, phase=0.0):
    """elderly person with a cane, slightly stooped"""
    ctx.set_source_rgba(*fg)
    ctx.arc(-4, -34, 11, 0, 2 * math.pi); ctx.fill()
    ctx.move_to(-16, -18); ctx.curve_to(-6, -24, 8, -20, 14, -8); ctx.line_to(14, 16); ctx.line_to(-14, 16)
    ctx.curve_to(-18, 4, -20, -8, -16, -18); ctx.close_path(); ctx.fill()
    ctx.set_line_width(9); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    sw = 3 * math.sin(phase)
    ctx.move_to(-7, 14); ctx.line_to(-10 - sw, 44); ctx.stroke()
    ctx.move_to(7, 14); ctx.line_to(10 + sw, 44); ctx.stroke()
    ctx.set_line_width(6); ctx.move_to(10, -6); ctx.line_to(24, 8); ctx.stroke()
    ctx.set_line_width(4.5)
    ctx.move_to(26, 46); ctx.line_to(26, 6); ctx.curve_to(26, -2, 18, -2, 18, 4); ctx.stroke()
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)

def icon_plate(ctx, fg, cut=CUT, full=0.0):
    ctx.set_source_rgba(*fg); ctx.set_line_width(4)
    ctx.arc(0, 0, 34, 0, 2 * math.pi); ctx.stroke()
    ctx.set_line_width(2); ctx.arc(0, 0, 24, 0, 2 * math.pi); ctx.stroke()
    # fork
    ctx.set_line_width(3.5)
    for dx in (-5, 0, 5):
        ctx.move_to(-46 + dx, -32); ctx.line_to(-46 + dx, -16); ctx.stroke()
    ctx.set_line_width(5); ctx.move_to(-46, -18); ctx.line_to(-46, 34); ctx.stroke()
    # knife
    ctx.move_to(46, -34); ctx.curve_to(54, -24, 52, -6, 46, -2); ctx.line_to(46, 34); ctx.stroke()

def icon_drop(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.move_to(0, -44); ctx.curve_to(10, -26, 30, -6, 30, 12); ctx.curve_to(30, 30, 16, 42, 0, 42)
    ctx.curve_to(-16, 42, -30, 30, -30, 12); ctx.curve_to(-30, -6, -10, -26, 0, -44); ctx.close_path(); ctx.fill()
    ctx.set_source_rgba(*cut, 1); ctx.set_line_width(5)
    ctx.arc(0, 12, 17, math.pi * 0.15, math.pi * 0.65); ctx.stroke()

def icon_glucometer(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.move_to(-26, -44); ctx.line_to(26, -44); ctx.curve_to(32, -44, 32, -38, 32, -38); ctx.line_to(32, 38)
    ctx.curve_to(32, 44, 26, 44, 26, 44); ctx.line_to(-26, 44); ctx.curve_to(-32, 44, -32, 38, -32, 38); ctx.line_to(-32, -38)
    ctx.curve_to(-32, -44, -26, -44, -26, -44); ctx.close_path(); ctx.fill()
    ctx.set_source_rgba(*cut, 1); ctx.rectangle(-22, -34, 44, 30); ctx.fill()
    ctx.arc(-11, 20, 7, 0, 2 * math.pi); ctx.fill(); ctx.arc(11, 20, 7, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgba(*fg); ctx.rectangle(-6, 44, 12, 16); ctx.fill()

def icon_bottle(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.rectangle(-22, -46, 44, 16); ctx.fill()
    ctx.rectangle(-28, -26, 56, 72); ctx.fill()
    ctx.set_source_rgba(*cut, 1); ctx.rectangle(-28, -6, 56, 30); ctx.fill()
    ctx.set_source_rgba(*fg); ctx.rectangle(-3.5, -1, 7, 20); ctx.rectangle(-10, 5.5, 20, 7); ctx.fill()

def icon_box(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.rectangle(-44, -30, 88, 64); ctx.fill()
    ctx.set_source_rgba(*cut, 1); ctx.rectangle(-44, -12, 88, 4); ctx.fill()
    ctx.rectangle(-5, -2, 10, 28); ctx.rectangle(-14, 7, 28, 10); ctx.fill()

def icon_blister(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg); ctx.rectangle(-36, -44, 72, 88); ctx.fill()
    ctx.set_source_rgba(*cut, 1)
    for r in range(4):
        for c in range(2):
            ctx.save(); ctx.translate(-15 + c * 30, -30 + r * 20); ctx.scale(1, 0.62); ctx.arc(0, 0, 10, 0, 2 * math.pi); ctx.restore(); ctx.fill()

def icon_vial(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.rectangle(-16, -46, 32, 14); ctx.fill()
    ctx.rectangle(-10, -32, 20, 8); ctx.fill()
    ctx.rectangle(-20, -24, 40, 70); ctx.fill()
    ctx.set_source_rgba(*cut, 1); ctx.rectangle(-20, 0, 40, 22); ctx.fill()

def icon_capsule(ctx, fg, cut=CUT):
    ctx.save(); ctx.rotate(-0.7)
    ctx.set_source_rgba(*fg)
    ctx.arc(-22, 0, 18, math.pi / 2, 3 * math.pi / 2); ctx.line_to(0, -18); ctx.line_to(0, 18); ctx.close_path(); ctx.fill()
    ctx.set_line_width(4); ctx.arc(22, 0, 16, -math.pi / 2, math.pi / 2); ctx.line_to(0, 16); ctx.line_to(0, -16); ctx.close_path(); ctx.stroke()
    ctx.restore()

def icon_syringe(ctx, fg, cut=CUT):
    ctx.save(); ctx.rotate(-0.78)
    ctx.set_source_rgba(*fg)
    ctx.rectangle(-28, -12, 56, 24); ctx.fill()
    ctx.rectangle(-46, -3, 18, 6); ctx.fill()
    ctx.rectangle(28, -4, 16, 8); ctx.rectangle(44, -14, 5, 28); ctx.fill()
    ctx.set_line_width(2); ctx.move_to(-50, 0); ctx.line_to(-58, 0); ctx.stroke()
    ctx.set_source_rgba(*cut, 1)
    for k in range(4):
        ctx.rectangle(-20 + k * 12, -12, 3, 10); ctx.fill()
    ctx.restore()

MEDS = [icon_box, icon_bottle, icon_blister, icon_vial, icon_capsule, icon_syringe]

def icon_bolt(ctx, fg, cut=CUT):
    ctx.set_source_rgba(*fg)
    ctx.move_to(8, -48); ctx.line_to(-26, 6); ctx.line_to(-2, 6); ctx.line_to(-10, 48); ctx.line_to(26, -8); ctx.line_to(2, -8); ctx.close_path(); ctx.fill()

def draw_icon(ctx, fn, x, y, size, fg, cut=CUT, rot=0.0, **kw):
    if abs(size) < 0.5 or fg[3] <= 0: return
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(size / 100, size / 100)
    fn(ctx, fg, cut, **kw); ctx.restore()

# ================================================================ map
MAP = pickle.load(open(f"{WORK}/geo/map.pkl", "rb"))
WAFA = MAP["hosp"]["wafa"]
MARK = (620, 1300)  # final screen position of the Al-Wafa marker

def ring_path(ctx, ring):
    ctx.move_to(*ring[0])
    for p in ring[1:]: ctx.line_to(*p)
    ctx.close_path()

def ring_len(ring):
    return sum(math.dist(a, b) for a, b in zip(ring, ring[1:]))

STRIP_LEN = [ring_len(r[0]) for r in MAP["strip"]]
BORDER_LEN = [ring_len(r) for r in MAP["borders"]]

class View:
    def __init__(self, cx, cy, z, rot, t):
        self.cx, self.cy, self.z, self.rot = cx, cy, z, rot
        self.ox = 4 * math.sin(t * 0.61) + 2 * math.sin(t * 1.37)
        self.oy = 3 * math.sin(t * 0.83 + 1.1) + 2 * math.sin(t * 1.9)
        self.c, self.sn = math.cos(rot), math.sin(rot)
    def s(self, p):
        dx = (p[0] - self.cx) * self.z; dy = (p[1] - self.cy) * self.z
        return (W / 2 + self.ox + dx * self.c - dy * self.sn, H / 2 + self.oy + dx * self.sn + dy * self.c)
    def apply(self, ctx):
        ctx.translate(W / 2 + self.ox, H / 2 + self.oy); ctx.rotate(self.rot); ctx.scale(self.z, self.z); ctx.translate(-self.cx, -self.cy)

def draw_grid(ctx, v, alpha):
    if alpha <= 0: return
    span = 1500 / v.z
    for step, a in ((0.5, 0.05), (2, 0.07), (10, 0.09), (50, 0.10)):
        px = step * v.z
        if px < 26: continue
        fa = alpha * a * clamp((px - 26) / 60) * (1 - clamp((px - 700) / 900))
        if fa <= 0.003: continue
        ctx.save(); v.apply(ctx)
        x0 = math.floor((v.cx - span) / step) * step; y0 = math.floor((v.cy - span) / step) * step
        gx = x0
        while gx <= v.cx + span:
            ctx.move_to(gx, v.cy - span); ctx.line_to(gx, v.cy + span); gx += step
        gy = y0
        while gy <= v.cy + span:
            ctx.move_to(v.cx - span, gy); ctx.line_to(v.cx + span, gy); gy += step
        ctx.restore()
        ctx.set_source_rgba(*HL, fa); ctx.set_line_width(1); ctx.stroke()

def draw_map(ctx, v, reveal, sp, road_a, gaza_hl=0.0, strip_glow=0.0):
    ctx.save(); v.apply(ctx)
    for r in MAP["land"]:
        for ring in r: ring_path(ctx, ring)
    ctx.restore()
    ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    ctx.set_source_rgba(*LAND, 0.3 + 0.7 * reveal); ctx.fill()
    for ring, L in zip(MAP["borders"], BORDER_LEN):
        ctx.save(); v.apply(ctx); ctx.move_to(*ring[0])
        for p in ring[1:]: ctx.line_to(*p)
        ctx.restore()
        Lpx = L * v.z
        ctx.set_dash([max(0.01, Lpx * reveal), Lpx + 10])
        ctx.set_source_rgba(*HL, 0.12 + 0.18 * reveal); ctx.set_line_width(1.4); ctx.stroke()
    ctx.set_dash([])
    # Gaza strip body
    ctx.save(); v.apply(ctx)
    for r in MAP["strip"]:
        for ring in r: ring_path(ctx, ring)
    ctx.restore()
    path = ctx.copy_path()
    ctx.set_source_rgba(*LAND, 0.3 + 0.7 * reveal); ctx.fill_preserve()
    ctx.set_source_rgba(*OLIVE, 0.10 * reveal + 0.2 * sp); ctx.fill()
    if gaza_hl > 0:
        ctx.save(); v.apply(ctx)
        for r in MAP["gaza_gov"]:
            for ring in r: ring_path(ctx, ring)
        ctx.restore()
        ctx.set_source_rgba(*OLIVE, 0.28 * gaza_hl); ctx.fill()
    if road_a > 0:
        ctx.save(); ctx.append_path(path); ctx.clip()
        ctx.save(); v.apply(ctx)
        for kind, pts in MAP["roads"]:
            ctx.move_to(*pts[0])
            for p in pts[1:]: ctx.line_to(*p)
        ctx.restore()
        ctx.set_source_rgba(*HL, 0.2 * road_a); ctx.set_line_width(1.2 if v.z < 90 else 1.8); ctx.stroke()
        ctx.save(); v.apply(ctx)
        for ring in MAP["gov"]: ring_path(ctx, ring)
        ctx.restore()
        ctx.set_dash([6, 6]); ctx.set_source_rgba(*HL, 0.35 * road_a); ctx.set_line_width(1.2); ctx.stroke(); ctx.set_dash([])
        ctx.restore()
    for r, L in zip(MAP["strip"], STRIP_LEN):
        ctx.save(); v.apply(ctx); ring_path(ctx, r[0]); ctx.restore()
        if strip_glow > 0:
            ctx.set_source_rgba(*HL, 0.25 * strip_glow); ctx.set_line_width(14); ctx.stroke_preserve()
        Lpx = L * v.z
        ctx.set_dash([max(0.01, Lpx * sp), Lpx + 10])
        ctx.set_source_rgba(*HL, 0.95 * sp); ctx.set_line_width(2.8); ctx.stroke()
    ctx.set_dash([])

def map_bg(ctx):
    g = cairo.RadialGradient(W / 2, H / 2, 100, W / 2, H / 2, 1250)
    g.add_color_stop_rgb(0, *[c * 1.2 for c in SEA]); g.add_color_stop_rgb(1, *[c * 0.7 for c in SEA])
    ctx.set_source(g); ctx.paint()

# ================================================================ SCENE A  (0 - 4.45)  map -> Al-Wafa, 20 elderly
ZF = 150.0
_wx, _wy = WAFA[0] - (MARK[0] - W / 2) / ZF, WAFA[1] - (MARK[1] - H / 2) / ZF
CAM_A = [  # t, cx, cy, zoom px/km, roll deg
    (0.00, 1.2, 1.4, 15.5, -7.0),
    (0.95, 1.3, 1.2, 26.5, -2.5),
    (1.30, 2.4, -1.5, 31.0, -1.2),
    (2.40, _wx, _wy, ZF, 0.0),
    (4.50, _wx + 0.06, _wy + 0.05, ZF * 1.09, 0.4),
]
_ct = [c[0] for c in CAM_A]
fA = [pchip(_ct, [c[k] for c in CAM_A]) for k in (1, 2)]
fAz = pchip(_ct, [math.log(c[3]) for c in CAM_A])
fAr = pchip(_ct, [c[4] for c in CAM_A])

PHOTO = (90, 380, 440, 620)  # x, y, w, h; the image is cropped (never stretched) to the building
T_MARK, T_LBL, T_LINE, T_PHOTO, T_CNT0, T_CNT1 = 2.10, 2.25, 2.35, 2.62, 2.70, 3.65

def count20(t):
    return int(round(20 * eout(seg(t, T_CNT0, T_CNT1))))

def draw_jets_over_map(ctx, t):
    for k, (t0, t1, y0, y1, sc, a) in enumerate(((0.15, 2.05, 330, 820, 0.21, 1.0), (0.45, 2.3, 470, 980, 0.15, 0.85))):
        p = seg(t, t0, t1)
        if p <= 0 or p >= 1: continue
        x = lerp(1250, -330, p); y = lerp(y0, y1, p)
        ang = math.atan2(y1 - y0, -1580)
        rot = ang - math.pi  # sprite nose points left
        draw_sprite(ctx, JET_TOP_SHADOW, x + 70, y + 110, sc * 0.95, rot, 0.45 * a)
        g = cairo.LinearGradient(x, y, x + 520 * math.cos(ang + math.pi), y + 520 * math.sin(ang + math.pi))
        g.add_color_stop_rgba(0, 1, 1, 1, 0.20 * a); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.set_source(g); ctx.set_line_width(3)
        for off in (-22, 22):
            ox, oy = -math.sin(ang) * off * sc * 4, math.cos(ang) * off * sc * 4
            ctx.move_to(x + ox, y + oy); ctx.line_to(x + ox - 520 * math.cos(ang), y + oy - 520 * math.sin(ang)); ctx.stroke()
        draw_sprite(ctx, JET_TOP, x, y, sc, rot, a)

def draw_marker(ctx, x, y, t):
    p = seg(t, T_MARK, T_MARK + 0.4)
    if p <= 0: return
    sc = eback(p)
    g = cairo.RadialGradient(x, y, 0, x, y, 210)
    g.add_color_stop_rgba(0, *HL, 0.35 * p); g.add_color_stop_rgba(0.45, *OLIVE, 0.12 * p); g.add_color_stop_rgba(1, *OLIVE, 0)
    ctx.set_source(g); ctx.arc(x, y, 210, 0, 2 * math.pi); ctx.fill()
    for ph in (0, 0.5):
        q = (t * 0.8 + ph) % 1.0
        ctx.set_source_rgba(*HL, 0.6 * (1 - q) * p); ctx.set_line_width(2)
        ctx.arc(x, y, 18 + 70 * q, 0, 2 * math.pi); ctx.stroke()
    reticle(ctx, x, y, 44 + 4 * math.sin(t * 3) + 60 * (1 - eout(p)), t * 0.6, 0.9 * p)
    r = 13 * sc
    ctx.set_source_rgba(*DARK, 0.95); ctx.arc(x, y, r + 5, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgba(*HL, 1); ctx.set_line_width(2.4); ctx.arc(x, y, r + 4, 0, 2 * math.pi); ctx.stroke()
    ctx.set_source_rgba(*OLIVE, 1); ctx.arc(x, y, r, 0, 2 * math.pi); ctx.fill()
    s = r * 0.6
    ctx.set_source_rgba(1, 1, 1, 0.95); ctx.rectangle(x - s * 0.22, y - s, s * 0.44, s * 2); ctx.rectangle(x - s, y - s * 0.22, s * 2, s * 0.44); ctx.fill()

def draw_hosp_label(ctx, x, y, t):
    p = seg(t, T_LBL, T_LBL + 0.45)
    if p <= 0: return
    s = "مستشفى الوفاء للتأهيل"
    tw = text_w(s, "bold", 40)
    bw, bh = tw + 48, 66
    bx, by = x - bw / 2, y + 52
    ctx.set_source_rgba(*HL, 0.9 * p); ctx.set_line_width(1.6); ctx.move_to(x, y + 20); ctx.line_to(x, by); ctx.stroke()
    ww = bw * eout(p)
    ctx.save(); ctx.rectangle(bx + bw - ww, by - 2, ww + 2, bh + 4); ctx.clip()
    ctx.set_source_rgba(*DARK, 0.94); ctx.rectangle(bx, by, bw, bh); ctx.fill()
    ctx.set_source_rgba(*OLIVE, 1); ctx.rectangle(bx + bw - 7, by, 7, bh); ctx.fill()
    ctx.set_source_rgba(*HL, 0.7); ctx.set_line_width(1); ctx.rectangle(bx + .5, by + .5, bw - 1, bh - 1); ctx.stroke()
    draw_text(ctx, s, "bold", 40, bx + bw - 24, by + bh / 2 + 2, "right", alpha=seg(t, T_LBL + 0.15, T_LBL + 0.5))
    ctx.restore()

def photo_rect(t):
    x, y, w, h = PHOTO
    f = eout(seg(t, T_PHOTO, T_PHOTO + 0.42))
    ax, ay = x + w * 0.5, y + h
    s = 0.04 + 0.96 * f
    fy = 4 * math.sin(t * 1.3); fx = 3 * math.sin(t * 0.9)
    return ax + (x - ax) * s + fx * f, ay + (y - ay) * s + fy * f, w * s, h * s, f

def draw_connector(ctx, t):
    line = seg(t, T_LINE, T_LINE + 0.32)
    if line <= 0: return
    x, y, w, h, f = photo_rect(t)
    A = (x + w * 0.5, y + h + 8)
    M = MARK
    E = (A[0], M[1] - 0)  # elbow: horizontal from marker, then up
    pts = [M, (M[0] - 40, M[1]), (A[0] + 0, M[1] - 0)]
    pts = [M, (A[0], M[1]), A]
    L = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    tot = sum(L); target = tot * eio(line); out = [pts[0]]
    for (a, b), l in zip(zip(pts, pts[1:]), L):
        if target >= l: out.append(b); target -= l
        else:
            fr = target / l; out.append((a[0] + (b[0] - a[0]) * fr, a[1] + (b[1] - a[1]) * fr)); break
    ctx.move_to(*out[0])
    for p in out[1:]: ctx.line_to(*p)
    ctx.set_source_rgba(*HL, 0.95); ctx.set_line_width(2.6); ctx.stroke()
    ctx.set_source_rgba(*HL, 1); ctx.arc(*out[-1], 5, 0, 2 * math.pi); ctx.fill()
    if line >= 1:
        q = (t * 1.2) % 1.0
        d = tot * q; P = pts[0]
        for (a, b), l in zip(zip(pts, pts[1:]), L):
            if d <= l: P = (a[0] + (b[0] - a[0]) * d / l, a[1] + (b[1] - a[1]) * d / l); break
            d -= l
        glow_dot(ctx, P[0], P[1], 18, 1)

def draw_photo(ctx, t, rect=None):
    x, y, w, h, f = rect or photo_rect(t)
    if f <= 0: return
    for i in range(8):
        ctx.set_source_rgba(0, 0, 0, 0.05 * f); ctx.rectangle(x - 8 - i * 3, y - 8 - i * 3 + 8, w + 16 + i * 6, h + 16 + i * 6); ctx.fill()
    ctx.set_source_rgba(*DARK, 0.96 * f); ctx.rectangle(x - 8, y - 8, w + 16, h + 16); ctx.fill()
    ca = seg(f, 0.4, 1.0)
    if ca > 0:
        sw, sh = HOSP_WH
        kb = 1.0 + 0.07 * seg(t, T_PHOTO, 4.5)
        sc = max(w / sw, h / sh) * kb
        ctx.save(); ctx.rectangle(x, y, w, h); ctx.clip()
        ctx.translate(x + w / 2, y + h / 2 - 10 * seg(t, T_PHOTO, 4.5)); ctx.scale(sc, sc); ctx.translate(-sw / 2, -sh + h / sc / 2 + 70)
        ctx.set_source_surface(HOSP_IMG, 0, 0); ctx.paint_with_alpha(ca)
        ctx.restore()
        ctx.set_source_rgba(0, 0, 0, 0.15 * ca); ctx.rectangle(x, y, w, h); ctx.fill()
        # scan line on open
        q = seg(t, T_PHOTO + 0.1, T_PHOTO + 0.75)
        if 0 < q < 1:
            yy = y + h * eio(q)
            ctx.set_source_rgba(*HL, 0.8 * (1 - q)); ctx.rectangle(x, yy - 1.5, w, 3); ctx.fill()
        light_sweep(ctx, t, T_PHOTO + 0.5, 0.9, x, y, w, h, 0.18)
        ctx.set_source_rgba(*HL, 0.85 * ca); ctx.set_line_width(2); ctx.rectangle(x - 1, y - 1, w + 2, h + 2); ctx.stroke()
    corner_frame(ctx, x - 20, y - 20, w + 40, h + 40, f, L=36, lw=3)

CNT = (570, 400, 420, 600)  # counter panel

def draw_counter(ctx, t):
    x, y, w, h = CNT
    p = seg(t, T_CNT0 - 0.12, T_CNT0 + 0.3)
    if p <= 0: return
    panel_in(ctx, x, y, w, h, p)
    n = count20(t)
    a = seg(t, T_CNT0, T_CNT0 + 0.15)
    sc = 1 + 0.22 * (1 - eout(seg(t, T_CNT0, T_CNT0 + 0.3))) + bump(t, [T_CNT1], 0.3, 0.08)
    draw_text(ctx, f"{n}", "black", 190, x + w / 2 - 4, y + 140, "center", alpha=a, color=HL8, scale=sc, ltr=True, glow=1.0)
    draw_text(ctx, "مسناً شهيداً", "bold", 58, x + w / 2 - 4, y + 268, "center", alpha=seg(t, T_CNT0 + 0.25, T_CNT0 + 0.5),
              wipe=eout(seg(t, T_CNT0 + 0.2, T_CNT0 + 0.75)))
    ctx.set_source_rgba(*OLIVE, a); ctx.rectangle(x + w / 2 - 150 * eout(a), y + 315, 300 * eout(a), 2); ctx.fill()
    # 20 elderly figures light up with the counter (RTL order)
    for k in range(20):
        r_, c_ = divmod(k, 5)
        ix = x + w - 70 - c_ * 66; iy = y + 380 + r_ * 56
        ap = seg(t, T_CNT0 + 0.02 * k, T_CNT0 + 0.2 + 0.02 * k)
        if ap <= 0: continue
        on = k < n
        col = (*HL, ap) if on else (0.28, 0.28, 0.28, ap)
        draw_icon(ctx, icon_elder, ix, iy, 50 * (1 + 0.25 * bump(t, [T_CNT0 + (k + 1) / 20 * (T_CNT1 - T_CNT0)], 0.2, 1)), col, phase=t * 3 + k)

def draw_A(ctx, t):
    cam_t = t
    v = View(fA[0](cam_t), fA[1](cam_t), math.exp(fAz(cam_t)), math.radians(fAr(cam_t)), t)
    map_bg(ctx)
    draw_grid(ctx, v, seg(t, 0, 0.8))
    reveal = eout(seg(t, 0.0, 0.9))
    sp = eout(seg(t, 0.15, 1.1))
    road_a = clamp((v.z - 30) / 50)
    gz = seg(t, 1.2, 1.6) * (1 - seg(t, 2.3, 2.8))
    draw_map(ctx, v, reveal, sp, road_a, gaza_hl=gz)
    # scan ring
    p = seg(t, 0.05, 1.3)
    if 0 < p < 1:
        r = 60 + 1300 * eout(p)
        g = cairo.RadialGradient(W / 2, H / 2, r - 70, W / 2, H / 2, r)
        g.add_color_stop_rgba(0, *HL, 0); g.add_color_stop_rgba(0.85, *HL, 0.12 * (1 - p)); g.add_color_stop_rgba(1, *HL, 0)
        ctx.set_source(g); ctx.paint()
    # labels
    a = seg(t, 0.3, 0.6) * (1 - seg(t, 1.15, 1.4))
    if a > 0:
        x, y = v.s((-7.5, -4.0))
        draw_text(ctx, "قطاع غزة", "black", 72, x, y, "right", alpha=a, color=HL8, wipe=eout(seg(t, 0.3, 0.8)))
        ctx.set_source_rgba(*HL, a); ctx.set_line_width(2)
        ctx.move_to(x, y + 48); ctx.line_to(x - 270 * eout(seg(t, 0.35, 0.85)), y + 48); ctx.stroke()
    a = seg(t, 1.3, 1.55) * (1 - seg(t, 2.05, 2.3))
    if a > 0:
        x, y = v.s((5.0, -8.5))
        draw_text(ctx, "غزة", "bold", 56, x - 30, y, "right", alpha=a, wipe=eout(seg(t, 1.3, 1.7)))
    draw_jets_over_map(ctx, t)
    mx, my = v.s(WAFA)
    draw_connector(ctx, t)
    draw_marker(ctx, mx, my, t)
    draw_hosp_label(ctx, mx, my, t)
    draw_photo(ctx, t)
    draw_counter(ctx, t)

# ================================================================ SCENE B  (4.0 - 10.45)  inside the hospital
T_HUNGER = 4.55
T_DEV = 5.0
T_FLAT = 6.65
T_JET = 7.25
T_CUT = 8.08
T_OFF = 9.6
BED = (500, 1085)
MON = (800, 760, 210, 150)  # screen rect
LAMP = (500, 660)

def power(t):
    """1 = lights on; flickers after the cut and dies on 'الكهرباء'"""
    if t < T_CUT: return 1.0
    if t >= T_OFF + 0.25: return 0.0
    if t >= T_OFF: return 0.5 * (1 - seg(t, T_OFF, T_OFF + 0.25)) * (0.5 + 0.5 * math.sin(t * 90))
    f = 0.55 + 0.45 * (1 if math.sin(t * 37) + math.sin(t * 23.3) > -0.6 else 0)
    return f

def ecg_val(ts):
    if ts > T_FLAT: return 0.0
    period = 0.78 if ts < T_DEV else lerp(0.78, 1.25, seg(ts, T_DEV, T_FLAT))
    amp = 1.0 if ts < T_DEV else lerp(1.0, 0.25, seg(ts, T_DEV, T_FLAT))
    u = (ts / period) % 1.0
    g = lambda c, s: math.exp(-((u - c) / s) ** 2)
    return amp * (0.12 * g(0.15, 0.03) - 0.14 * g(0.285, 0.009) + 1.0 * g(0.31, 0.011) - 0.28 * g(0.338, 0.011) + 0.24 * g(0.56, 0.045))

def draw_bed(ctx, t, lit):
    bx, by = BED
    wl = (0.82 * lit + 0.25 * (1 - lit))
    ctx.save(); ctx.translate(bx, by)
    # frame
    ctx.set_source_rgba(0.30, 0.30, 0.30, 1)
    ctx.rectangle(-300, -130, 16, 250); ctx.fill()          # headboard
    ctx.rectangle(270, -70, 16, 190); ctx.fill()            # footboard
    ctx.rectangle(-290, 18, 570, 16); ctx.fill()
    for lx in (-270, 250):
        ctx.rectangle(lx, 30, 10, 70); ctx.fill()
        ctx.arc(lx + 5, 110, 12, 0, 2 * math.pi); ctx.fill()
    # mattress
    ctx.set_source_rgba(wl * 0.9, wl * 0.9, wl * 0.88, 1); ctx.rectangle(-284, -10, 554, 30); ctx.fill()
    # pillow
    ctx.save(); ctx.translate(-215, -26); ctx.scale(1, 0.38); ctx.arc(0, 0, 64, 0, 2 * math.pi); ctx.restore()
    ctx.set_source_rgba(wl, wl, wl * 0.97, 1); ctx.fill()
    # head (elderly, grey hair)
    ctx.set_source_rgba(*[c * (0.55 + 0.45 * lit) for c in (0.78, 0.66, 0.52)], 1); ctx.arc(-208, -62, 30, 0, 2 * math.pi); ctx.fill()
    ctx.set_source_rgba(wl * 0.95, wl * 0.95, wl * 0.95, 1); ctx.arc(-214, -66, 31, math.pi * 0.75, math.pi * 1.55); ctx.set_line_width(10); ctx.stroke()
    # blanket with breathing
    br = 4 * math.sin(t * 2 * math.pi / 3.4)
    ctx.move_to(-178, -6); ctx.curve_to(-160, -70 - br, -60, -72 - br, 0, -58 - br * 0.5)
    ctx.curve_to(80, -46, 150, -44, 200, -56); ctx.curve_to(240, -64, 268, -40, 268, -6); ctx.close_path()
    ctx.set_source_rgba(*[c * (0.45 + 0.55 * lit) for c in OLIVE], 1); ctx.fill()
    ctx.set_source_rgba(*HL, 0.5 * lit); ctx.set_line_width(2)
    ctx.move_to(-160, -50 - br); ctx.curve_to(-120, -64 - br, -60, -66 - br, 0, -54 - br * 0.5); ctx.stroke()
    # arm resting on blanket
    ctx.set_source_rgba(*[c * (0.55 + 0.45 * lit) for c in (0.78, 0.66, 0.52)], 1); ctx.set_line_width(14); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(-150, -52 - br); ctx.curve_to(-110, -40 - br, -80, -44 - br, -50, -58 - br * 0.5); ctx.stroke()
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    ctx.restore()

def draw_iv(ctx, t, lit):
    x0, y0 = 165, 740
    ctx.set_source_rgba(0.35, 0.35, 0.35, 1); ctx.set_line_width(6)
    ctx.move_to(x0, y0); ctx.line_to(x0, 1200); ctx.stroke()
    ctx.move_to(x0 - 50, 1200); ctx.line_to(x0 + 50, 1200); ctx.stroke()
    ctx.move_to(x0 - 36, y0); ctx.line_to(x0 + 36, y0); ctx.stroke()
    # bag
    ctx.set_source_rgba(0.85, 0.85, 0.85, 0.35 + 0.35 * lit)
    ctx.move_to(x0 - 30, y0 + 10); ctx.line_to(x0 + 30, y0 + 10); ctx.curve_to(x0 + 34, y0 + 80, x0 + 20, y0 + 110, x0, y0 + 112)
    ctx.curve_to(x0 - 20, y0 + 110, x0 - 34, y0 + 80, x0 - 30, y0 + 10); ctx.fill()
    level = 0.18  # nearly empty bag
    ctx.set_source_rgba(*HL, 0.55); ctx.rectangle(x0 - 26, y0 + 112 - 70 * level - 30, 52, 70 * level + 10); ctx.fill()
    # tube
    ctx.set_source_rgba(0.8, 0.8, 0.8, 0.5); ctx.set_line_width(2)
    ctx.move_to(x0, y0 + 112); ctx.curve_to(x0 + 10, y0 + 260, BED[0] - 300, BED[1] - 120, BED[0] - 330 + 160, BED[1] - 50); ctx.stroke()
    # drip (stops when the power fails, purely visual rhythm)
    if t < T_OFF:
        q = (t * 1.2) % 1.0
        ctx.set_source_rgba(*HL, 0.8 * (1 - q)); ctx.arc(x0, y0 + 125 + 40 * q * q, 4, 0, 2 * math.pi); ctx.fill()

def draw_monitor(ctx, t, pw):
    x, y, w, h = MON
    # stand
    ctx.set_source_rgba(0.33, 0.33, 0.33, 1); ctx.rectangle(x + w / 2 - 5, y + h, 10, 1200 - y - h); ctx.fill()
    ctx.rectangle(x + w / 2 - 55, 1196, 110, 8); ctx.fill()
    # casing
    ctx.set_source_rgba(0.22, 0.22, 0.22, 1); ctx.rectangle(x - 14, y - 14, w + 28, h + 28); ctx.fill()
    ctx.set_source_rgba(*OLIVE, 0.9); ctx.set_line_width(2); ctx.rectangle(x - 14, y - 14, w + 28, h + 28); ctx.stroke()
    on = 1.0 if t < T_OFF else (1 - seg(t, T_OFF, T_OFF + 0.2))
    if t >= T_CUT: on *= 0.65 + 0.35 * pw
    ctx.set_source_rgba(0.04, 0.05, 0.04, 1); ctx.rectangle(x, y, w, h); ctx.fill()
    if on > 0:
        # grid
        ctx.set_source_rgba(*OLIVE, 0.18 * on); ctx.set_line_width(1)
        for gx in range(int(x), int(x + w), 21): ctx.move_to(gx + .5, y); ctx.line_to(gx + .5, y + h)
        for gy in range(int(y), int(y + h), 21): ctx.move_to(x, gy + .5); ctx.line_to(x + w, gy + .5)
        ctx.stroke()
        win = 2.4
        flat = t > T_FLAT
        for k in range(0, int(w) + 1, 2):
            ts = t - win * (1 - k / w)
            vv = ecg_val(ts)
            yy = y + h * 0.58 - vv * h * 0.42
            if k == 0: ctx.move_to(x + k, yy)
            else: ctx.line_to(x + k, yy)
        blink = 0.55 + 0.45 * math.sin(t * 9) if flat else 1
        col = (1, 1, 1) if t > T_FLAT + 0.3 else HL
        ctx.set_source_rgba(*col, 0.95 * on * blink); ctx.set_line_width(3); ctx.stroke()
        # leading dot
        vv = ecg_val(t)
        glow_dot(ctx, x + w, y + h * 0.58 - vv * h * 0.42, 14, on)
    # status LED
    ctx.set_source_rgba(*(HL if t < T_FLAT else (0.35, 0.35, 0.35)), 1); ctx.arc(x + w + 2, y + h + 6, 3, 0, 2 * math.pi); ctx.fill()

def draw_lamp(ctx, t, pw):
    x, y = LAMP
    ctx.set_source_rgba(0.35, 0.35, 0.35, 1); ctx.set_line_width(2); ctx.move_to(x, 560); ctx.line_to(x, y - 20); ctx.stroke()
    ctx.move_to(x - 70, y + 14); ctx.line_to(x - 28, y - 22); ctx.line_to(x + 28, y - 22); ctx.line_to(x + 70, y + 14); ctx.close_path()
    ctx.set_source_rgba(0.28, 0.28, 0.28, 1); ctx.fill()
    if pw > 0:
        ctx.save(); ctx.set_operator(cairo.OPERATOR_ADD)
        g = cairo.LinearGradient(0, y, 0, BED[1] + 80)
        g.add_color_stop_rgba(0, 1, 0.92, 0.7, 0.16 * pw); g.add_color_stop_rgba(1, 1, 0.9, 0.6, 0)
        ctx.move_to(x - 64, y + 14); ctx.line_to(x + 64, y + 14); ctx.line_to(x + 330, BED[1] + 80); ctx.line_to(x - 330, BED[1] + 80); ctx.close_path()
        ctx.set_source(g); ctx.fill()
        g = cairo.RadialGradient(x, y + 16, 0, x, y + 16, 60)
        g.add_color_stop_rgba(0, 1, 0.95, 0.8, 0.9 * pw); g.add_color_stop_rgba(1, 1, 0.9, 0.6, 0)
        ctx.set_source(g); ctx.arc(x, y + 16, 60, 0, 2 * math.pi); ctx.fill()
        ctx.restore()
    ctx.set_source_rgba(1, 0.95, 0.8, 0.25 + 0.75 * pw); ctx.save(); ctx.translate(x, y + 16); ctx.scale(1, 0.3); ctx.arc(0, 0, 50, 0, 2 * math.pi); ctx.restore(); ctx.fill()

HUN = (90, 290, 420, 300)
PWR = (570, 290, 420, 300)

def draw_hunger_card(ctx, t):
    x, y, w, h = HUN
    p = seg(t, T_HUNGER - 0.15, T_HUNGER + 0.3)
    if p <= 0: return
    panel_in(ctx, x, y, w, h, p)
    ia = seg(t, T_HUNGER, T_HUNGER + 0.3)
    cx, cy = x + w / 2 - 4, y + 118
    # empty plate, a slow searching ring around it
    sc = 1.55 * (0.7 + 0.3 * eback(seg(t, T_HUNGER, T_HUNGER + 0.45)))
    draw_icon(ctx, icon_plate, cx, cy, 100 * sc, (*HL, ia))
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(t * 0.8)
    ctx.set_source_rgba(*OLIVE, 0.6 * ia); ctx.set_dash([8, 10]); ctx.set_line_width(2); ctx.arc(0, 0, 88, 0, 2 * math.pi); ctx.stroke(); ctx.set_dash([])
    ctx.restore()
    # crumbs falling away = nothing left on the plate
    for k in range(6):
        q = ((t - T_HUNGER) * 0.6 + rnd(k, 3)) % 1.0
        if t < T_HUNGER: break
        ctx.set_source_rgba(*HL, 0.6 * (1 - q) * ia); ctx.arc(cx - 18 + 36 * rnd(k, 1), cy - 8 + 40 * q, 3, 0, 2 * math.pi); ctx.fill()
    draw_text(ctx, "الجوع", "black", 66, x + w / 2 - 4, y + 245, "center", alpha=seg(t, T_HUNGER + 0.05, T_HUNGER + 0.3),
              wipe=eout(seg(t, T_HUNGER + 0.05, T_HUNGER + 0.45)))

def draw_power_card(ctx, t):
    x, y, w, h = PWR
    p = seg(t, T_CUT - 0.35, T_CUT)
    if p <= 0: return
    panel_in(ctx, x, y, w, h, p)
    ia = seg(t, T_CUT - 0.25, T_CUT)
    # pylon (right) -> cable -> hospital socket (left); cable snaps on "قطع"
    px, py = x + w - 92, y + 130
    ctx.set_source_rgba(*HL, ia); ctx.set_line_width(3.2)
    ctx.move_to(px - 34, py + 70); ctx.line_to(px - 8, py - 70); ctx.line_to(px + 8, py - 70); ctx.line_to(px + 34, py + 70); ctx.stroke()
    for yy, hw in ((-40, 44), (-12, 34)):
        ctx.move_to(px - hw, py + yy); ctx.line_to(px + hw, py + yy); ctx.stroke()
    ctx.move_to(px - 24, py + 30); ctx.line_to(px + 18, py - 12); ctx.move_to(px + 24, py + 30); ctx.line_to(px - 18, py - 12); ctx.stroke()
    bxc, byc = x + 92, y + 120
    draw_icon(ctx, icon_bolt, bxc, byc, 120, (*([lerp(1, 0.3, seg(t, T_OFF, T_OFF + 0.3))] * 3), ia) if t < T_OFF else (0.35, 0.35, 0.35, ia))
    if t < T_OFF:
        ctx.save(); ctx.set_operator(cairo.OPERATOR_ADD)
        g = cairo.RadialGradient(bxc, byc, 0, bxc, byc, 80); g.add_color_stop_rgba(0, *HL, 0.4 * ia * power(t)); g.add_color_stop_rgba(1, *HL, 0)
        ctx.set_source(g); ctx.arc(bxc, byc, 80, 0, 2 * math.pi); ctx.fill(); ctx.restore()
    # strike-through once power dies
    sl = eout(seg(t, T_OFF, T_OFF + 0.3))
    if sl > 0:
        ctx.set_source_rgba(*DARK, 1); ctx.set_line_width(12); ctx.move_to(bxc - 50, byc - 50); ctx.line_to(bxc - 50 + 100 * sl, byc - 50 + 100 * sl); ctx.stroke()
        ctx.set_source_rgba(*HL, 1); ctx.set_line_width(5); ctx.move_to(bxc - 50, byc - 50); ctx.line_to(bxc - 50 + 100 * sl, byc - 50 + 100 * sl); ctx.stroke()
    # cable
    gap = eout(seg(t, T_CUT, T_CUT + 0.35)) * 26
    mid = (px + bxc) / 2 + 10
    sag = lambda u: py - 40 + 30 * math.sin(math.pi * u)
    ctx.set_source_rgba(*HL, ia); ctx.set_line_width(3)
    ctx.move_to(px - 20, py - 40)
    ctx.curve_to(px - 60, py - 10, mid + 40, py - 6 + gap * 1.5, mid + 6 + gap * 0.3, py - 8 + gap * 2.4); ctx.stroke()
    ctx.move_to(bxc + 50, byc - 20)
    ctx.curve_to(bxc + 70, py - 6, mid - 40, py - 6 + gap * 1.4, mid - 6 - gap * 0.3, py - 8 + gap * 2.6); ctx.stroke()
    sparks(ctx, mid, py - 8, t - T_CUT, 14, 0.8)
    if T_CUT < t < T_OFF:
        sparks(ctx, mid + 6, py + 50, (t - T_CUT - 0.6) % 0.55 if t > T_CUT + 0.6 else -1, 6, 0.35)
    draw_text(ctx, "قطع الكهرباء", "black", 58, x + w / 2 - 4, y + 250, "center", alpha=seg(t, T_CUT, T_CUT + 0.25),
              wipe=eout(seg(t, T_CUT, T_CUT + 0.5)))

def draw_battery(ctx, t):
    a = seg(t, T_CUT + 0.1, T_CUT + 0.4)
    if a <= 0: return
    x, y, w, h = 860, 612, 110, 50
    lvl = 1 - eio(seg(t, T_CUT + 0.2, T_OFF + 0.2))
    ctx.set_source_rgba(*HL, a); ctx.set_line_width(3); ctx.rectangle(x, y, w, h); ctx.stroke()
    ctx.rectangle(x - 10, y + 16, 8, h - 32); ctx.fill()
    ctx.set_source_rgba(*(HL if lvl > 0.2 else (0.55, 0.43, 0.2)), a); ctx.rectangle(x + w - 6 - (w - 12) * lvl, y + 6, (w - 12) * lvl, h - 12); ctx.fill()
    draw_text(ctx, f"{int(round(lvl * 100))}%", "black", 52, x - 30, y + h / 2, "right", alpha=a, color=HL8, ltr=True)

def draw_dev_caption(ctx, t):
    p = seg(t, T_DEV - 0.05, T_DEV + 0.3)
    if p <= 0: return
    y = 1330
    s = "توقف الأجهزة الطبية"
    tw = text_w(s, "black", 62)
    bw, bh = tw + 70, 100
    bx = W / 2 - bw / 2
    ww = bw * eout(p)
    ctx.save(); ctx.rectangle(bx + bw - ww, y - 4, ww + 4, bh + 8); ctx.clip()
    ctx.set_source_rgba(*DARK, 0.92); ctx.rectangle(bx, y, bw, bh); ctx.fill()
    ctx.set_source_rgba(*OLIVE, 1); ctx.rectangle(bx + bw - 10, y, 10, bh); ctx.fill()
    ctx.set_source_rgba(*HL, 1); ctx.rectangle(bx, y - 4, bw * eout(seg(t, T_DEV + 0.1, T_DEV + 0.8)), 4); ctx.fill()
    ctx.restore()
    draw_text(ctx, s, "black", 62, bx + bw - 34, y + bh / 2, "right", alpha=seg(t, T_DEV + 0.1, T_DEV + 0.35),
              wipe=eout(seg(t, T_DEV + 0.1, T_DEV + 0.9)))
    # power-plug pictogram beside the caption: unplugged when devices stop
    ux, uy = bx - 70, y + bh / 2
    a = seg(t, T_DEV + 0.2, T_DEV + 0.5) * (1 - seg(t, T_CUT, T_CUT + 0.3))
    if a > 0:
        off = 26 * eout(seg(t, 6.3, 6.9))
        ctx.set_source_rgba(*HL, a); ctx.set_line_width(4)
        ctx.rectangle(ux - 18 + off, uy - 16, 26, 32); ctx.fill()
        ctx.rectangle(ux - 30 + off, uy - 10, 12, 4); ctx.rectangle(ux - 30 + off, uy + 6, 12, 4); ctx.fill()
        ctx.move_to(ux + 8 + off, uy); ctx.line_to(ux + 40, uy); ctx.stroke()
        ctx.rectangle(ux - 58, uy - 22, 10, 44); ctx.fill()

JETS_B = [  # sprite, t0, t1, x0, x1, y, scale, alpha
    (JET_SIDE, T_JET, T_JET + 1.5, 1500, -900, 455, 0.56, 1.0),
    (JET_TOP, T_JET + 0.35, T_JET + 1.85, 1300, -520, 300, 0.30, 0.8),
]

def draw_jets_B(ctx, t):
    for spr, t0, t1, x0, x1, y, sc, a in JETS_B:
        p = seg(t, t0, t1)
        if p <= 0 or p >= 1: continue
        x = lerp(x0, x1, p); yy = y + 10 * math.sin(t * 2.2) - 30 * p
        speed = (x1 - x0) / (t1 - t0) / FPS
        w = spr[1] * sc
        g = cairo.LinearGradient(x + w * 0.4, yy, x + w * 0.4 + 900, yy)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.22 * a); g.add_color_stop_rgba(1, 1, 1, 1, 0)
        ctx.set_source(g); ctx.set_line_width(5 * sc / 0.5); ctx.move_to(x + w * 0.42, yy + 6); ctx.line_to(x + w * 0.42 + 900, yy + 6); ctx.stroke()
        draw_sprite(ctx, spr, x, yy, sc, -0.03, a, blur_dx=-speed * 1.2)

def draw_B(ctx, t):
    # background: the hospital photo, blurred and darkened, slowly pushing in
    sw, sh = HOSP_BG_WH
    pw = power(t)
    kb = 1.0 + 0.08 * seg(t, 4.0, 10.5)
    sc = max(W / sw, H / sh) * 1.08 * kb
    ctx.save(); ctx.translate(W / 2 + 20 * seg(t, 4, 10.5), H / 2); ctx.scale(sc, sc); ctx.translate(-sw / 2, -sh / 2)
    ctx.set_source_surface(HOSP_BG, 0, 0); ctx.paint_with_alpha(0.55 + 0.45 * pw)
    ctx.restore()
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgba(0, *DARK, 0.55); g.add_color_stop_rgba(0.45, *DARK, 0.35); g.add_color_stop_rgba(1, *DARK, 0.85)
    ctx.set_source(g); ctx.paint()
    # floor line
    ctx.set_source_rgba(*OLIVE, 0.6); ctx.rectangle(60, 1206, W - 120, 2); ctx.fill()
    shake = bump(t, [T_JET + 0.5], 0.9, 1) * 5
    ctx.save(); ctx.translate(shake * math.sin(t * 60), shake * math.cos(t * 51))
    draw_lamp(ctx, t, pw)
    draw_iv(ctx, t, pw)
    draw_bed(ctx, t, pw)
    draw_monitor(ctx, t, pw)
    ctx.restore()
    draw_hunger_card(ctx, t)
    draw_power_card(ctx, t)
    draw_dev_caption(ctx, t)
    draw_battery(ctx, t)
    draw_jets_B(ctx, t)
    # blackout
    off = seg(t, T_OFF, T_OFF + 0.3)
    if off > 0:
        ctx.set_source_rgba(0, 0, 0, 0.42 * off); ctx.paint()
    if T_CUT <= t < T_OFF:
        ctx.set_source_rgba(0, 0, 0, 0.25 * (1 - pw)); ctx.paint()

# ================================================================ SCENE C  (10.05 - 16.45)  medicine stock
T_STOCK = 11.84
T_HUND = 12.28
T_KINDS = 13.36
T_MEDS = 14.24
T_GONE = 15.30
T_ALL = 15.66
CAB = (110, 600, 860, 600)
ROWS, COLS = 3, 5

def item_slot(k):
    r, c = divmod(k, COLS)
    x, y, w, h = CAB
    cw = (w - 40) / COLS
    return x + w - 20 - cw * (c + 0.5), y + 20 + r * (h - 20) / ROWS + 90

def gone_time(k):
    order = sorted(range(ROWS * COLS), key=lambda j: rnd(j, 41))
    return T_GONE + 0.05 + 0.55 * order.index(k) / (ROWS * COLS)

_GONE = [gone_time(k) for k in range(ROWS * COLS)]

def stock_level(t):
    return 1 - eio(seg(t, T_GONE, T_ALL + 0.45))

def draw_C(ctx, t):
    g = cairo.RadialGradient(W / 2, H * 0.45, 100, W / 2, H * 0.45, 1300)
    g.add_color_stop_rgb(0, 0.14, 0.135, 0.125); g.add_color_stop_rgb(1, 0.07, 0.07, 0.07)
    ctx.set_source(g); ctx.paint()
    off = (t * 8) % 60
    ctx.set_source_rgba(*HL, 0.06)
    for yy in range(-60, H + 60, 60):
        for xx in range(0, W + 60, 60):
            ctx.rectangle(xx - 1 + (off if (yy // 60) % 2 else -off) * 0.3, yy + off, 2, 2)
    ctx.fill()
    x, y, w, h = CAB
    ca = eout(seg(t, 10.2, 10.6))
    # cabinet
    ctx.set_source_rgba(*DARK, 0.92 * ca); ctx.rectangle(x, y, w, h); ctx.fill()
    ctx.set_source_rgba(*OLIVE, ca); ctx.set_line_width(3); ctx.rectangle(x, y, w, h); ctx.stroke()
    for r in range(1, ROWS + 1):
        sy = y + 20 + r * (h - 20) / ROWS - 18
        ctx.set_source_rgba(*OLIVE, 0.9 * ca); ctx.rectangle(x + w - (w - 20) * eout(seg(t, 10.3 + 0.08 * r, 10.7 + 0.08 * r)) - 10, sy, (w - 20) * eout(seg(t, 10.3 + 0.08 * r, 10.7 + 0.08 * r)), 8); ctx.fill()
    corner_frame(ctx, x - 18, y - 18, w + 36, h + 36, ca, L=40)
    # medicines fill the shelves, then vanish one by one
    for k in range(ROWS * COLS):
        ix, iy = item_slot(k)
        ap = seg(t, 10.45 + 0.07 * k, 10.75 + 0.07 * k)
        if ap <= 0: continue
        gt = _GONE[k]
        gp = seg(t, gt, gt + 0.35)
        if gp >= 1:
            ctx.set_source_rgba(*HL, 0.22); ctx.set_line_width(2); ctx.set_dash([6, 6])
            ctx.rectangle(ix - 52, iy - 60, 104, 120); ctx.stroke(); ctx.set_dash([])
            continue
        fn = MEDS[k % len(MEDS)]
        s = 118 * eback(ap) * (1 - 0.4 * gp)
        col = (lerp(HL[0], 0.9, 0.0), HL[1], HL[2], (1 - gp) * min(1, ap * 2))
        if k % 3 == 1: col = (0.88, 0.86, 0.82, col[3])
        draw_icon(ctx, fn, ix, iy - 40 * ein(gp) + 6 * math.sin(t * 1.4 + k) * (1 - gp), s, col, cut=DARK)
        if 0 < gp < 1:
            ctx.set_source_rgba(*HL, 0.8 * (1 - gp)); ctx.set_line_width(2); ctx.arc(ix, iy, 30 + 60 * gp, 0, 2 * math.pi); ctx.stroke()
    light_sweep(ctx, t, 11.0, 1.2, x, y, w, h, 0.10)
    # header: rolling odometer that settles on "مئات"
    if t >= 11.85:
        if t < T_HUND + 0.12:
            n = int((t - 11.85) * 2400) % 1000
            n = max(100, n)
            draw_text(ctx, f"{n:03d}", "black", 170, W / 2, 390, "center", alpha=seg(t, 11.85, 11.95) * 0.9, color=HL8, ltr=True)
        else:
            q = seg(t, T_HUND + 0.12, T_HUND + 0.35)
            draw_text(ctx, "مئات", "black", 175, W / 2, 380, "center", alpha=q, color=HL8,
                      scale=1 + 0.25 * (1 - eout(q)) + bump(t, [T_ALL], 0.3, 0.04), glow=1.0)
    draw_text(ctx, "الأصناف", "bold", 74, W / 2, 520, "center", alpha=seg(t, T_KINDS, T_KINDS + 0.2), wipe=eout(seg(t, T_KINDS, T_KINDS + 0.5)))
    # caption under cabinet
    draw_text(ctx, "من الأدوية الأساسية", "black", 66, W / 2, 1290, "center", alpha=seg(t, T_MEDS, T_MEDS + 0.2),
              wipe=eout(seg(t, T_MEDS, T_MEDS + 0.9)))
    # stock gauge
    ga = seg(t, T_STOCK - 0.1, T_STOCK + 0.25)
    if ga > 0:
        gx, gy, gw, gh = 300, 1390, 560, 22
        lvl = stock_level(t)
        draw_text(ctx, "المخزون", "bold", 46, gx + gw + 108, gy + gh / 2, "right", alpha=ga)
        ctx.set_source_rgba(0.25, 0.25, 0.25, ga); ctx.rectangle(gx, gy, gw, gh); ctx.fill()
        ctx.set_source_rgba(*HL, ga); ctx.rectangle(gx + gw - gw * lvl * eout(ga), gy, gw * lvl * eout(ga), gh); ctx.fill()
        for k in range(1, 10):
            ctx.set_source_rgba(*DARK, ga); ctx.rectangle(gx + gw * k / 10 - 1, gy, 2, gh); ctx.fill()
        draw_text(ctx, f"{int(round(lvl * 100 * eout(ga)))}%", "black", 50, gx - 18, gy + gh / 2, "right", alpha=ga, color=HL8, ltr=True)
    # "نفد تماماً" stamp
    sp = seg(t, T_ALL, T_ALL + 0.22)
    if sp > 0:
        s = "نفد تماماً"
        sc = lerp(1.8, 1.0, eout(sp))
        hit = t - T_ALL - 0.22
        sx = sy = 0
        if 0 <= hit < 0.4:
            e = math.exp(-hit * 9) * 10; sx = e * math.sin(hit * 80); sy = e * math.cos(hit * 70)
        ctx.save(); ctx.translate(W / 2 + sx, y + h / 2 + sy); ctx.rotate(-0.08); ctx.scale(sc, sc)
        tw = text_w(s, "black", 110)
        bw, bh = tw + 80, 170
        ctx.set_source_rgba(*DARK, 0.88 * sp); ctx.rectangle(-bw / 2, -bh / 2, bw, bh); ctx.fill()
        ctx.set_source_rgba(*HL, sp); ctx.set_line_width(6); ctx.rectangle(-bw / 2, -bh / 2, bw, bh); ctx.stroke()
        ctx.set_line_width(2); ctx.rectangle(-bw / 2 + 12, -bh / 2 + 12, bw - 24, bh - 24); ctx.stroke()
        draw_text(ctx, s, "black", 110, 0, 4, "center", alpha=sp, color=HL8)
        ctx.restore()

# ================================================================ SCENE D  (16.05 - 23.9)  diabetes
T_DIAB = 16.80
T_SUGAR = 17.84
T_DIET = 18.34
T_MEALS = 20.22
T_MEAL_ICONS = 21.04
T_DAILY = 22.26
CARDS = [(90, 300, 900, 330), (90, 700, 900, 330), (90, 1100, 900, 330)]

def card_frame(ctx, k, t, t0, label, label_t, color=(255, 255, 255)):
    x, y, w, h = CARDS[k]
    p = seg(t, t0 - 0.15, t0 + 0.3)
    if p <= 0: return 0
    panel_in(ctx, x, y, w, h, p)
    # icon well on the right (RTL)
    ix, iy, iw = x + w - 300, y + 25, 270
    ctx.set_source_rgba(*OLIVE, 0.16 * p); ctx.rectangle(ix, iy, iw, h - 50); ctx.fill()
    ctx.set_source_rgba(*OLIVE, 0.5 * p); ctx.set_line_width(1.2); ctx.rectangle(ix + .5, iy + .5, iw - 1, h - 51); ctx.stroke()
    return p

def draw_D(ctx, t):
    g = cairo.RadialGradient(W / 2, H * 0.45, 100, W / 2, H * 0.45, 1300)
    g.add_color_stop_rgb(0, 0.135, 0.135, 0.135); g.add_color_stop_rgb(1, 0.07, 0.07, 0.07)
    ctx.set_source(g); ctx.paint()
    off = (t * 8) % 60
    ctx.set_source_rgba(*HL, 0.06)
    for yy in range(-60, H + 60, 60):
        for xx in range(0, W + 60, 60):
            ctx.rectangle(xx - 1 + (off if (yy // 60) % 2 else -off) * 0.3, yy + off, 2, 2)
    ctx.fill()
    # spine connecting the three cards
    for k, t0 in ((1, T_DIET), (2, T_MEALS)):
        p = seg(t, t0 - 0.4, t0 - 0.05)
        if p <= 0: continue
        x0 = CARDS[k][0] + CARDS[k][2] - 165
        ya = CARDS[k - 1][1] + CARDS[k - 1][3] + 10; yb = CARDS[k][1] - 10
        ctx.set_source_rgba(*HL, 0.9); ctx.set_line_width(2.6); ctx.move_to(x0, ya); ctx.line_to(x0, lerp(ya, yb, eio(p))); ctx.stroke()
        ctx.arc(x0, ya, 5, 0, 2 * math.pi); ctx.fill()
        if p >= 1: glow_dot(ctx, x0, lerp(ya, yb, (t * 1.5) % 1), 14, 1)
    dim = 1 - 0.55 * seg(t, 23.15, 23.5)
    # --- card 1: diabetic elderly patient
    p = card_frame(ctx, 0, t, T_DIAB, "", 0)
    if p > 0:
        x, y, w, h = CARDS[0]
        cx, cy = x + w - 165, y + h / 2
        walk = seg(t, T_DIAB, 23.5)
        draw_icon(ctx, icon_elder, cx - 40 + 18 * math.sin(walk * 3), cy + 8, 230 * eout(seg(t, T_DIAB, T_DIAB + 0.4)), (0.9, 0.9, 0.88, p), phase=t * 4)
        dp = seg(t, T_SUGAR, T_SUGAR + 0.35)
        if dp > 0:
            pul = 1 + 0.08 * math.sin(t * 6)
            draw_icon(ctx, icon_drop, cx + 80, cy - 60, 90 * eback(dp) * pul, (*HL, dp))
            draw_icon(ctx, icon_glucometer, cx + 82, cy + 70, 80 * eback(seg(t, T_SUGAR + 0.15, T_SUGAR + 0.5)), (*HL, seg(t, T_SUGAR + 0.15, T_SUGAR + 0.4)))
            # glucometer screen: digits flicker while reading
            if t > T_SUGAR + 0.4:
                ctx.set_source_rgba(*HL, 0.8 * (0.5 + 0.5 * math.sin(t * 10))); ctx.rectangle(cx + 82 - 12, cy + 70 - 22, 24, 4); ctx.fill()
        draw_text(ctx, "مرضى السكري", "black", 76, x + w - 330, y + h / 2 - 10, "right", alpha=seg(t, T_DIAB + 0.05, T_DIAB + 0.3) * dim,
                  wipe=eout(seg(t, T_DIAB + 0.05, T_SUGAR + 0.4)))
        ctx.set_source_rgba(*HL, p * dim); ctx.rectangle(x + w - 330 - 380 * eout(seg(t, T_SUGAR, T_SUGAR + 0.5)), y + h / 2 + 50, 380 * eout(seg(t, T_SUGAR, T_SUGAR + 0.5)), 3); ctx.fill()
    # --- card 2: specific diet (plate fills in segments)
    p = card_frame(ctx, 1, t, T_DIET, "", 0)
    if p > 0:
        x, y, w, h = CARDS[1]
        cx, cy = x + w - 165, y + h / 2
        R = 100 * eout(seg(t, T_DIET, T_DIET + 0.4))
        ctx.set_source_rgba(0.9, 0.9, 0.88, p); ctx.set_line_width(5); ctx.arc(cx, cy, R + 12, 0, 2 * math.pi); ctx.stroke()
        segs = [(0.5, HL, 18.85), (0.25, (0.9, 0.9, 0.88), 19.3), (0.25, OLIVE, 19.75)]
        a0 = -math.pi / 2
        for frac, col, ts in segs:
            q = eout(seg(t, ts, ts + 0.4))
            if q > 0:
                ctx.move_to(cx, cy); ctx.arc(cx, cy, R * (0.85 + 0.15 * q), a0, a0 + 2 * math.pi * frac * q); ctx.close_path()
                ctx.set_source_rgba(*col, 0.95 * p); ctx.fill()
            a0 += 2 * math.pi * frac
        ctx.set_source_rgba(*DARK, p); ctx.set_line_width(4)
        for ang in (-math.pi / 2, math.pi / 2, math.pi):
            if t > 18.85:
                ctx.move_to(cx, cy); ctx.line_to(cx + math.cos(ang) * R, cy + math.sin(ang) * R); ctx.stroke()
        # fork & knife
        ctx.set_source_rgba(0.9, 0.9, 0.88, p); ctx.set_line_width(5)
        ctx.move_to(cx - R - 34, cy - 60); ctx.line_to(cx - R - 34, cy + 70); ctx.stroke()
        ctx.move_to(cx + R + 34, cy - 66); ctx.curve_to(cx + R + 46, cy - 40, cx + R + 42, cy - 10, cx + R + 34, cy); ctx.line_to(cx + R + 34, cy + 70); ctx.stroke()
        draw_text(ctx, "نمط غذائي معين", "black", 72, x + w - 330, y + h / 2 - 10, "right", alpha=seg(t, T_DIET + 0.05, T_DIET + 0.3) * dim,
                  wipe=eout(seg(t, T_DIET + 0.05, 20.0)))
        ctx.set_source_rgba(*HL, p * dim); ctx.rectangle(x + w - 330 - 380 * eout(seg(t, 19.7, 20.2)), y + h / 2 + 50, 380 * eout(seg(t, 19.7, 20.2)), 3); ctx.fill()
    # --- card 3: fixed number of meals per day (24h dial)
    p = card_frame(ctx, 2, t, T_MEALS, "", 0)
    if p > 0:
        x, y, w, h = CARDS[2]
        cx, cy = x + w - 165, y + h / 2
        R = 112 * eout(seg(t, T_MEALS, T_MEALS + 0.4))
        ctx.set_source_rgba(0.9, 0.9, 0.88, p); ctx.set_line_width(4); ctx.arc(cx, cy, R, 0, 2 * math.pi); ctx.stroke()
        for k in range(24):
            ang = -math.pi / 2 + k / 24 * 2 * math.pi
            l = 14 if k % 6 == 0 else 7
            ctx.set_line_width(3 if k % 6 == 0 else 1.5)
            ctx.move_to(cx + math.cos(ang) * (R - 4), cy + math.sin(ang) * (R - 4)); ctx.line_to(cx + math.cos(ang) * (R - 4 - l), cy + math.sin(ang) * (R - 4 - l)); ctx.stroke()
        sweep = eio(seg(t, T_MEALS + 0.3, 22.9))
        hand = -math.pi / 2 + (7 + 15 * sweep) / 24 * 2 * math.pi
        # swept arc
        ctx.set_source_rgba(*OLIVE, 0.35 * p); ctx.move_to(cx, cy)
        ctx.arc(cx, cy, R - 22, -math.pi / 2 + 7 / 24 * 2 * math.pi, hand); ctx.close_path(); ctx.fill()
        ctx.set_source_rgba(*HL, p); ctx.set_line_width(5); ctx.move_to(cx, cy); ctx.line_to(cx + math.cos(hand) * (R - 18), cy + math.sin(hand) * (R - 18)); ctx.stroke()
        ctx.arc(cx, cy, 7, 0, 2 * math.pi); ctx.fill()
        # meal slots light up as the hand reaches them
        for k, hr in enumerate((7, 10, 13, 16.5, 19.5, 22)):
            ang = -math.pi / 2 + hr / 24 * 2 * math.pi
            reach = 7 + 15 * sweep >= hr - 0.01
            q = seg(t, T_MEAL_ICONS + 0.25 * k, T_MEAL_ICONS + 0.25 * k + 0.3)
            if q <= 0: continue
            mx, my = cx + math.cos(ang) * (R + 30), cy + math.sin(ang) * (R + 30)
            ctx.set_source_rgba(*(HL if reach else (0.4, 0.4, 0.4)), q); ctx.arc(mx, my, 13 * eback(q), 0, 2 * math.pi); ctx.fill()
            ctx.set_source_rgba(*DARK, q); ctx.set_line_width(2); ctx.arc(mx, my, 7 * eback(q), 0, 2 * math.pi); ctx.stroke()
        draw_text(ctx, "وجبات محددة يومياً", "black", 66, x + w - 330, y + h / 2 - 10, "right", alpha=seg(t, T_MEALS + 0.05, T_MEALS + 0.3) * dim,
                  wipe=eout(seg(t, T_MEALS + 0.05, T_DAILY + 0.6)))
        ctx.set_source_rgba(*HL, p * dim); ctx.rectangle(x + w - 330 - 380 * eout(seg(t, T_DAILY, T_DAILY + 0.5)), y + h / 2 + 50, 380 * eout(seg(t, T_DAILY, T_DAILY + 0.5)), 3); ctx.fill()
    # "وهذا": each card gets struck through
    for k in range(3):
        q = eio(seg(t, 23.15 + 0.12 * k, 23.45 + 0.12 * k))
        if q <= 0: continue
        x, y, w, h = CARDS[k]
        ctx.set_source_rgba(*HL, 0.95); ctx.set_line_width(5)
        ctx.move_to(x + w - 20, y + h / 2 + 4); ctx.line_to(x + w - 20 - (w - 40) * q, y + h / 2 - 4); ctx.stroke()

# ================================================================ SCENE E  (23.7 - 26.8)  "شبه مستحيل في غزة"
CAM_E = [(23.7, _wx, _wy + 1.5, 70.0), (25.6, 1.3, -5.2, 19.0), (26.8, 1.3, -5.2, 17.8)]
fE = [pchip([c[0] for c in CAM_E], [c[k] for c in CAM_E]) for k in (1, 2)]
fEz = pchip([c[0] for c in CAM_E], [math.log(c[3]) for c in CAM_E])

def draw_E(ctx, t):
    v = View(fE[0](t), fE[1](t), math.exp(fEz(t)), math.radians(1.5 * seg(t, 23.7, 26.8)), t)
    map_bg(ctx)
    draw_grid(ctx, v, 1)
    glow = seg(t, 25.62, 25.9) * (0.6 + 0.4 * math.sin(t * 6))
    draw_map(ctx, v, 1, 1, clamp((v.z - 30) / 50), gaza_hl=0, strip_glow=glow)
    if t > 25.62:
        ctx.save(); v.apply(ctx)
        for r in MAP["strip"]:
            for ring in r: ring_path(ctx, ring)
        ctx.restore()
        ctx.set_source_rgba(*OLIVE, 0.22 * seg(t, 25.62, 25.9)); ctx.fill()
    # gradient behind the headline for legibility
    g = cairo.LinearGradient(0, 250, 0, 900)
    g.add_color_stop_rgba(0, 0, 0, 0, 0.55); g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.set_source(g); ctx.rectangle(0, 0, W, 900); ctx.fill()
    # dolly-zoom feel: map pulls out while the headline pushes in
    sc = 1 + 0.06 * seg(t, 23.85, 26.8)
    draw_text(ctx, "شبه مستحيل", "black", 128, W / 2, 470, "center", alpha=seg(t, 23.85, 24.05), color=HL8, scale=sc + bump(t, [24.78], 0.35, 0.06),
              wipe=eout(seg(t, 23.85, 25.2)), glow=1.0)
    draw_text(ctx, "في غزة", "black", 96, W / 2, 640, "center", alpha=seg(t, 25.62, 25.8), scale=sc * (1 + 0.2 * (1 - eout(seg(t, 25.62, 25.95)))),
              wipe=eout(seg(t, 25.62, 26.0)))

# ================================================================ compositing / post
def group(ctx, fn, t, alpha, scale=1.0, cx=W / 2, cy=H / 2, dx=0.0, blur=0.0):
    if alpha <= 0.002: return
    ctx.push_group()
    ctx.save(); ctx.translate(cx + dx, cy); ctx.scale(scale, scale); ctx.translate(-cx, -cy)
    fn(ctx, t)
    ctx.restore()
    pat = ctx.pop_group()
    n = 5 if abs(blur) > 2 else 1
    for k in range(n):
        off = blur * (k / (n - 1) - 0.5) if n > 1 else 0
        pat.set_matrix(cairo.Matrix(x0=-off))
        ctx.set_source(pat); ctx.paint_with_alpha(alpha / (k + 1) if n > 1 else alpha)

yy_, xx_ = np.mgrid[0:H, 0:W]
_d = np.sqrt(((xx_ - W / 2) / (W / 2)) ** 2 + ((yy_ - H / 2) / (H / 2)) ** 2)
VIG = np.clip(1.0 - 0.42 * np.clip(_d - 0.5, 0, None) ** 1.6, 0.45, 1.0).astype(np.float32)[..., None]
del yy_, xx_, _d
_rng = np.random.default_rng(7)
GRAIN = [_rng.normal(0, 2.2, (H // 2, W // 2, 1)).astype(np.float32) for _ in range(6)]

def surf_array(surf):
    return np.ndarray((H, W, 4), np.uint8, buffer=surf.get_data())

def bloom(surf, strength=0.7):
    a = surf_array(surf)
    small = Image.fromarray(a[..., :3].copy()).resize((W // 4, H // 4), Image.BILINEAR)
    s = np.asarray(small).astype(np.float32) / 255
    lum = s.max(axis=2, keepdims=True)
    s = s * np.clip((lum - 0.62) / 0.38, 0, 1)
    im = Image.fromarray((s * 255).astype(np.uint8))
    b1 = np.asarray(im.filter(ImageFilter.GaussianBlur(3))).astype(np.float32)
    b2 = np.asarray(im.filter(ImageFilter.GaussianBlur(11))).astype(np.float32)
    b = Image.fromarray(np.clip(b1 * 0.8 + b2 * 1.2, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
    a[..., :3] = np.clip(a[..., :3].astype(np.float32) + np.asarray(b).astype(np.float32) * strength, 0, 255).astype(np.uint8)
    surf.mark_dirty()

PHC = (PHOTO[0] + PHOTO[2] / 2, PHOTO[1] + PHOTO[3] / 2)

def render(i):
    t = i / FPS
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(*DARK); ctx.paint()
    # A: map; exits by diving into the hospital photo
    if t < 4.5:
        dz = ein(seg(t, 3.9, 4.45))
        group(ctx, draw_A, t, 1 - seg(t, 4.2, 4.45), scale=1 + 3.0 * dz, cx=PHC[0], cy=PHC[1])
    # B: inside the hospital; exits with a whip pan
    if 4.1 <= t < 10.5:
        ip = eout(seg(t, 4.15, 4.75))
        wp = ein(seg(t, 10.0, 10.35))
        group(ctx, draw_B, t, seg(t, 4.15, 4.4), scale=lerp(1.3, 1.0, ip) * (1 + 0.03 * seg(t, 4.75, 10.0)), dx=W * 1.1 * wp, blur=160 * wp)
    # C: medicine stock; exits by pushing in
    if 10.1 <= t < 16.5:
        ip = eout(seg(t, 10.15, 10.55))
        zp = ein(seg(t, 16.0, 16.45))
        group(ctx, draw_C, t, 1 - seg(t, 16.2, 16.45), scale=(1 + 0.04 * seg(t, 10.5, 16.0)) * (1 + 1.2 * zp), dx=-W * 1.1 * (1 - ip), blur=-160 * (1 - ip) if ip < 1 else 0)
    # D: diabetes cards; gentle tilt follows the active card, then dolly out
    if 16.15 <= t < 24.3:
        ip = eout(seg(t, 16.2, 16.7))
        op = eio(seg(t, 23.7, 24.25))
        ty = 60 * (1 - eio(seg(t, 17.0, 19.0))) - 60 * eio(seg(t, 19.5, 21.5)) + 60 * op
        def drawD(c, tt): c.translate(0, ty); draw_D(c, tt)
        group(ctx, drawD, t, seg(t, 16.2, 16.45) * (1 - seg(t, 23.95, 24.3)), scale=lerp(0.86, 1.0, ip) * lerp(1.0, 0.7, op), cy=900)
    # E: map pull-out
    if t >= 23.75:
        group(ctx, draw_E, t, seg(t, 23.75, 24.15), scale=lerp(1.15, 1.0, eout(seg(t, 23.75, 24.6))))
    # transition flashes
    for t0 in (4.2, 10.15, 16.2, 23.95):
        fl = seg(t, t0 - 0.06, t0) * (1 - seg(t, t0, t0 + 0.35))
        if fl > 0:
            ctx.set_operator(cairo.OPERATOR_ADD); ctx.set_source_rgba(*OLIVE, 0.22 * fl); ctx.paint(); ctx.set_operator(cairo.OPERATOR_OVER)
    surf.flush()
    bloom(surf)
    corner_frame(ctx, 40, 40, W - 80, H - 80, 0.4 * seg(t, 0.2, 1.0) * (1 - seg(t, 26.2, 26.7)), L=50, lw=2)
    surf.flush()
    a = surf_array(surf)[..., :3].astype(np.float32)
    a *= VIG
    a += np.repeat(np.repeat(GRAIN[i % len(GRAIN)], 2, axis=0), 2, axis=1)
    a *= seg(t, 0.0, 0.25) * (1 - seg(t, 26.3, 26.78))
    out = np.clip(a, 0, 255).astype(np.uint8)
    return np.ascontiguousarray(out[..., ::-1]).tobytes()  # cairo BGRA -> RGB

if __name__ == "__main__":
    if sys.argv[1] == "stills":
        os.makedirs(f"{WORK}/stills", exist_ok=True)
        for ts in sys.argv[2:]:
            Image.frombytes("RGB", (W, H), render(int(round(float(ts) * FPS)))).save(f"{WORK}/stills/s_{float(ts):05.2f}.jpg", quality=88)
        print("stills ok")
    else:
        import subprocess
        from multiprocessing import Pool
        out = sys.argv[2]
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                               "-i", "-", "-c:v", "libx264", "-preset", "slow", "-b:v", "13.5M", "-maxrate", "18M", "-bufsize", "30M",
                               "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        with Pool(4) as pool:
            for k, fr in enumerate(pool.imap(render, range(N), chunksize=3)):
                ff.stdin.write(fr)
                if k % 90 == 0: print("frame", k, flush=True)
        ff.stdin.close(); ff.wait()
        print("done")
