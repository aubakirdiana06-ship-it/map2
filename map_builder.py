"""map_builder.py — компоновка картографического листа по любым загруженным слоям.

Два шага (это позволяет редактировать лист в приложении без повторной загрузки файлов):
    layers = load_layers(paths, warnings)                    # чтение и подготовка данных
    result = render_map(layers, cfg, style, lang, png, pdf)  # рисование листа по стилю
build_map(...) — обёртка «всё сразу» (совместима с прежним API).

Поддержка: .geojson/.json/.gpkg/.kml/.zip (shapefile)/.csv (lon/lat или WKT) и .tif/.tiff.
Проекции листа: WGS84, UTM, Альберса, Ламберта (конформная и азимутальная), Web Mercator, Equal Earth.
"""
from __future__ import annotations

import re
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import colormaps as _cms  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402
from matplotlib_scalebar.scalebar import ScaleBar  # noqa: E402
from shapely import wkt as shp_wkt  # noqa: E402
from shapely.geometry import Point, box, shape  # noqa: E402

from i18n import fmt_date, make_tr  # noqa: E402
from map_config import MapConfig  # noqa: E402
from map_elements import FONT_FAMILIES, INK, MUTED, draw_panel, legend_height, north_symbol  # noqa: E402

MAX_PX = 1800
MAX_POINTS = 500_000
NODATA_COLOR = "#d9d9d9"
LAYER_COLORS = ["#1F3A5F", "#B5462F", "#2E7D5B", "#7A5195", "#C08A1D", "#3B7EA1"]
CATEGORICAL = ["#1F3A5F", "#B5462F", "#2E7D5B", "#C08A1D", "#7A5195", "#3B7EA1",
               "#8C6D46", "#5C7A29", "#A23B72", "#4F5D75", "#D17A22", "#6B8E9F"]
QUALITATIVE = {"tab10", "tab20", "Set1", "Set2", "Set3", "Paired", "Accent", "Dark2", "Pastel1", "Pastel2"}
LON_RE = re.compile(r"(?i)^(lon|lng|long|longitude|x|долгота)$")
LAT_RE = re.compile(r"(?i)^(lat|latitude|y|широта)$")
WKT_NAMES = {"wkt", "geometry", "geom", "the_geom"}
SERVICE_RE = re.compile(
    r"(?i)(^|_)(id|fid|oid|objectid|gid|index|ref|tile|mvt\w*)(_|$)|^(lat|lon|lng|x|y)$|^_"
)
CAT_HINTS = ["categor", "type", "kind", "class", "status", "вид", "тип", "статус", "категор"]
GENERIC_TITLE = "Тематическая карта"

# Настройки оформления по умолчанию (всё это редактируется в приложении)
DEFAULT_STYLE: dict[str, Any] = {
    "title": "", "subtitle": "", "source_text": "",
    "title_font": "serif", "body_font": "sans",
    "title_size": 17.0, "subtitle_size": 10.0, "text_size": 8.5, "title_align": "left",
    "show_footer": True,
    "orientation": "auto", "map_width": 9.0, "zoom": 1.0, "pan_x": 0, "pan_y": 0, "margin": 5,
    "map_bg": "#F3F5F7", "frame_width": 1.3,
    "legend_pos": "right", "legend_title": "", "legend_frame": False,
    "north_style": "arrow", "north_pos": "panel", "north_size": 1.0,
    "scalebar_style": "classic", "scalebar_pos": "lower left", "scalebar_units": "auto", "scalebar_len": 0.22,
    "projection": "wgs84", "grid_style": "dashed", "grid_step": "auto",
    "cmap": "", "opacity": 0.9, "point_scale": 1.0, "line_scale": 1.0,
    "value_col": "", "method": "", "classes": 0,
    "layer_colors": {},
}

SB_PRESETS = {
    "classic": dict(frameon=True, box_alpha=0.85, height_fraction=0.01, scale_loc="bottom"),
    "line": dict(frameon=False, height_fraction=0.003, scale_loc="top"),
    "bold": dict(frameon=True, box_alpha=0.92, height_fraction=0.022, scale_loc="bottom", color=INK),
    "minimal": dict(frameon=False, height_fraction=0.006, scale_loc="bottom"),
}


# --------------------------------------------------------------------------
# Демо и геодезия
# --------------------------------------------------------------------------
def make_demo_gdf() -> gpd.GeoDataFrame:
    values = [38, 64, 91, 27, 55, 83, 12, 46, 70]
    zones = ["Север", "Центр", "Юг"]
    rows, k = [], 0
    for j in range(3):
        for i in range(3):
            rows.append({"name": f"Район {k + 1}", "value": values[k], "zone": zones[2 - j],
                         "geometry": box(69 + i, 50 + j, 70 + i, 51 + j)})
            k += 1
    return gpd.GeoDataFrame(rows, crs="EPSG:4326")


def _utm_epsg(lon: float, lat: float) -> int:
    zone = max(1, min(60, int((lon + 180) // 6) + 1))
    return (32600 if lat >= 0 else 32700) + zone


def _meters_per_degree_lon(lon: float, lat: float, epsg: int) -> float:
    lat = min(max(lat, -79.0), 83.0)
    pts = gpd.GeoSeries([Point(lon - 0.05, lat), Point(lon + 0.05, lat)], crs=4326).to_crs(epsg)
    return float(pts.iloc[0].distance(pts.iloc[1]) / 0.1)


def _pretty_name(stem: str) -> str:
    return re.sub(r"[_\-]+", " ", stem).strip() or "layer"


# --------------------------------------------------------------------------
# Загрузка слоёв
# --------------------------------------------------------------------------
def _find_col(df: pd.DataFrame, rx: re.Pattern[str]) -> str | None:
    return next((c for c in df.columns if rx.match(str(c).strip())), None)


def _load_vector(path: Path, warnings: list[str]) -> gpd.GeoDataFrame:
    ext = path.suffix.lower()
    if ext in {".csv", ".tsv"}:
        df = pd.read_csv(path, sep=None, engine="python")
        lon, lat = _find_col(df, LON_RE), _find_col(df, LAT_RE)
        wkt_col = next((c for c in df.columns if str(c).strip().lower() in WKT_NAMES), None)
        if lon and lat:
            df[lon] = pd.to_numeric(df[lon], errors="coerce")
            df[lat] = pd.to_numeric(df[lat], errors="coerce")
            df = df.dropna(subset=[lon, lat]).reset_index(drop=True)
            gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df[lon], df[lat]), crs="EPSG:4326")
        elif wkt_col:
            geoms = df[wkt_col].astype(str).apply(lambda t: shp_wkt.loads(t) if t and t != "nan" else None)
            gdf = gpd.GeoDataFrame(df.drop(columns=[wkt_col]), geometry=geoms, crs="EPSG:4326")
        else:
            raise ValueError("в CSV не найдены координаты (lon/lat, x/y) или колонка WKT")
    else:
        gdf = gpd.read_file(f"zip://{path}" if ext == ".zip" else str(path))

    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    if gdf.empty:
        raise ValueError("в файле нет геометрий")

    if gdf.crs is None:
        if np.nanmax(np.abs(gdf.total_bounds)) > 360:
            gdf = gdf.set_crs(3857)
            warnings.append(f"«{path.name}»: CRS не задана, координаты похожи на метры — принята EPSG:3857.")
        else:
            gdf = gdf.set_crs(4326)
    gdf = gdf.to_crs(4326)
    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty]

    only_points = all("Point" in g for g in set(gdf.geom_type))
    if only_points and len(gdf) > MAX_POINTS:
        gdf = gdf.sample(MAX_POINTS, random_state=0)
        warnings.append(f"«{path.name}»: точек очень много — показана случайная выборка {MAX_POINTS:,}.".replace(",", " "))
    elif not only_points:
        try:
            import shapely

            n_coords = int(shapely.get_num_coordinates(gdf.geometry.values).sum())
        except Exception:  # noqa: BLE001
            n_coords = 0
        if n_coords > 400_000:
            w, s, e, n = gdf.total_bounds
            gdf = gdf.copy()
            gdf["geometry"] = gdf.geometry.simplify(max(e - w, n - s) / 3000, preserve_topology=True)
            warnings.append(f"«{path.name}»: геометрия упрощена для отрисовки ({n_coords:,} вершин).".replace(",", " "))
    return gdf


def _read_raster_4326(path: Path, warnings: list[str]) -> dict[str, Any]:
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import array_bounds, from_bounds
    from rasterio.warp import calculate_default_transform, reproject

    with rasterio.open(path) as ds:
        rgb = ds.count >= 3 and ds.dtypes[0] == "uint8"
        bands = [1, 2, 3] if rgb else [1]
        crs = ds.crs
        if crs is None or crs.to_epsg() == 4326:
            b = ds.bounds
            if crs is None:
                if max(abs(b.left), abs(b.right), abs(b.top), abs(b.bottom)) > 360:
                    raise ValueError("у растра нет CRS, а координаты не в градусах")
                warnings.append(f"«{path.name}»: CRS не задана — принята EPSG:4326.")
            k = max(1.0, max(ds.width, ds.height) / MAX_PX)
            w, h = max(1, int(ds.width / k)), max(1, int(ds.height / k))
            data = ds.read(bands, out_shape=(len(bands), h, w), masked=True, resampling=Resampling.nearest)
            arr = np.where(np.ma.getmaskarray(data), np.nan, np.asarray(data.data, dtype="float32"))
            west, south, east, north = b.left, b.bottom, b.right, b.top
        else:
            t0, w0, h0 = calculate_default_transform(crs, "EPSG:4326", ds.width, ds.height, *ds.bounds)
            west, south, east, north = array_bounds(h0, w0, t0)
            k = max(1.0, max(w0, h0) / MAX_PX)
            w, h = max(1, int(w0 / k)), max(1, int(h0 / k))
            dst_t = from_bounds(west, south, east, north, w, h)
            arr = np.full((len(bands), h, w), np.nan, dtype="float32")
            for i, band in enumerate(bands):
                reproject(source=rasterio.band(ds, band), destination=arr[i], src_crs=crs,
                          dst_crs="EPSG:4326", dst_transform=dst_t, src_nodata=ds.nodata,
                          dst_nodata=np.nan, resampling=Resampling.nearest)
    arr = np.asarray(arr, dtype="float32")
    arr[~np.isfinite(arr)] = np.nan
    transform = from_bounds(west, south, east, north, arr.shape[2], arr.shape[1])
    cat_vals = None
    if not rgb:
        vals = np.unique(arr[np.isfinite(arr)])
        if 0 < len(vals) <= 12 and np.allclose(vals, np.round(vals)):
            cat_vals = vals
    return {"mode": "rgb" if rgb else "single", "data": arr, "transform": transform,
            "bounds": (west, south, east, north), "cat_vals": cat_vals}


def _load_layer(path: Path, warnings: list[str]) -> dict[str, Any]:
    name = _pretty_name(path.stem)
    if path.suffix.lower() in {".tif", ".tiff"}:
        r = _read_raster_4326(path, warnings)
        if not np.isfinite(r["data"]).any():
            raise ValueError("растр не содержит валидных пикселей")
        return {"kind": "raster", "name": name, "file": path.name, **r}
    gdf = _load_vector(path, warnings)
    w, s, e, n = (float(v) for v in gdf.total_bounds)
    return {"kind": "vector", "name": name, "file": path.name, "gdf": gdf, "bounds": (w, s, e, n)}


def load_layers(paths: Any = None, warnings: list[str] | None = None) -> list[dict[str, Any]]:
    """Читает файлы в слои. Без путей — демо-слой. Нечитаемые файлы пропускаются с предупреждением."""
    warnings = warnings if warnings is not None else []
    if paths is None:
        plist: list[Path] = []
    elif isinstance(paths, (str, Path)):
        plist = [Path(paths)]
    else:
        plist = [Path(p) for p in paths]
    if not plist:
        gdf = make_demo_gdf()
        return [{"kind": "vector", "name": "demo", "file": "demo", "is_demo": True, "gdf": gdf,
                 "bounds": tuple(float(v) for v in gdf.total_bounds)}]
    layers: list[dict[str, Any]] = []
    for p in plist:
        try:
            layers.append(_load_layer(p, warnings))
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"«{p.name}»: не удалось прочитать ({type(exc).__name__}: {exc})")
    if not layers:
        raise ValueError("Ни один файл не удалось прочитать. " + " ".join(warnings))
    return layers


def attribute_columns(layers: list[dict[str, Any]]) -> list[str]:
    cols: list[str] = []
    for l in layers:
        if l["kind"] == "vector":
            for c in l["gdf"].columns:
                if c != l["gdf"].geometry.name and str(c) not in cols:
                    cols.append(str(c))
    return cols


# --------------------------------------------------------------------------
# Проекции
# --------------------------------------------------------------------------
def _projection(key: str, bounds: tuple, lon0: float, lat0: float, utm: int, tr) -> tuple[str | None, str]:
    """(CRS для pyproj | None для градусного листа, название проекции)."""
    _, s, _, n = bounds
    p1, p2 = s + (n - s) / 6, n - (n - s) / 6
    if key == "utm":
        return f"EPSG:{utm}", f"{tr('proj_utm')} (EPSG:{utm})"
    if key == "albers":
        return (f"+proj=aea +lat_1={p1:.4f} +lat_2={p2:.4f} +lat_0={lat0:.4f} +lon_0={lon0:.4f} "
                "+datum=WGS84 +units=m +no_defs", tr("proj_albers"))
    if key == "lcc":
        return (f"+proj=lcc +lat_1={p1:.4f} +lat_2={p2:.4f} +lat_0={lat0:.4f} +lon_0={lon0:.4f} "
                "+datum=WGS84 +units=m +no_defs", tr("proj_lcc"))
    if key == "laea":
        return (f"+proj=laea +lat_0={lat0:.4f} +lon_0={lon0:.4f} +datum=WGS84 +units=m +no_defs",
                tr("proj_laea"))
    if key == "mercator":
        return "EPSG:3857", tr("proj_mercator")
    if key == "equal_earth":
        return "EPSG:8857", tr("proj_equal_earth")
    return None, tr("proj_wgs84")


def _project_gdf(layer: dict[str, Any], crs: str) -> gpd.GeoDataFrame:
    cache = layer.setdefault("_proj", {})
    if crs not in cache:
        g = layer["gdf"].to_crs(crs)
        b = g.geometry.bounds
        cache[crs] = g[np.isfinite(b).all(axis=1)]
    return cache[crs]


def _warp_raster(layer: dict[str, Any], crs: str) -> tuple[np.ndarray, tuple]:
    from rasterio.enums import Resampling
    from rasterio.transform import array_bounds, from_bounds
    from rasterio.warp import calculate_default_transform, reproject

    cache = layer.setdefault("_proj", {})
    if crs in cache:
        return cache[crs]
    data = layer["data"]
    nb, h, w = data.shape
    west, south, east, north = layer["bounds"]
    src_t = from_bounds(west, south, east, north, w, h)
    dst_t, dw, dh = calculate_default_transform("EPSG:4326", crs, w, h, west, south, east, north)
    dwest, dsouth, deast, dnorth = array_bounds(dh, dw, dst_t)
    k = max(1.0, max(dw, dh) / MAX_PX)
    dw2, dh2 = max(1, int(dw / k)), max(1, int(dh / k))
    dst_t2 = from_bounds(dwest, dsouth, deast, dnorth, dw2, dh2)
    out = np.full((nb, dh2, dw2), np.nan, dtype="float32")
    for i in range(nb):
        reproject(source=data[i], destination=out[i], src_transform=src_t, src_crs="EPSG:4326",
                  dst_transform=dst_t2, dst_crs=crs, src_nodata=np.nan, dst_nodata=np.nan,
                  resampling=Resampling.nearest)
    cache[crs] = (out, (dwest, dsouth, deast, dnorth))
    return cache[crs]


# --------------------------------------------------------------------------
# Стили слоёв
# --------------------------------------------------------------------------
def _geom_kinds(gdf: gpd.GeoDataFrame) -> pd.Series:
    def kind(t: str) -> str:
        return "point" if "Point" in t else "line" if "Line" in t else "poly" if "Polygon" in t else "other"

    return gdf.geom_type.map(kind)


def _sorted_vectors(layers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"poly": 0, "line": 1, "point": 2}
    vecs = [l for l in layers if l["kind"] == "vector"]
    return sorted(vecs, key=lambda l: min((order.get(k, 3) for k in set(_geom_kinds(l["gdf"]))), default=3))


def layer_default_colors(layers: list[dict[str, Any]]) -> dict[str, str]:
    """Цвета по умолчанию для векторных слоёв (по файлам) — для выбора цвета в редакторе."""
    return {l["file"]: LAYER_COLORS[i % len(LAYER_COLORS)] for i, l in enumerate(_sorted_vectors(layers))}


def _choose_attribute(gdf: gpd.GeoDataFrame, requested: str | None) -> str | None:
    geom = gdf.geometry.name
    if requested and requested in gdf.columns and requested != geom:
        return requested
    best: tuple[int, int, str] | None = None
    for c in gdf.columns:
        if c == geom or SERVICE_RE.search(str(c)):
            continue
        try:
            n = int(gdf[c].nunique())
        except TypeError:
            continue
        if not 2 <= n <= 12:
            continue
        rank = next((i for i, h in enumerate(CAT_HINTS) if h in str(c).lower()), None)
        if rank is None:
            continue
        cand = (rank, n, str(c))
        if best is None or cand < best:
            best = cand
    return best[2] if best else None


def _style_by_attribute(gdf: gpd.GeoDataFrame, col: str, cfg: MapConfig, cmap, tr):
    s = gdf[col]
    numeric = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
    nodata, other_c = to_rgba(NODATA_COLOR), to_rgba("#a0a0a0")

    if cfg.classification_method == "categorical" or not numeric:
        top = list(s.value_counts().index[:12])
        pal = [cmap(i) for i in range(len(top))] if cmap.name in QUALITATIVE else CATEGORICAL
        cmap_map = {v: to_rgba(pal[i % len(pal)]) for i, v in enumerate(top)}
        colors, other = [], False
        for v in s:
            if pd.isna(v):
                colors.append(nodata)
            elif v in cmap_map:
                colors.append(cmap_map[v])
            else:
                colors.append(other_c)
                other = True
        items = [(str(k), c) for k, c in cmap_map.items()]
        if other:
            items.append((tr("sheet_other"), other_c))
        if s.isna().any():
            items.append((tr("sheet_nodata"), nodata))
        return colors, items

    vals = s.to_numpy(dtype=float)
    ok = np.isfinite(vals)
    if not ok.any():
        raise ValueError(f"в колонке «{col}» нет числовых значений")
    lo, hi = float(vals[ok].min()), float(vals[ok].max())
    n = cfg.num_classes
    if lo == hi:
        breaks = np.array([lo, hi])
    elif cfg.classification_method == "equal_interval":
        breaks = np.linspace(lo, hi, n + 1)
    else:
        breaks = np.unique(np.quantile(vals[ok], np.linspace(0, 1, n + 1)))
        if len(breaks) < 3:
            breaks = np.linspace(lo, hi, n + 1)
    k = len(breaks) - 1
    pal = [to_rgba(c) for c in cmap(np.linspace(0.2, 0.95, k))] if k > 1 else [to_rgba(cmap(0.6))]
    idx = np.digitize(vals, breaks[1:-1], right=True) if k > 1 else np.zeros(len(vals), dtype=int)
    colors = [pal[i] if good else nodata for i, good in zip(idx, ok)]
    items = ([(f"{lo:.4g}", pal[0])] if k == 1
             else [(f"{breaks[i]:.4g} – {breaks[i + 1]:.4g}", pal[i]) for i in range(k)])
    if (~ok).any():
        items.append((tr("sheet_nodata"), nodata))
    return colors, items


def _draw_vector(ax, layer: dict[str, Any], gdf: gpd.GeoDataFrame, idx: int, n_layers: int, cfg: MapConfig,
                 cmap, st: dict[str, Any], warnings: list[str], tr) -> list[dict[str, Any]]:
    n = len(gdf)
    name = tr("sheet_demo") if layer.get("is_demo") else layer["name"]
    base = st["layer_colors"].get(layer["file"]) or LAYER_COLORS[idx % len(LAYER_COLORS)]
    kinds = _geom_kinds(gdf)
    alpha = float(st["opacity"])

    colors: list | str = base
    items: list[tuple[str, Any]] = []
    title = None
    try:
        col = None if st["value_col"] == "__none__" else _choose_attribute(gdf, st["value_col"] or cfg.value_column)
        if col:
            colors, items = _style_by_attribute(gdf, col, cfg, cmap, tr)
            title = f"{name} · {col}" if n_layers > 1 else col
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"«{layer['file']}»: стиль по колонке не применён ({type(exc).__name__}) — слой одним цветом.")
        colors, items, title = base, [], None

    for kind in ("poly", "line", "point"):
        mask = (kinds == kind).to_numpy()
        if not mask.any():
            continue
        sub = gdf[mask]
        sub_colors = colors if isinstance(colors, str) else [c for c, m in zip(colors, mask) if m]
        if kind == "poly":
            sub.plot(ax=ax, color=sub_colors, edgecolor="white", linewidth=0.4 if n < 5000 else 0.15,
                     alpha=alpha, zorder=2)
        elif kind == "line":
            sub.plot(ax=ax, color=sub_colors, linewidth=(1.3 if n < 2000 else 0.6) * float(st["line_scale"]),
                     alpha=alpha, zorder=3)
        else:
            ms = (30 if n < 300 else 14 if n < 3000 else 6) * float(st["point_scale"])
            sub.plot(ax=ax, color=sub_colors, markersize=ms, edgecolor="white", linewidth=0.3,
                     alpha=alpha, zorder=4)
    if (kinds == "other").any():
        warnings.append(f"«{layer['file']}»: объекты сложного типа (GeometryCollection) пропущены.")

    main_kind = kinds[kinds != "other"].value_counts().index[0] if (kinds != "other").any() else "poly"
    if not items:
        items = [(f"{name} ({n:,})".replace(",", " "), to_rgba(base))]
    return [{"title": title, "kind": main_kind, "items": items}]


def _vectorize(arr: np.ndarray, transform, thr: float, utm: int) -> gpd.GeoDataFrame:
    from rasterio.features import shapes

    valid = np.isfinite(arr)
    cls = np.where(valid, arr >= thr, False).astype("uint8")
    rows = [{"class_id": int(v), "class_label": f"≥ {thr:.4g}" if v == 1 else f"< {thr:.4g}",
             "geometry": shape(g)} for g, v in shapes(cls, mask=valid, transform=transform)]
    if not rows:
        raise ValueError("векторизация не дала полигонов")
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")
    gdf["area_km2"] = gdf.to_crs(utm).area / 1e6
    return gdf


def _draw_raster(ax, layer: dict[str, Any], cfg: MapConfig, cmap, utm: int, crs: str | None, tr):
    """Возвращает (блоки легенды, GeoDataFrame для экспорта | None)."""
    if crs:
        data, bounds = _warp_raster(layer, crs)
    else:
        data, bounds = layer["data"], layer["bounds"]
    west, south, east, north = bounds
    ext = (west, east, south, north)
    name = layer["name"]

    if layer["mode"] == "rgb":
        rgb = np.nan_to_num(np.dstack([data[0], data[1], data[2]]) / 255.0)
        alpha = (np.isfinite(data).all(axis=0) & (np.nansum(data, axis=0) > 0)).astype(float)
        ax.imshow(np.dstack([rgb, alpha]), extent=ext, origin="upper", interpolation="nearest", zorder=1)
        return [{"title": None, "kind": "poly",
                 "items": [(f"{name} ({tr('sheet_image')})", to_rgba("#8a8a8a"))]}], None

    band = data[0]
    if cfg.vectorize_raster:
        orig = layer["data"][0]
        thr = cfg.raster_threshold if cfg.raster_threshold is not None else float(np.nanmedian(orig))
        gdf = _vectorize(orig, layer["transform"], thr, utm)
        gplot = gdf.to_crs(crs) if crs else gdf
        palette = {1: to_rgba(cmap(0.85)), 0: to_rgba(cmap(0.25))}
        gplot.plot(ax=ax, color=[palette[i] for i in gdf["class_id"]], edgecolor="none", zorder=1)
        total = gdf["area_km2"].sum() or 1.0
        items = []
        for cid in (1, 0):
            part = gdf[gdf["class_id"] == cid]
            if not part.empty:
                items.append((f"{part['class_label'].iloc[0]} ({part['area_km2'].sum() / total * 100:.0f}"
                              f"{tr('sheet_area_share')})", palette[cid]))
        return [{"title": name, "kind": "poly", "items": items}], gdf

    if layer["cat_vals"] is not None:
        vals = layer["cat_vals"]
        pal = [to_rgba(CATEGORICAL[i % len(CATEGORICAL)]) for i in range(len(vals))]
        img = np.zeros(band.shape + (4,), dtype=float)
        for v, c in zip(vals, pal):
            img[band == v] = c
        ax.imshow(img, extent=ext, origin="upper", interpolation="nearest", zorder=1)
        return [{"title": name, "kind": "poly", "items": [(f"{v:g}", c) for v, c in zip(vals, pal)]}], None

    vmin, vmax = (float(v) for v in np.nanpercentile(band, [2, 98]))
    if vmin == vmax:
        vmin, vmax = float(np.nanmin(band)), float(np.nanmax(band)) + 1e-9
    cm = cmap.copy()
    cm.set_bad((1, 1, 1, 0))
    ax.imshow(np.ma.masked_invalid(band), extent=ext, origin="upper", cmap=cm, vmin=vmin, vmax=vmax,
              interpolation="nearest", zorder=1)
    return [{"title": cfg.value_column or name, "kind": "gradient", "cmap": cm, "vmin": vmin, "vmax": vmax,
             "items": []}], None


# --------------------------------------------------------------------------
# Сетка, масштаб, подписи
# --------------------------------------------------------------------------
def _nice_step(span: float) -> float:
    for s in (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30):
        if span / s <= 6:
            return s
    return 30


def _fmt_lon(v: float, _pos=None) -> str:
    v = round(v, 4)
    return f"{abs(v):g}°{'E' if v >= 0 else 'W'}"


def _fmt_lat(v: float, _pos=None) -> str:
    v = round(v, 4)
    return f"{abs(v):g}°{'N' if v >= 0 else 'S'}"


def _cross(a, b, level: float):
    """Точка, где ломаная (a, b) пересекает b == level; возвращает значение a."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    d = b - level
    ok = np.isfinite(d[:-1]) & np.isfinite(d[1:]) & (d[:-1] * d[1:] <= 0) & (d[:-1] != d[1:])
    idx = np.where(ok)[0]
    if len(idx) == 0:
        return None
    i = idx[0]
    return float(a[i] + d[i] / (d[i] - d[i + 1]) * (a[i + 1] - a[i]))


def _grid_step_value(st: dict[str, Any]) -> float | None:
    try:
        return float(st["grid_step"])
    except (TypeError, ValueError):
        return None


def _grid_wgs84(ax, ext, st, fs) -> None:
    x0, x1, y0, y1 = ext
    style = st["grid_style"]
    if style == "hidden":
        ax.set_xticks([])
        ax.set_yticks([])
        return
    step = _grid_step_value(st)
    sx = step if step and (x1 - x0) / step <= 60 else _nice_step(x1 - x0)
    sy = step if step and (y1 - y0) / step <= 60 else _nice_step(y1 - y0)
    ax.set_xticks(np.arange(np.ceil(x0 / sx) * sx, x1 + 1e-9, sx))
    ax.set_yticks(np.arange(np.ceil(y0 / sy) * sy, y1 + 1e-9, sy))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(_fmt_lon))
    ax.yaxis.set_major_formatter(plt.FuncFormatter(_fmt_lat))
    ax.tick_params(labelsize=fs, colors=MUTED, length=3)
    ls = {"dashed": "--", "solid": "-", "dotted": ":"}.get(style)
    if ls:
        ax.grid(True, linestyle=ls, linewidth=0.4, color="#9AA3AD", alpha=0.75)
        ax.set_axisbelow(True)
    else:
        ax.grid(False)


def _grid_projected(ax, crs: str, ext, st, fs) -> None:
    from pyproj import Transformer

    x0, x1, y0, y1 = ext
    style = st["grid_style"]
    if style == "hidden":
        ax.set_xticks([])
        ax.set_yticks([])
        return
    fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    inv = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    t = np.linspace(0, 1, 30)
    bx = np.concatenate([x0 + (x1 - x0) * t, x0 + (x1 - x0) * t, np.full(30, x0), np.full(30, x1)])
    by = np.concatenate([np.full(30, y0), np.full(30, y1), y0 + (y1 - y0) * t, y0 + (y1 - y0) * t])
    lon, lat = (np.asarray(v, dtype=float) for v in inv.transform(bx, by))
    ok = np.isfinite(lon) & np.isfinite(lat) & (np.abs(lat) <= 90)
    if ok.sum() < 4:
        ax.set_xticks([])
        ax.set_yticks([])
        return
    lon, lat = lon[ok], lat[ok]
    lo0, lo1, la0, la1 = lon.min(), lon.max(), lat.min(), lat.max()
    span = max(lo1 - lo0, la1 - la0)
    step = _grid_step_value(st)
    s = step if step and span / step <= 60 else _nice_step(span)
    ls = {"dashed": "--", "solid": "-", "dotted": ":"}.get(style)

    xt, xl, yt, yl = [], [], [], []
    lats = np.linspace(max(la0 - s, -89.9), min(la1 + s, 89.9), 240)
    for L in np.arange(np.ceil(lo0 / s) * s, lo1 + 1e-9, s):
        X, Y = fwd.transform(np.full_like(lats, L), lats)
        if ls:
            ax.plot(X, Y, ls=ls, lw=0.4, color="#9AA3AD", alpha=0.8, zorder=0.5)
        c = _cross(X, Y, y0)
        if c is not None and x0 <= c <= x1:
            xt.append(c)
            xl.append(_fmt_lon(L))
    lons = np.linspace(lo0 - s, lo1 + s, 240)
    for P in np.arange(np.ceil(la0 / s) * s, la1 + 1e-9, s):
        X, Y = fwd.transform(lons, np.full_like(lons, P))
        if ls:
            ax.plot(X, Y, ls=ls, lw=0.4, color="#9AA3AD", alpha=0.8, zorder=0.5)
        c = _cross(Y, X, x0)
        if c is not None and y0 <= c <= y1:
            yt.append(c)
            yl.append(_fmt_lat(P))
    ax.set_xticks(xt)
    ax.set_xticklabels(xl)
    ax.set_yticks(yt)
    ax.set_yticklabels(yl)
    ax.tick_params(labelsize=fs, colors=MUTED, length=3)


def _add_scalebar(ax, dx_m: float, st: dict[str, Any], fs: float, font: str) -> None:
    style = st["scalebar_style"]
    if style == "hidden":
        return
    kw = dict(location=st["scalebar_pos"], length_fraction=float(st["scalebar_len"]), border_pad=0.6,
              font_properties={"size": fs, "family": font}, **SB_PRESETS.get(style, SB_PRESETS["classic"]))
    units = st["scalebar_units"]
    if units == "km":
        sb = ScaleBar(dx_m / 1000.0, "km", **kw)
    elif units == "mi":
        sb = ScaleBar(dx_m / 1609.344, "mi", dimension="imperial-length", **kw)
    else:
        sb = ScaleBar(dx_m, "m", **kw)
    ax.add_artist(sb)


def _view_extent(bounds: tuple, st: dict[str, Any], tiny: float) -> tuple[float, float, float, float]:
    west, south, east, north = bounds
    zoom = max(float(st["zoom"]), 0.1)
    grow = 1 + 2 * float(st["margin"]) / 100
    hw = max((east - west) / 2, tiny) * grow / zoom
    hh = max((north - south) / 2, tiny) * grow / zoom
    cx = (west + east) / 2 - float(st["pan_x"]) / 100 * 2 * hw
    cy = (south + north) / 2 - float(st["pan_y"]) / 100 * 2 * hh
    return cx - hw, cx + hw, cy - hh, cy + hh


def _fit_orientation(x0, x1, y0, y1, k: float, orient: str):
    w, h = (x1 - x0) * k, (y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    target = {"landscape": 1.4, "portrait": 0.72, "square": 1.0}.get(orient)
    if target is None or h <= 0 or w <= 0:
        return x0, x1, y0, y1
    r = w / h
    if (orient == "landscape" and r < target) or (orient == "square" and r < 1):
        new_w = h * target
        return cx - new_w / k / 2, cx + new_w / k / 2, y0, y1
    if (orient == "portrait" and r > target) or (orient == "square" and r > 1):
        new_h = w / target
        return x0, x1, cy - new_h / 2, cy + new_h / 2
    return x0, x1, y0, y1


# --------------------------------------------------------------------------
# Основной рендер
# --------------------------------------------------------------------------
def _apply_style_to_cfg(cfg: MapConfig, st: dict[str, Any]) -> MapConfig:
    upd: dict[str, Any] = {}
    if st.get("cmap"):
        upd["cmap"] = st["cmap"]
    if st.get("method"):
        upd["classification_method"] = st["method"]
    if st.get("classes"):
        upd["num_classes"] = int(st["classes"])
    return cfg.model_copy(update=upd) if upd else cfg


def render_map(layers: list[dict[str, Any]], cfg: MapConfig, style: dict[str, Any] | None = None,
               lang: str = "ru", png: Any = None, pdf: Any = None, dpi: int = 300) -> dict[str, Any]:
    """Рисует лист. png/pdf — путь или BytesIO (можно None). Слои не изменяются."""
    tr = make_tr(lang)
    st = {**DEFAULT_STYLE, **(style or {})}
    st["layer_colors"] = dict(st.get("layer_colors") or {})
    warnings: list[str] = []
    cfg = _apply_style_to_cfg(cfg, st)
    body = FONT_FAMILIES.get(st["body_font"], "DejaVu Sans")
    head = FONT_FAMILIES.get(st["title_font"], "DejaVu Serif")
    fs = float(st["text_size"])

    rasters = [l for l in layers if l["kind"] == "raster"]
    vectors = _sorted_vectors(layers)

    # --- охват и проекция
    b4326 = (min(l["bounds"][0] for l in layers), min(l["bounds"][1] for l in layers),
             max(l["bounds"][2] for l in layers), max(l["bounds"][3] for l in layers))
    lon0, lat0 = (b4326[0] + b4326[2]) / 2, (b4326[1] + b4326[3]) / 2
    utm = _utm_epsg(lon0, lat0)
    crs, proj_name = _projection(st["projection"], b4326, lon0, lat0, utm, tr)

    gdfs: dict[str, gpd.GeoDataFrame] = {}
    data_bounds = b4326
    if crs:
        try:
            parts = []
            for l in vectors:
                gdfs[l["file"]] = _project_gdf(l, crs)
                parts.append(tuple(float(v) for v in gdfs[l["file"]].total_bounds))
            for l in rasters:
                parts.append(_warp_raster(l, crs)[1])
            data_bounds = (min(p[0] for p in parts), min(p[1] for p in parts),
                           max(p[2] for p in parts), max(p[3] for p in parts))
            if not np.all(np.isfinite(data_bounds)):
                raise ValueError("координаты вне области проекции")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Проекция не применена ({type(exc).__name__}: {exc}) — показан WGS 84.")
            crs, proj_name, gdfs, data_bounds = None, tr("proj_wgs84"), {}, b4326
    if not crs:
        gdfs = {l["file"]: l["gdf"] for l in vectors}

    k = 1.0 if crs else float(np.cos(np.radians(min(max(lat0, -80), 80))))
    x0, x1, y0, y1 = _view_extent(data_bounds, st, tiny=500.0 if crs else 0.005)
    x0, x1, y0, y1 = _fit_orientation(x0, x1, y0, y1, k, st["orientation"])
    ratio = min(max((x1 - x0) * k / (y1 - y0), 0.25), 5.0)

    W = float(st["map_width"])
    map_w, map_h = (W, W / ratio) if ratio >= 1 else (W * ratio, W)
    map_h = max(map_h, 1.8)

    with plt.rc_context({"font.family": body}):
        fig = plt.figure(figsize=(map_w + 4, map_h + 2), facecolor="white")
        ax = fig.add_axes([0.1, 0.1, 0.5, 0.5])

        # --- слои
        blocks: list[dict[str, Any]] = []
        geo_export = None
        cmap = _cms[cfg.cmap] if cfg.cmap in _cms else _cms["viridis"]
        for l in rasters:
            try:
                b, g = _draw_raster(ax, l, cfg, cmap, utm, crs, tr)
                blocks += b
                geo_export = g if g is not None else geo_export
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"«{l['file']}»: растр не отрисован ({type(exc).__name__}: {exc})")
        for i, l in enumerate(vectors):
            blocks += _draw_vector(ax, l, gdfs[l["file"]], i, len(vectors), cfg, cmap, st, warnings, tr)

        # --- компоновка листа
        legend_pos, north_style = st["legend_pos"], st["north_style"]
        in_panel_legend = legend_pos in ("right", "left")
        north_on = north_style != "hidden"
        north_pos = st["north_pos"]
        north_in_panel = north_on and north_pos == "panel" and in_panel_legend
        if north_on and north_pos == "panel" and not north_in_panel:
            north_pos = "tr"
        has_panel = in_panel_legend or north_in_panel
        leg_w = 2.8 if has_panel else 0.0
        panel_north = north_style if north_in_panel else None
        leg_h = max(map_h, legend_height(blocks if in_panel_legend else [], fs, panel_north,
                                         float(st["north_size"]), in_panel_legend)) if has_panel else 0.0
        left_panel = has_panel and legend_pos == "left"
        map_x = (0.15 + leg_w + 0.95) if left_panel else 0.95
        fig_w = map_x + map_w + (0.35 + leg_w if has_panel and not left_panel else 0.0) + 0.2
        tm, bm = 1.0, 1.1
        body_h = max(map_h, leg_h)
        fig_h = bm + body_h + tm
        fig.set_size_inches(fig_w, fig_h)
        ax.set_position([map_x / fig_w, (fig_h - tm - map_h) / fig_h, map_w / fig_w, map_h / fig_h])

        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect("equal" if crs else 1 / k, adjustable="box", anchor="NW")
        ax.set_facecolor(st["map_bg"])
        for sp in ax.spines.values():
            sp.set_linewidth(float(st["frame_width"]))
            sp.set_edgecolor(INK)
        if crs:
            _grid_projected(ax, crs, (x0, x1, y0, y1), st, fs)
        else:
            _grid_wgs84(ax, (x0, x1, y0, y1), st, fs)
        ax.apply_aspect()
        pos = ax.get_position()
        pw, ph = pos.width * fig_w, pos.height * fig_h

        dx_m = 1.0 if crs else _meters_per_degree_lon(lon0, lat0, utm)
        _add_scalebar(ax, dx_m, st, fs, body)

        # --- панель легенды / стрелка / легенда на карте
        legend_title = st["legend_title"] or tr("sheet_legend")
        panel_opts = dict(show_legend=in_panel_legend, legend_title=legend_title, text_size=fs, font=body,
                          frame=bool(st["legend_frame"]), north_style=panel_north,
                          north_size=float(st["north_size"]), title_font=head)
        if has_panel:
            px = 0.15 if left_panel else map_x + map_w + 0.35
            leg_ax = fig.add_axes([px / fig_w, (fig_h - tm - leg_h) / fig_h, leg_w / fig_w, leg_h / fig_h])
            draw_panel(leg_ax, blocks, leg_w, leg_h, panel_opts)
        if legend_pos == "inside" and blocks:
            lh = min(legend_height(blocks, fs, None, 1.0, True), max(ph - 0.3, 1.0))
            lw = min(2.8, max(pw - 0.3, 1.5))
            inset = ax.inset_axes([(pw - lw - 0.15) / pw, 0.15 / ph, lw / pw, lh / ph], zorder=30)
            draw_panel(inset, blocks, lw, lh, dict(panel_opts, show_legend=True, north_style=None,
                                                   background="white", frame=True))
        if north_on and not north_in_panel:
            size = float(st["north_size"])
            nx = {"tl": 0.2, "bl": 0.2}.get(north_pos, pw - 0.62 * size - 0.2)
            ny = {"bl": 0.2, "br": 0.2}.get(north_pos, ph - size - 0.2)
            north_symbol(ax, pw, ph, nx, ny, size, north_style, INK, head)

        # --- заголовок, подзаголовок, подпись
        layer_names = [tr("sheet_demo") if l.get("is_demo") else l["name"] for l in layers]
        title = st["title"] or (cfg.title if cfg.title and cfg.title != GENERIC_TITLE else (
            layer_names[0].capitalize() if len(layers) == 1 else tr("sheet_default_title")))
        parts = []
        for l, nm in zip(layers, layer_names):
            parts.append(f"{nm}: {len(l['gdf']):,} {tr('sheet_objects')}".replace(",", " ")
                         if l["kind"] == "vector" else f"{nm}: {tr('sheet_raster')}")
        subtitle = st["subtitle"] or cfg.subtitle or " · ".join(parts)
        t_size, s_size = float(st["title_size"]), float(st["subtitle_size"])
        center = st["title_align"] == "center"
        wrap_w = max(20, int(map_w * 72 / (t_size * 0.62) * 0.95))
        ax.set_title(textwrap.fill(title, width=wrap_w), loc="center" if center else "left", fontsize=t_size,
                     fontweight="bold", family=head, color=INK, pad=10 + (s_size * 1.5 if subtitle else 0))
        if subtitle:
            ax.text(0.5 if center else 0, 1.012, textwrap.shorten(subtitle, 160, placeholder="…"),
                    transform=ax.transAxes, fontsize=s_size, color=MUTED, va="bottom",
                    ha="center" if center else "left")

        if st["show_footer"]:
            files = ", ".join(l["file"] for l in layers if not l.get("is_demo"))
            src = st["source_text"] or files or tr("sheet_demo_src")
            if crs:
                note = f" · {tr('sheet_merc_note')}" if st["projection"] == "mercator" else ""
                line2 = f"{tr('sheet_projection')}: {proj_name}{note}"
            else:
                wide = (b4326[2] - b4326[0]) > 6
                note = f" · {tr('sheet_approx')}" if wide else ""
                line2 = f"{tr('sheet_display')}: {proj_name} · {tr('sheet_scale')}: UTM (EPSG:{utm}){note}"
            footer = f"{tr('sheet_source')}: {src}\n{line2} · {tr('sheet_date')}: {fmt_date(lang)}"
            has_labels = st["grid_style"] != "hidden"
            ax.annotate(textwrap.fill(footer, width=max(40, int(map_w / 0.062)), replace_whitespace=False),
                        xy=(0, 0), xycoords="axes fraction", xytext=(0, -(10 + fs * 2.8) if has_labels else -10),
                        textcoords="offset points", fontsize=max(fs - 1, 6), color=MUTED, va="top",
                        linespacing=1.4)

        for target, fmt, d in ((png, "png", dpi), (pdf, "pdf", None)):
            if target is not None:
                fig.savefig(target, format=fmt, dpi=d, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    return {"utm_epsg": utm, "projection": proj_name, "warnings": warnings, "geo": geo_export,
            "title": title, "subtitle": subtitle}


# --------------------------------------------------------------------------
# Обёртка «всё сразу»
# --------------------------------------------------------------------------
def build_map(data_paths: Any = None, config: Any = None, out_dir: str | Path | None = None,
              style: dict[str, Any] | None = None, lang: str = "ru") -> dict[str, Any]:
    cfg = config if isinstance(config, MapConfig) else MapConfig.model_validate(config or {})
    out = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="map_"))
    out.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    layers = load_layers(data_paths, warnings)
    stem = re.sub(r"[^\w\-]+", "_", Path(layers[0]["file"]).stem) or "map"
    stamp = int(time.time())
    png, pdf = out / f"{stem}_{stamp}.png", out / f"{stem}_{stamp}.pdf"
    res = render_map(layers, cfg, style, lang, png, pdf, 300)
    geojson = None
    if res["geo"] is not None:
        geojson = out / f"{stem}_{stamp}.geojson"
        res["geo"].to_file(geojson, driver="GeoJSON")
    return {"png": str(png), "pdf": str(pdf), "geojson": str(geojson) if geojson else None,
            "utm_epsg": res["utm_epsg"], "info": f"{len(layers)} layer(s)", "warnings": warnings + res["warnings"]}


if __name__ == "__main__":
    print(build_map(None, {"title": "Demo"}))
