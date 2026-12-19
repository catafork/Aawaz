"""
Build Aawaz's bundled Nepal administrative dataset.

Sources (both open, public):
  1. Administrative hierarchy + ward counts + Nepali names:
     https://github.com/bibekoli/local-levels-of-nepal-dataset
     (7 provinces, 77 districts, 753 local levels, 6,743 wards)
  2. Municipality boundary polygons (OCHA COD-AB, admin level 3):
     https://data.humdata.org/dataset/cod-ab-npl  (npl_admin3.geojson)

Outputs (committed to the repo so the app never needs network at build/run time):
  src/data/nepal-admin.json  — provinces, districts, municipalities (+ centroid, ward count)
  src/data/nepal-geo.json    — simplified municipality polygons for GPS -> jurisdiction lookup

Run:  python backend/scripts/build-nepal-data.py [cache_dir]
Requires: shapely  (pip install shapely)
"""
import json
import os
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "src", "data")
CACHE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.environ.get("TEMP", "/tmp"), "aawaz-nepal-data")
os.makedirs(CACHE, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

SOURCES = {
    "bib_provinces.json": "https://raw.githubusercontent.com/bibekoli/local-levels-of-nepal-dataset/HEAD/provinces.json",
    "bib_districts.json": "https://raw.githubusercontent.com/bibekoli/local-levels-of-nepal-dataset/HEAD/districts.json",
    "bib_local_levels.json": "https://raw.githubusercontent.com/bibekoli/local-levels-of-nepal-dataset/HEAD/local_levels.json",
    "bib_local_level_type.json": "https://raw.githubusercontent.com/bibekoli/local-levels-of-nepal-dataset/HEAD/local_level_type.json",
    "hdx_admin3.geojson": "https://raw.githubusercontent.com/itsmanish/nepal-geojson-placeholder",  # replaced below
}
SOURCES["hdx_admin3.geojson"] = None  # extracted from HDX zip

HDX_ZIP = "https://data.humdata.org/dataset/07db728a-4f0f-4e98-8eb0-8fa9df61f01c/resource/76bd9ab3-f4b2-462c-8ed5-34de0e0204cd/download/npl_admin_boundaries.geojson.zip"

# Spelling corrections for the hierarchy dataset (official/common English spellings).
DISTRICT_NAME_FIX = {
    "Pachthar": "Panchthar",
    "Nawalparari East": "Nawalparasi East",
}
# HDX district name -> hierarchy dataset district name
HDX_DISTRICT_ALIAS = {
    "Panchthar": "Pachthar",
    "Dhanusa": "Dhanusha",
    "Chitawan": "Chitwan",
    "Nawalparasi East": "Nawalparari East",
}
# HDX adm3_pcode -> hierarchy local level name (genuine spelling variants + exclaves)
HDX_PCODE_ALIAS = {
    "NPL.001.012.006": "Diprung",              # Diprung Chuichumma
    "NPL.003.004.009": "Balefi",               # Balephi
    "NPL.003.004.012": "Lisangkhu",            # Lisankhu Pakhar
    "NPL.003.009.013": "Shivapuri",            # exclave, merged with main polygon
    "NPL.004.003.001": "Manang Ingshyang",     # Ngisyang
    "NPL.004.011.008": "Binayee",              # Binayi Tribeni
    "NPL.005.001.003": "Rainadevi",            # Rainadevi Chhahara
    "NPL.005.003.017": "Lumbini Sanskritik",   # exclave, merged with main polygon
    "NPL.005.006.010": "Ruru",                 # Ruruchhetra
    "NPL.005.007.003": "Bhume",                # Bhoome
    "NPL.005.009.009": "Ayirabat",             # Aairawati
    "NPL.006.002.001": "Bangad",               # Banagad Kupinde
    "NPL.006.004.002": "Bheri",                # Bheri Malika
    "NPL.007.003.007": "Bannigadhi",           # Bannigadhi Jayagadh
    "NPL.007.004.009": "Bogtan Foodsil",       # Bogatan Phudsil
}
# HDX features that are protected areas (national parks / reserves), not local levels.
HDX_PROTECTED_AREA_PCODES = {
    "NPL.001.006.013", "NPL.001.014.009", "NPL.002.001.019", "NPL.002.007.017",
    "NPL.002.008.015", "NPL.002.008.016", "NPL.003.009.014", "NPL.003.012.011",
    "NPL.003.012.012", "NPL.003.013.008", "NPL.004.008.011", "NPL.004.009.007",
    "NPL.004.011.009", "NPL.005.007.004", "NPL.005.012.009", "NPL.007.001.013",
    "NPL.007.002.010", "NPL.007.003.011", "NPL.007.004.010", "NPL.007.006.010",
}

TYPE_KEYS = {
    "Metropolitan City": "metropolitan",
    "Sub-Metropolitan City": "sub_metropolitan",
    "Municipality": "municipality",
    "Rural Municipality": "rural_municipality",
}


def download(url, dest):
    if not os.path.exists(dest):
        print("downloading", url)
        req = urllib.request.Request(url, headers={"User-Agent": "aawaz-data-builder"})
        with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
            f.write(r.read())
    return dest


def norm(s):
    s = s.lower()
    s = re.sub(r"\(.*?\)", " ", s).replace(".", " ")
    for w in ["sub metropolitan city", "sub-metropolitan city", "sub metropolitan", "metropolitan city",
              "metropolitan", "municipality", "nagar palika", "nagarpalika", "rural", "gaunpalika",
              "gaun palika", "city", "np", "rm"]:
        s = re.sub(r"\b" + re.escape(w) + r"\b", " ", s)
    return re.sub(r"[^a-z]", "", s)


def main():
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union

    for name, url in SOURCES.items():
        if url:
            download(url, os.path.join(CACHE, name))
    zpath = os.path.join(CACHE, "hdx.zip")
    gpath = os.path.join(CACHE, "hdx_admin3.geojson")
    if not os.path.exists(gpath):
        download(HDX_ZIP, zpath)
        with zipfile.ZipFile(zpath) as z:
            with z.open("npl_admin3.geojson") as src, open(gpath, "wb") as dst:
                dst.write(src.read())

    load = lambda n: json.load(open(os.path.join(CACHE, n), encoding="utf-8"))
    bib_provinces = load("bib_provinces.json")
    bib_districts = load("bib_districts.json")
    bib_ll = load("bib_local_levels.json")
    bib_types = load("bib_local_level_type.json")
    hdx = json.load(open(gpath, encoding="utf-8"))

    type_by_id = {t["local_level_type_id"]: t["name"] for t in bib_types}
    districts_by_name = {d["name"]: d for d in bib_districts}
    districts_by_id = {d["district_id"]: d for d in bib_districts}
    ll_by_id = {l["municipality_id"]: l for l in bib_ll}
    ll_by_district = defaultdict(list)
    for l in bib_ll:
        ll_by_district[l["district_id"]].append(l)

    # ------------------------------------------------------------------ match HDX -> local levels
    used = defaultdict(set)
    hdx_to_bib = {}
    skipped = []
    for f in hdx["features"]:
        p = f["properties"]
        pcode = p["adm3_pcode"]
        hdx_district = p["adm2_name"]
        bib_district_name = HDX_DISTRICT_ALIAS.get(hdx_district, hdx_district)
        if pcode in HDX_PROTECTED_AREA_PCODES:
            skipped.append((pcode, p["adm3_name"], "protected-area"))
            continue
        if pcode in HDX_PCODE_ALIAS:
            target_name = HDX_PCODE_ALIAS[pcode]
            did = districts_by_name[bib_district_name]["district_id"]
            cand = [l for l in ll_by_district[did] if l["name"] == target_name]
            assert len(cand) == 1, (pcode, target_name)
            hdx_to_bib[pcode] = cand[0]["municipality_id"]
            used[did].add(cand[0]["municipality_id"])
            continue
        if bib_district_name not in districts_by_name:
            skipped.append((pcode, f"{hdx_district} / {p['adm3_name']}", "unknown-district"))
            continue
        did = districts_by_name[bib_district_name]["district_id"]
        cands = [l for l in ll_by_district[did] if l["municipality_id"] not in used[did]]
        nn = norm(p["adm3_name"])
        scored = sorted(((SequenceMatcher(None, nn, norm(l["name"])).ratio(), l) for l in cands),
                        key=lambda x: -x[0])
        if scored and scored[0][0] >= 0.8:
            l = scored[0][1]
            hdx_to_bib[pcode] = l["municipality_id"]
            used[did].add(l["municipality_id"])
        else:
            skipped.append((pcode, f"{hdx_district} / {p['adm3_name']}", "no-match"))

    print(f"matched HDX features: {len(hdx_to_bib)} / {len(hdx['features'])}  (biology local levels: {len(bib_ll)})")
    print("skipped:", len(skipped), "->", ", ".join(f"{s[1]} [{s[2]}]" for s in skipped))
    uncovered = [l["municipality_id"] for l in bib_ll if l["municipality_id"] not in set(hdx_to_bib.values())]
    assert not uncovered, f"uncovered local levels: {uncovered}"
    assert not [s for s in skipped if s[2] != "protected-area"], "unexpected skipped HDX features"

    # ------------------------------------------------------------------ polygons per municipality
    geoms = defaultdict(list)
    hdx_name_by_ll = {}
    hdx_area_by_ll = defaultdict(float)
    for f in hdx["features"]:
        p = f["properties"]
        llid = hdx_to_bib.get(p["adm3_pcode"])
        if llid is None:
            continue
        geoms[llid].append(shape(f["geometry"]))
        hdx_area_by_ll[llid] += float(p.get("area_sqkm") or 0)
        if llid not in hdx_name_by_ll or (p.get("area_sqkm") or 0) > 0:
            # keep the name of the largest contributing feature
            if llid not in hdx_name_by_ll:
                hdx_name_by_ll[llid] = p["adm3_name"]
            elif p.get("area_sqkm") and hdx_area_by_ll[llid] == float(p["area_sqkm"]):
                hdx_name_by_ll[llid] = p["adm3_name"]

    TOLERANCE = 0.0015
    ROUND = 4
    geo_entries = []
    centroids = {}
    for llid, parts in geoms.items():
        geom = unary_union(parts)
        c = geom.representative_point()
        centroids[llid] = (round(c.y, 5), round(c.x, 5))
        simplified = geom.simplify(TOLERANCE, preserve_topology=True)
        if simplified.is_empty:
            simplified = geom
        polys = []
        for poly in (simplified.geoms if simplified.geom_type == "MultiPolygon" else [simplified]):
            ring = [[round(x, ROUND), round(y, ROUND)] for x, y in poly.exterior.coords]
            # de-duplicate consecutive identical points after rounding
            cleaned = [ring[0]]
            for pt in ring[1:]:
                if pt != cleaned[-1]:
                    cleaned.append(pt)
            if len(cleaned) >= 4:
                polys.append(cleaned)
        if not polys:
            polys = [[[round(x, 4), round(y, 4)] for x, y in
                      (max(parts, key=lambda g: g.area).geoms[0] if max(parts, key=lambda g: g.area).geom_type == "MultiPolygon" else max(parts, key=lambda g: g.area)).exterior.coords]]
        xs = [pt[0] for ring in polys for pt in ring]
        ys = [pt[1] for ring in polys for pt in ring]
        geo_entries.append({
            "id": llid,
            "bbox": [min(xs), min(ys), max(xs), max(ys)],
            "polys": polys,
        })

    geo_entries.sort(key=lambda g: g["id"])
    geo_out = {
        "source": "OCHA COD-AB Nepal admin level 3 (HDX cod-ab-npl), simplified tolerance 0.0015 deg",
        "precision": ROUND,
        "municipalities": geo_entries,
    }
    geo_path = os.path.join(OUT_DIR, "nepal-geo.json")
    with open(geo_path, "w", encoding="utf-8") as f:
        json.dump(geo_out, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", geo_path, round(os.path.getsize(geo_path) / 1024 / 1024, 2), "MB")

    # ------------------------------------------------------------------ hierarchy
    provinces_out = [{
        "id": p["province_id"],
        "name": p["name"].replace("Pradesh", "Province") if p["name"].endswith("Pradesh") else p["name"],
        "nameNe": p["nepali_name"],
    } for p in bib_provinces]
    # Keep proper names: Koshi Province, Madhesh Province, Bagmati Province, Gandaki Province,
    # Lumbini Province, Karnali Province, Sudurpashchim Province
    for p in provinces_out:
        p["name"] = p["name"].replace("Pradesh", "Province").strip()

    districts_out = []
    for d in bib_districts:
        districts_out.append({
            "id": d["district_id"],
            "provinceId": d["province_id"],
            "name": DISTRICT_NAME_FIX.get(d["name"], d["name"]),
            "nameNe": d["nepali_name"],
        })
    districts_out.sort(key=lambda d: (d["provinceId"], d["id"]))

    municipalities_out = []
    for l in bib_ll:
        llid = l["municipality_id"]
        lat, lng = centroids[llid]
        d = districts_by_id[l["district_id"]]
        municipalities_out.append({
            "id": llid,
            "districtId": l["district_id"],
            "provinceId": d["province_id"],
            "name": hdx_name_by_ll[llid],
            "nameNe": l["nepali_name"],
            "type": TYPE_KEYS[type_by_id[l["local_level_type_id"]]],
            "wardCount": l["ward_count"],
            "lat": lat,
            "lng": lng,
        })
    municipalities_out.sort(key=lambda m: (m["districtId"], m["id"]))

    admin_out = {
        "source": "Hierarchy: bibekoli/local-levels-of-nepal-dataset; names/geometry: OCHA COD-AB Nepal (HDX)",
        "provinces": provinces_out,
        "districts": districts_out,
        "municipalities": municipalities_out,
    }
    admin_path = os.path.join(OUT_DIR, "nepal-admin.json")
    with open(admin_path, "w", encoding="utf-8") as f:
        json.dump(admin_out, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", admin_path, round(os.path.getsize(admin_path) / 1024, 1), "KB")

    # sanity summary
    print("provinces:", len(provinces_out), "districts:", len(districts_out),
          "municipalities:", len(municipalities_out),
          "wards:", sum(m["wardCount"] for m in municipalities_out))
    by_type = defaultdict(int)
    for m in municipalities_out:
        by_type[m["type"]] += 1
    print("types:", dict(by_type))


if __name__ == "__main__":
    main()
