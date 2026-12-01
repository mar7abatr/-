p = 'storybook.py'; s = open(p).read()
def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, (a[:60], s.count(a)); s = s.replace(a, b)
rep("""(max(kx) + 24 + hem * 0.3, ky + 12 + hem), (min(kx) - 24 - hem * 0.3, ky + 14 + hem),""",
    """(max(kx) + 36 + hem * 0.3, ky + 10 + hem), ((max(kx) + min(kx)) / 2, ky + 18 + hem), (min(kx) - 36 - hem * 0.3, ky + 12 + hem),""")
rep("""    ctx.save(); ctx.translate(*hc); ctx.rotate(P["lean"] * 0.35)""",
    """    ctx.save(); ctx.translate(*hc); ctx.rotate(P["lean"] * 0.35); ctx.scale(1.22, 1.22)""")
open(p, 'w').write(s); print('patched')
