# magpi/indices.py
"""Spectral indices with honest nodata (Applied Science v0.1, Track 1B, Dec 4 2026).

Pure numpy, no new dependencies. Every function returns float32 with NaN wherever the answer is unknown
(nodata, cloud, a+b == 0), never a fake value: the old ia.NDVI turned NaN into -1.0, which any water mask would
read as open water. Inputs are surface reflectance (0..1); use to_reflectance() on raw Sentinel-2 L2A DNs.

    from magpi import indices as ix
    g = ix.to_reflectance(dn_b03, scale=1e-4, offset=-0.1)        # read scale/offset from STAC raster:bands
    mndwi = ix.mndwi(g, swir1)                                     # (B03 - B11) / (B03 + B11)
    clear = ix.scl_clear(scl)                                      # drop cloud, shadow, cirrus, snow, nodata
    water = ix.threshold(np.where(clear, mndwi, np.nan), 0.0)      # 1 / 0 / NaN
"""
import numpy as np

# Sentinel-2 L2A Scene Classification (SCL) classes we treat as "can't see the ground"
SCL_NOT_CLEAR = (0, 1, 3, 8, 9, 10, 11)  # nodata, saturated/defective, cloud shadow, cloud med/high, cirrus, snow
SCL_WATER = 6


def to_reflectance(dn, scale=1e-4, offset=0.0, nodata=0):
    """Raw DN -> reflectance (float32). nodata pixels -> NaN. Pass scale/offset from the item's STAC raster:bands
    (Sentinel-2 processing baseline >= 04.00 carries offset -0.1); never hardcode."""
    a = np.asarray(dn)
    out = a.astype("float32") * np.float32(scale) + np.float32(offset)
    if nodata is not None:
        out[a == nodata] = np.nan
    return out


def normalized_difference(a, b):
    """(a - b) / (a + b) as float32; NaN where either input is NaN or a + b == 0."""
    a = np.asarray(a, dtype="float32")
    b = np.asarray(b, dtype="float32")
    s = a + b
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (a - b) / s
    out[~np.isfinite(out) | (s == 0)] = np.nan
    return out


def ndvi(nir, red):
    """Vegetation: (NIR - Red) / (NIR + Red). Sentinel-2: B08, B04."""
    return normalized_difference(nir, red)


def ndwi(green, nir):
    """McFeeters water index: (Green - NIR) / (Green + NIR). Sentinel-2: B03, B08 (10 m)."""
    return normalized_difference(green, nir)


def mndwi(green, swir1):
    """Modified NDWI (Xu 2006): (Green - SWIR1) / (Green + SWIR1). Sentinel-2: B03, B11 (20 m). Handles built-up
    areas better than NDWI."""
    return normalized_difference(green, swir1)


def awei_sh(blue, green, nir, swir1, swir2):
    """Automated Water Extraction Index, shadow version (Feyisa et al. 2014, Remote Sens. Environ. 140:23-35):
    B + 2.5*G - 1.5*(NIR + SWIR1) - 0.25*SWIR2 on reflectance. Sentinel-2: B02, B03, B08, B11, B12. Water > 0.
    Built to reject building/terrain shadows that MNDWI can call water (Gem, Dec 4: Bangkok high-rises + khlongs).
    NaN wherever any input is NaN."""
    b, g, n, s1, s2 = (np.asarray(x, dtype="float32") for x in (blue, green, nir, swir1, swir2))
    return (b + np.float32(2.5) * g - np.float32(1.5) * (n + s1) - np.float32(0.25) * s2).astype("float32")


def scl_clear(scl):
    """True where the Scene Classification says the ground is visible."""
    return ~np.isin(np.asarray(scl), SCL_NOT_CLEAR)


def threshold(index, t=0.0):
    """1.0 where index > t, 0.0 where <= t, NaN where unknown (keeps 'not seen' separate from 'dry')."""
    idx = np.asarray(index, dtype="float32")
    out = np.where(idx > t, 1.0, 0.0).astype("float32")
    out[np.isnan(idx)] = np.nan
    return out
