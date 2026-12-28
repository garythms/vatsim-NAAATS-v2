#!/usr/bin/env python3
"""Builds static/sit-map.json for the situation display from a sector file (.sct): coastlines, FIR/OCA boundaries and fixes for the North Atlantic.
Usage: python3 scripts/make_sit_map.py path/to/pack.sct
Coordinates are rounded to 0.01 degree and consecutive segments are joined into polylines, so the file stays small."""
import json, re, sys, os

LAT0, LAT1, LON0, LON1 = 38.0, 74.0, -72.0, 4.0
rx = re.compile(r'([NS])(\d+)\.(\d+)\.(\d+(?:\.\d+)?)\s+([EW])(\d+)\.(\d+)\.(\d+(?:\.\d+)?)')

def ll(m):
    la = (int(m[1]) + int(m[2]) / 60 + float(m[3]) / 3600) * (1 if m[0] == "N" else -1)
    lo = (int(m[5]) + int(m[6]) / 60 + float(m[7]) / 3600) * (1 if m[4] == "E" else -1)
    return round(la, 2), round(lo, 2)

def inside(p): return LAT0 <= p[0] <= LAT1 and LON0 <= p[1] <= LON1

def chain(segs):
    """Join segments that start where the last one ended."""
    lines, cur = [], None
    for a, b in segs:
        if cur and cur[-1] == a: cur.append(b)
        else:
            if cur and len(cur) > 1: lines.append(cur)
            cur = [a, b]
    if cur and len(cur) > 1: lines.append(cur)
    return lines

def reference_line(ln):
    """The sector file also holds grid lines and a few long straight reference lines: not part of the map."""
    la = [p[0] for p in ln]; lo = [p[1] for p in ln]
    span = max(max(la) - min(la), max(lo) - min(lo))
    if span > 3 and len(ln) <= 4: return True                              # a long straight line
    if span > 3 and (max(la) - min(la) < 0.001 or max(lo) - min(lo) < 0.001): return True   # exactly along a parallel or meridian
    return False

def fir_id(group):
    """Which neighbour a boundary group belongs to (the ids the display's neighbour list uses)."""
    g = group.lower()
    first = group.split()[0].upper() if group.split() else ""
    if "montreal" in g: return "CZUL"
    if first == "KZNY": return "KZWY"
    if first == "EGGS": return "EGGX"
    if first == "CZQX" and ("oceanic" in g or "nyta" in g): return "CZQO"      # the oceanic part of the Gander area
    return first

def is_effective(group):
    """Areas we actually work or are delegated (oceanic areas and the delegated blocks), as opposed to the nominal domestic FIRs."""
    g = group.lower()
    return any(w in g for w in ("oca", "oceanic", "nyta", "sota", "nota", "bota"))

def main(path):
    sec = None
    geo_name = ""
    geo, fir, fixes = [], {}, {}
    arc_name = ""
    for l in open(path, encoding="latin-1"):
        l = l.rstrip("\n")
        if l.startswith("["): sec = l.strip(); continue
        if l.startswith(";") or not l.strip(): continue
        if sec == "[GEO]" and not l.startswith((" ", "\t")): geo_name = l.split("  ")[0].strip()      # a new named group of lines
        if sec == "[ARTCC HIGH]" and not l.startswith((" ", "\t")): arc_name = l.split("  ")[0].strip()
        if sec in ("[GEO]", "[ARTCC HIGH]"):
            if sec == "[GEO]" and "coastline" not in geo_name.lower(): continue                         # only coastlines: not grids, tracks or routes
            m = rx.findall(l)
            if len(m) >= 2:
                a, b = ll(m[0]), ll(m[1])
                if a != b and inside(a) and inside(b):
                    if sec == "[GEO]": geo.append((a, b))
                    else: fir.setdefault((fir_id(arc_name), is_effective(arc_name)), []).append((a, b))
        elif sec == "[FIXES]":
            p = l.split()
            if len(p) == 3:
                m = rx.findall(p[1] + " " + p[2])
                if m and inside(ll(m[0])): fixes[p[0]] = ll(m[0])
    out = {"coast": [[[p[0], p[1]] for p in ln] for ln in chain(geo) if not reference_line(ln)], "fir": [[[p[0], p[1]] for p in ln] for i in sorted(fir) for ln in chain(fir[i])], "firId": [i[0] for i in sorted(fir) for ln in chain(fir[i])], "firEff": [1 if i[1] else 0 for i in sorted(fir) for ln in chain(fir[i])],
           "fixes": {n: [v[0], v[1]] for n, v in fixes.items() if (re.fullmatch(r"[A-Z]{5}", n) or re.fullmatch(r"\d{4}N", n)) and v[0] * 2 == int(v[0] * 2) and v[1] * 2 == int(v[1] * 2)}}   # NAT-style points only (whole and half degrees)
    dst = os.path.join(os.path.dirname(__file__), "..", "static", "sit-map.json")
    with open(dst, "w") as f: json.dump(out, f, separators=(",", ":"))
    print(len(out["coast"]), "coast lines,", len(out["fir"]), "boundary lines (" + ",".join(sorted(set(i[0] for i in fir))) + "),", len(out["fixes"]), "fixes,", os.path.getsize(dst) // 1024, "KB")

if __name__ == "__main__": main(sys.argv[1])
