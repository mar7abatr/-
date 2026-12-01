p = 'storybook.py'; s = open(p).read()
def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, (a[:60], s.count(a)); s = s.replace(a, b)
# 1 shadows rendered as one flat group
rep("""        ctx.save(); ctx.translate(150, 1300); ctx.scale(1.5, 1.5)
        SIL[0] = shcol; teller(ctx, 0, 0, 1.0, t, kind); SIL[0] = None
        ctx.restore()""", """        ctx.push_group(); ctx.save(); ctx.translate(150, 1300); ctx.scale(1.5, 1.5)
        SIL[0] = shcol[:3] + (1,); teller(ctx, 0, 0, 1.0, t, kind); SIL[0] = None
        ctx.restore(); ctx.pop_group_to_source(); ctx.paint_with_alpha(shcol[3])""")
rep("""        col = (0.26, 0.15, 0.08, 0.38 * min(1, shadow_grow * 4))
        sit_sil(ctx, 600, 1265, sc, eio(shadow_grow), col)
        sit_sil(ctx, 720, 1265, sc * 0.93, eio(shadow_grow), col)""", """        col = (0.26, 0.15, 0.08, 1)
        ctx.push_group()
        sit_sil(ctx, 600, 1265, sc, eio(shadow_grow), col)
        sit_sil(ctx, 720, 1265, sc * 0.93, eio(shadow_grow), col)
        ctx.pop_group_to_source(); ctx.paint_with_alpha(0.38 * min(1, shadow_grow * 4))""")
# 2 soft rising smoke
rep("""def smoke_thread(ctx, x, y, t, seed, h=520, a=0.35, col=(0.45, 0.43, 0.42)):
    for k in range(2):
        pts = []
        for i in range(24):
            u = i / 23
            pts.append((x + math.sin(u * 5 + t * 0.9 + seed + k) * 30 * u + u * 120 + k * 18, y - u * h))
        ctx.save()
        path(ctx, pts, False); ctx.set_source_rgba(*col, a * (1 - k * 0.4)); ctx.set_line_width(8 + 10 * k); ctx.stroke()
        ctx.restore()""", """def smoke_thread(ctx, x, y, t, seed, h=520, a=0.35, col=(0.45, 0.43, 0.42)):
    for i in range(14):
        u = (i / 14 + t * 0.07 + rnd(seed, 3)) % 1.0
        px = x + u * 150 + math.sin(u * 5 + t * 0.8 + seed) * 28 * u
        wash(ctx, px, y - u * h, 12 + 70 * u, (12 + 70 * u) * 0.8, col, a * 1.6 * math.sin(PI * u) ** 0.7)""")
# 3 lighter, lower foreground
rep("""        shape(ctx, [(bx - 70, 900), (bx - 40, 800 - 50 * rnd(i, 52)), (bx + 30, 790), (bx + 80, 900)], lerpc((0.40, 0.33, 0.26), (0.30, 0.20, 0.16), sunset),
              curve=True, lw=3, seed=i + 500)
        for k in range(4):
            stroke(ctx, [(bx + 90 + k * 8, 860), (bx + 80 + k * 14 + 8 * math.sin(t * 2 + k), 790 - 20 * rnd(i, k))], 3, col=(0.48, 0.42, 0.25), a=0.9, seed=k)
    shape(ctx, [(x0, 860), (x1, 860), (x1, 3000), (x0, 3000)], lerpc((0.40, 0.33, 0.26), (0.30, 0.20, 0.16), sunset), lw=0, seed=501)""",
"""        if rnd(i, 53) < 0.55:
            sz = 0.5 + 0.6 * rnd(i, 54)
            shape(ctx, [(bx - 70 * sz, 1010), (bx - 40 * sz, 1010 - 90 * sz), (bx + 30 * sz, 1010 - 100 * sz), (bx + 80 * sz, 1010)],
                  lerpc((0.52, 0.45, 0.36), (0.42, 0.30, 0.24), sunset), curve=True, lw=3, seed=i + 500)
        for k in range(4):
            stroke(ctx, [(bx + 90 + k * 8, 1010), (bx + 80 + k * 14 + 8 * math.sin(t * 2 + k), 940 - 20 * rnd(i, k))], 3, col=(0.48, 0.42, 0.25), a=0.9, seed=k)""")
# 4 bigger runners
rep("""    z = lerp(1.25, 0.42, po)
    camx = mx + 60 - 30 * po + 10 * math.sin(t * 1.1)
    camy = lerp(385, 300, po)""", """    z = lerp(1.7, 0.45, po)
    camx = mx + 40 - 20 * po + 10 * math.sin(t * 1.1)
    camy = lerp(372, 260, po)""")
rep("""    camx = lerp(600, 1350, p) + 40 * q
    camy = lerp(330, -560, q)
    road_world(ctx, t, camx, camy, 1.0,""", """    camx = lerp(600, 1350, p) + 40 * q
    camy = lerp(380, -520, q)
    road_world(ctx, t, camx, camy, 1.15,""")
rep("""        cy = lerp(420, 360, pi_)""", """        cy = lerp(370, 330, pi_)""")
# 5 robe ends at the knee, trousers below
rep("""    def leg(k, a, col):
        tube(ctx, [k, a], 15, col, lw=2.5, seed=3)""", """    def leg(k, a, col):
        tube(ctx, [P["hip"], k, a], 17, col, lw=2.5, seed=3)""")
rep("""    leg(k2, a2, mulc(skin, 0.8))""", """    trou = mulc((0.40, 0.37, 0.34), dim)
    leg(k2, a2, mulc(trou, 0.8))""")
rep("""    leg(k1, a1, skin)
    hc =""", """    hc =""")
rep("""(max(kx) + 26 + hem * 0.3, ky + 30 + hem), (min(kx) - 28 - hem * 0.3, ky + 32 + hem),""",
    """(max(kx) + 24 + hem * 0.3, ky + 12 + hem), (min(kx) - 24 - hem * 0.3, ky + 14 + hem),""")
rep("""    shape(ctx, body, robe, curve=True, seed=8)""", """    leg(k1, a1, trou)
    shape(ctx, body, robe, curve=True, seed=8)""")
open(p, 'w').write(s); print('patched')
