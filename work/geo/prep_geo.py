import json, pickle, math, os
from shapely.geometry import shape, LineString, Polygon, box
from shapely.ops import unary_union, transform

D = os.path.dirname(os.path.abspath(__file__))
LAT0, LON0 = 31.42, 34.38
KX = math.cos(math.radians(LAT0)) * 111.32
KY = 110.57


def P(lon, lat):
    return ((lon - LON0) * KX, -(lat - LAT0) * KY)


def proj(g):
    return transform(lambda x, y, z=None: P(x, y), g)


def rings(g):
    polys = [g] if isinstance(g, Polygon) else list(getattr(g, "geoms", []))
    return [[list(p.exterior.coords)] + [list(r.coords) for r in p.interiors] for p in polys if not p.is_empty]


REG = box(27.0, 26.0, 42.0, 37.0)
countries = {}
for f in json.load(open(f"{D}/ne_countries.geojson"))["features"]:
    nm = f["properties"].get("ADMIN")
    if nm in ("Israel", "Egypt", "Jordan", "Palestine", "Lebanon", "Syria", "Saudi Arabia", "Cyprus"):
        g = shape(f["geometry"]).intersection(REG)
        if not g.is_empty:
            countries[nm] = g

gov = {}
for f in json.load(open(f"{D}/pse_adm2.geojson"))["features"]:
    g = shape(f["geometry"])
    if g.centroid.x < 34.6:
        gov[f["properties"]["shapeName"]] = g
print("gaza governorates:", list(gov))
strip = unary_union(list(gov.values())).buffer(0.0003).buffer(-0.0003)
land = unary_union(list(countries.values())).difference(strip.buffer(0.002))

data = {"land": rings(proj(land).simplify(0.25)), "borders": [], "strip": rings(proj(strip).simplify(0.015)),
        "gov": [], "roads": [], "govnames": {}}
near = strip.buffer(0.03)
for nm, g in countries.items():
    if nm == "Palestine":
        g = g.difference(near)
    lines = g.boundary.difference(near)
    for ln in getattr(lines, "geoms", [lines]):
        if ln.is_empty or ln.length == 0:
            continue
        c = list(proj(ln).simplify(0.25).coords)
        if len(c) > 1:
            data["borders"].append(c)
for nm, g in gov.items():
    for r in rings(proj(g).simplify(0.02)):
        data["gov"].append(r[0])
    data["govnames"][nm] = list(proj(g).representative_point().coords)[0]
    if "Gaza" == nm or nm.startswith("Gaza"):
        data["gaza_gov"] = rings(proj(g).simplify(0.015))

for e in json.load(open(f"{D}/roads.json"))["elements"]:
    if "geometry" not in e:
        continue
    pts = [P(p["lon"], p["lat"]) for p in e["geometry"]]
    if len(pts) >= 2:
        data["roads"].append((e["tags"].get("highway"), list(LineString(pts).simplify(0.01).coords)))

print("strip bounds km", [round(v, 2) for v in proj(strip).bounds])
data["hosp"] = {"wafa": P(34.4528214, 31.5134844)}
print("wafa", data["hosp"]["wafa"], "govs", {k: [round(a, 1) for a in v] for k, v in data["govnames"].items()})
pickle.dump(data, open(f"{D}/map.pkl", "wb"))
print("roads", len(data["roads"]))
