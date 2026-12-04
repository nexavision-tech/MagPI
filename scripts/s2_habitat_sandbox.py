#!/usr/bin/env python
"""Sentinel-2 habitat sandbox (Applied Science v0.1, Track 1B, Dec 4 2026).

Two cloud-light Sentinel-2 L2A scenes per AOI (one dry-season, one wet-season, 2026 only) from Element 84 Earth
Search, read as windowed COGs straight from the public bucket (no full-tile downloads), then NDVI / NDWI / MNDWI and
an open-water fraction. Remote sensing only: no health data is joined here and nothing here claims a cause.

Honesty checks baked in:
  * every value traces to a STAC item id + asset href (README.md + summary.csv)
  * scale/offset/nodata come from each asset's STAC raster:bands, never hardcoded
  * cloud/shadow/nodata pixels are NaN ("not seen"), never counted as dry or wet
  * known-water points (Tampa Bay) must read MNDWI > 0, and MNDWI water is compared against ESA's own SCL water class
  * a network byte counter aborts the run past --max-mb (default 300, the approved budget)

Outputs (Claudia only, never nexa-tpa): /mnt/data8tb/science/s2_sandbox/
    summary.csv, README.md, <aoi>/<season>_<item>.png (quicklook), <aoi>/<season>_<item>_water.tif (0/1, 255 = unseen)

    /mnt/data8tb/miniconda3/envs/magpi-env/bin/python scripts/s2_habitat_sandbox.py --dry-run   # pick scenes only
    /mnt/data8tb/miniconda3/envs/magpi-env/bin/python scripts/s2_habitat_sandbox.py             # read + compute
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

try:  # magpi-env's GDAL can't find proj.db on its own; point it at pyproj's copy
    import pyproj
    os.environ.setdefault("PROJ_DATA", pyproj.datadir.get_data_dir())
    os.environ.setdefault("PROJ_LIB", pyproj.datadir.get_data_dir())
except Exception:
    pass

# Public bucket, range reads only
for k, v in {"AWS_NO_SIGN_REQUEST": "YES", "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
             "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
             "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2"}.items():
    os.environ.setdefault(k, v)

import rasterio  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402
from rasterio.features import geometry_mask  # noqa: E402
from rasterio.transform import from_bounds as transform_from_bounds  # noqa: E402
from rasterio.warp import transform as warp_xy, transform_bounds, transform_geom  # noqa: E402
from rasterio.windows import from_bounds as window_from_bounds  # noqa: E402

from magpi import indices as ix  # noqa: E402

if getattr(ix, "__name__", "") != "magpi.indices":  # magpi's catch-all __getattr__ returns a silent mock otherwise
    raise SystemExit("magpi.indices did not import (got a legacy mock); check magpi/__init__.py")

STAC = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-c1-l2a"
OUT = Path("/mnt/data8tb/science/s2_sandbox")
GEOB_ADM1 = "/mnt/data8tb/map_data/geoBoundariesCGAZ_ADM1.geojson"

AOIS = {
    "tampa": {
        "name": "Tampa / Hillsborough (bbox)",
        "bbox": [-82.65, 27.55, -82.05, 28.17],
        "windows": [("dry", "2026-03-01/2026-05-15"), ("wet", "2026-08-01/2026-10-15")],
        "max_cloud": 20,
        # open water by any map; a 3x3 median must read MNDWI > 0 when the pixel is clear
        "known_water": [("Hillsborough Bay", -82.45, 27.86), ("Tampa Bay (mid)", -82.55, 27.70)],
    },
    "bangkok": {
        "name": "Bangkok (geoBoundaries CGAZ ADM1 'Bangkok')",
        "bbox": None,  # filled from the boundary
        "windows": [("dry", "2026-01-15/2026-04-15"), ("wet", "2026-08-01/2026-10-31")],
        "max_cloud": 40,  # monsoon season rarely gives < 20%
        "known_water": [],  # Chao Phraya is ~250-400 m wide: too narrow for a fair 20 m point test; SCL check only
    },
}


def net_rx_bytes():
    """System-wide received bytes (approximate budget guard; includes anything else Claudia is downloading)."""
    tot = 0
    with open("/proc/net/dev") as f:
        for line in f.readlines()[2:]:
            name, data = line.split(":", 1)
            if name.strip() != "lo":
                tot += int(data.split()[0])
    return tot


def load_bangkok():
    import geopandas as gpd
    g = gpd.read_file(GEOB_ADM1, bbox=(100.3, 13.4, 101.0, 14.0))
    g = g[(g.shapeGroup == "THA") & (g.shapeName == "Bangkok")]
    if len(g) != 1:
        raise RuntimeError(f"expected 1 Bangkok polygon in {GEOB_ADM1}, got {len(g)}")
    geom = g.geometry.iloc[0]
    return [float(v) for v in geom.bounds], geom.__geo_interface__


def overlap_frac(item_bbox, aoi_bbox):
    ix0, iy0 = max(item_bbox[0], aoi_bbox[0]), max(item_bbox[1], aoi_bbox[1])
    ix1, iy1 = min(item_bbox[2], aoi_bbox[2]), min(item_bbox[3], aoi_bbox[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    return (ix1 - ix0) * (iy1 - iy0) / ((aoi_bbox[2] - aoi_bbox[0]) * (aoi_bbox[3] - aoi_bbox[1]))


def pick_item(client, aoi_bbox, window, max_cloud):
    """Least-cloudy item with the best AOI coverage. item.bbox is the tile footprint's bbox, so coverage is a
    ceiling; the clear-pixel fraction measured later is the real number."""
    s = client.search(collections=[COLLECTION], bbox=aoi_bbox, datetime=window,
                      query={"eo:cloud_cover": {"lt": max_cloud}}, max_items=200)
    items = list(s.items())
    if not items:
        return None, 0
    items.sort(key=lambda it: (-round(overlap_frac(it.bbox, aoi_bbox), 1), it.properties.get("eo:cloud_cover", 100)))
    return items[0], len(items)


def band_meta(item, key):
    a = item.assets[key]
    rb = (a.extra_fields.get("raster:bands") or [{}])[0]
    return a.href, rb.get("scale", 1.0), rb.get("offset", 0.0), rb.get("nodata", 0)


def read_scene(item, aoi_bbox, res, geom_ll):
    href_scl = band_meta(item, "scl")[0]
    with rasterio.open(href_scl) as ds:
        crs = ds.crs
        b = transform_bounds("EPSG:4326", crs, *aoi_bbox, densify_pts=21)
        db = ds.bounds
        b = (max(b[0], db.left), max(b[1], db.bottom), min(b[2], db.right), min(b[3], db.top))
        ox, oy = ds.transform.c, ds.transform.f  # snap to the tile's own grid so 10 m and 20 m bands align
        x0 = ox + np.floor((b[0] - ox) / res) * res
        x1 = ox + np.ceil((b[2] - ox) / res) * res
        y1 = oy - np.floor((oy - b[3]) / res) * res
        y0 = oy - np.ceil((oy - b[1]) / res) * res
    W, H = int(round((x1 - x0) / res)), int(round((y1 - y0) / res))
    bounds = (x0, y0, x1, y1)

    def rd(key, resampling):
        href = band_meta(item, key)[0]
        with rasterio.open(href) as ds:
            win = window_from_bounds(*bounds, transform=ds.transform)
            return ds.read(1, window=win, out_shape=(H, W), resampling=resampling)

    bands = {}
    for key in ("green", "red", "nir", "swir16"):
        _, scale, offset, nodata = band_meta(item, key)
        bands[key] = ix.to_reflectance(rd(key, Resampling.average), scale=scale, offset=offset, nodata=nodata)
    scl = rd("scl", Resampling.nearest)

    transform = transform_from_bounds(*bounds, W, H)
    if geom_ll is not None:
        g = transform_geom("EPSG:4326", crs, geom_ll)
        inaoi = geometry_mask([g], out_shape=(H, W), transform=transform, invert=True)
    else:
        inaoi = np.ones((H, W), bool)
    return bands, scl, inaoi, crs, transform


def pct(a, q):
    a = a[np.isfinite(a)]
    return float(np.percentile(a, q)) if a.size else None


def mean(a):
    a = a[np.isfinite(a)]
    return float(a.mean()) if a.size else None


def compute(bands, scl, inaoi, res):
    clear = ix.scl_clear(scl) & inaoi & np.isfinite(bands["green"])
    nd = np.where(clear, ix.ndvi(bands["nir"], bands["red"]), np.nan)
    nw = np.where(clear, ix.ndwi(bands["green"], bands["nir"]), np.nan)
    mw = np.where(clear, ix.mndwi(bands["green"], bands["swir16"]), np.nan)
    water = ix.threshold(mw, 0.0)
    n_aoi = int(inaoi.sum())
    n_clear = int(clear.sum())
    px_km2 = res * res / 1e6
    scl_w = (scl == ix.SCL_WATER) & clear
    mw_w = water == 1
    st = {
        "aoi_km2": round(n_aoi * px_km2, 1),
        "clear_frac": round(n_clear / n_aoi, 4) if n_aoi else None,
        "ndvi_mean": mean(nd), "ndvi_p10": pct(nd, 10), "ndvi_p50": pct(nd, 50), "ndvi_p90": pct(nd, 90),
        "ndwi_mean": mean(nw), "mndwi_mean": mean(mw),
        "water_frac_of_clear": round(float(mw_w.sum()) / n_clear, 4) if n_clear else None,
        "water_km2_seen": round(float(mw_w.sum()) * px_km2, 2),
        "scl_water_frac_of_clear": round(float(scl_w.sum()) / n_clear, 4) if n_clear else None,
        # agreement with ESA's own classifier: how much SCL water we call water, and how much of our water SCL agrees with
        "scl_water_called_water": round(float((scl_w & mw_w).sum()) / scl_w.sum(), 4) if scl_w.sum() else None,
        "our_water_scl_agrees": round(float((scl_w & mw_w).sum()) / mw_w.sum(), 4) if mw_w.sum() else None,
        "ndwi_water_frac_of_clear": round(float((nw > 0).sum()) / n_clear, 4) if n_clear else None,
    }
    for k, v in list(st.items()):
        if isinstance(v, float) and k.startswith(("ndvi", "ndwi_mean", "mndwi")):
            st[k] = round(v, 4)
    return st, nd, mw, water, clear


def known_water(points, mw, scl, crs, transform):
    out = []
    for name, lon, lat in points:
        xs, ys = warp_xy("EPSG:4326", crs, [lon], [lat])
        col, row = ~transform * (xs[0], ys[0])
        r, c = int(row), int(col)
        if not (1 <= r < mw.shape[0] - 1 and 1 <= c < mw.shape[1] - 1):
            out.append({"name": name, "lon": lon, "lat": lat, "status": "outside scene"})
            continue
        v = np.nanmedian(mw[r - 1:r + 2, c - 1:c + 2]) if np.isfinite(mw[r - 1:r + 2, c - 1:c + 2]).any() else np.nan
        cls = int(scl[r, c])
        status = "not seen (cloud/nodata)" if not np.isfinite(v) else ("PASS" if v > 0 else "FAIL")
        out.append({"name": name, "lon": lon, "lat": lat, "mndwi_3x3_median": None if not np.isfinite(v) else round(float(v), 3),
                    "scl_class": cls, "status": status})
    return out


def quicklook(path, title, bands, nd, mw, water, clear):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def stretch(a):
        lo, hi = np.nanpercentile(a, 2), np.nanpercentile(a, 98)
        return np.clip((a - lo) / (hi - lo + 1e-9), 0, 1)

    fc = np.dstack([stretch(bands["nir"]), stretch(bands["red"]), stretch(bands["green"])])
    fc = np.nan_to_num(fc)
    wm = np.where(clear, water, np.nan)
    fig, axs = plt.subplots(2, 2, figsize=(12, 12), dpi=90)
    axs[0, 0].imshow(fc); axs[0, 0].set_title("False color (B08 / B04 / B03)")
    im = axs[0, 1].imshow(nd, cmap="RdYlGn", vmin=-0.2, vmax=0.9); axs[0, 1].set_title("NDVI (clear pixels)")
    fig.colorbar(im, ax=axs[0, 1], shrink=0.7)
    im = axs[1, 0].imshow(mw, cmap="BrBG", vmin=-0.6, vmax=0.6); axs[1, 0].set_title("MNDWI (B03, B11)")
    fig.colorbar(im, ax=axs[1, 0], shrink=0.7)
    axs[1, 1].imshow(np.where(np.isfinite(wm), 0.0, 0.5), cmap="Greys", vmin=0, vmax=1)
    axs[1, 1].imshow(np.ma.masked_where(~(wm == 1), wm), cmap="winter", vmin=0, vmax=1)
    axs[1, 1].set_title("Open water (MNDWI > 0); grey = not seen")
    for a in axs.ravel():
        a.set_xticks([]); a.set_yticks([])
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write_water_tif(path, water, clear, crs, transform):
    arr = np.where(clear & np.isfinite(water), water, 255).astype("uint8")
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="uint8",
                       crs=crs, transform=transform, nodata=255, compress="deflate", tiled=True) as dst:
        dst.write(arr, 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aoi", choices=list(AOIS), action="append", help="default: all")
    ap.add_argument("--res", type=float, default=20.0, help="output grid in metres (default 20: B11 + SCL native)")
    ap.add_argument("--max-mb", type=float, default=300.0, help="abort past this much network download")
    ap.add_argument("--dry-run", action="store_true", help="pick scenes and print them; read no pixels")
    a = ap.parse_args()

    from pystac_client import Client
    client = Client.open(STAC)
    rx0 = net_rx_bytes()
    per_scene = 0.0  # largest scene so far (MB); Dec 4 run: ~80-90 MB per scene at 20 m
    rows, readme = [], []
    for key in a.aoi or list(AOIS):
        cfg = dict(AOIS[key])
        geom = None
        if key == "bangkok":
            cfg["bbox"], geom = load_bangkok()
        for season, window in cfg["windows"]:
            item, n = pick_item(client, cfg["bbox"], window, cfg["max_cloud"])
            if item is None:
                print(f"{key}/{season}: no item < {cfg['max_cloud']}% cloud in {window}")
                readme.append(f"- **{key} / {season}**: no Sentinel-2 L2A item under {cfg['max_cloud']}% cloud in {window}")
                continue
            p = item.properties
            cov = overlap_frac(item.bbox, cfg["bbox"])
            print(f"{key}/{season}: {item.id}  {p.get('datetime')}  cloud {p.get('eo:cloud_cover'):.2f}%  "
                  f"bbox-coverage {cov:.0%}  baseline {p.get('s2:processing_baseline')}  ({n} candidates)")
            row = {"aoi": key, "season": season, "window": window, "item_id": item.id, "datetime": p.get("datetime"),
                   "tile_cloud_pct": p.get("eo:cloud_cover"), "processing_baseline": p.get("s2:processing_baseline"),
                   "bbox_coverage": round(cov, 3), "self_href": item.get_self_href(), "res_m": a.res}
            if a.dry_run:
                rows.append(row)
                continue
            used = (net_rx_bytes() - rx0) / 1e6
            if used + per_scene > a.max_mb:  # project the next scene so we stop BEFORE crossing the budget
                raise SystemExit(f"stopping: {used:.0f} MB so far + ~{per_scene:.0f} MB next scene > --max-mb {a.max_mb:.0f}")
            bands, scl, inaoi, crs, transform = read_scene(item, cfg["bbox"], a.res, geom)
            per_scene = max(per_scene, (net_rx_bytes() - rx0) / 1e6 - used)
            st, nd, mw, water, clear = compute(bands, scl, inaoi, a.res)
            kw = known_water(cfg["known_water"], mw, scl, crs, transform)
            row.update(st)
            row["known_water"] = json.dumps(kw)
            rows.append(row)
            d = OUT / key
            d.mkdir(parents=True, exist_ok=True)
            stem = f"{season}_{item.id}"
            quicklook(d / f"{stem}.png", f"{cfg['name']} | {season} | {item.id} | clear {st['clear_frac']:.0%} | "
                      f"water {st['water_frac_of_clear'] or 0:.1%} of seen", bands, nd, mw, water, clear)
            write_water_tif(d / f"{stem}_water.tif", water, clear, crs, transform)
            print(f"   clear {st['clear_frac']:.1%}  NDVI p50 {st['ndvi_p50']}  water {st['water_frac_of_clear']:.2%} "
                  f"(SCL {st['scl_water_frac_of_clear']:.2%}; SCL-water called water {st['scl_water_called_water']}, "
                  f"ours SCL-agrees {st['our_water_scl_agrees']})  known-water {[k['status'] for k in kw]}  "
                  f"net {(net_rx_bytes() - rx0) / 1e6:.0f} MB")
            readme.append(f"- **{key} / {season}**: `{item.id}` ({p.get('datetime')}, tile cloud "
                          f"{p.get('eo:cloud_cover'):.2f}%, baseline {p.get('s2:processing_baseline')}). "
                          f"Clear {st['clear_frac']:.1%} of AOI; open water {st['water_frac_of_clear']:.2%} of seen "
                          f"pixels; known-water {', '.join(k['name'] + ' ' + k['status'] for k in kw) or 'n/a'}. "
                          + (f"Tile footprint covers {cov:.0%} of the AOI box: the rest lies past this MGRS tile's "
                             f"edge (seam with the neighbouring tile), so it is tile geometry, not missing or "
                             f"cloudy pixels; stats cover the part inside the tile. " if cov < 0.999 else "")
                          + f"STAC: {item.get_self_href()}")
    mb = (net_rx_bytes() - rx0) / 1e6
    print(f"network: ~{mb:.0f} MB (system-wide counter)")
    if a.dry_run:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    cols = sorted({k for r in rows for k in r}, key=lambda k: (k not in rows[0], list(rows[0]).index(k) if k in rows[0] else 0))
    with open(OUT / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    (OUT / "README.md").write_text(
        f"# Sentinel-2 habitat sandbox (Applied Science v0.1, Track 1B)\n\n"
        f"Generated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M UTC} by `MagPI/scripts/s2_habitat_sandbox.py`. "
        f"Source: Copernicus Sentinel-2 L2A (ESA), served by Element 84 Earth Search `{STAC}` collection `{COLLECTION}`. "
        f"Grid {a.res:g} m; ~{mb:.0f} MB downloaded.\n\n"
        f"Indices: NDVI (B08,B04), NDWI (B03,B08), MNDWI (B03,B11); open water = MNDWI > 0 on SCL-clear pixels. "
        f"Cloud, shadow, cirrus, snow and nodata are 'not seen', never 'dry'. Remote sensing only: no health data is "
        f"joined here and nothing here implies a cause.\n\n## Scenes\n\n" + "\n".join(readme) + "\n")
    print(f"wrote {OUT}/summary.csv, README.md, quicklooks")


if __name__ == "__main__":
    main()
