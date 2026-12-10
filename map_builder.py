"""map_builder.py — компоновка картографического листа по любым загруженным слоям.

Берёт готовые данные пользователя (вектор: .geojson/.json/.gpkg/.kml/.zip-shapefile/.csv;
растр: .tif/.tiff) и оформляет их: заголовок, рамка, градусная сетка, масштабная
линейка, стрелка севера, условные обозначения, источник и дата.
Размер и пропорции листа подстраиваются под охват данных.

build_map(data_paths=None, config=None, out_dir=None) -> dict:
    {"png", "pdf", "geojson" | None, "utm_epsg", "info", "warnings"}
data_paths — путь, список путей или None (тогда демо-слой).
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
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib_scalebar.scalebar import ScaleBar  # noqa: E402
from shapely import wkt as shp_wkt  # noqa: E402
from shapely.geometry import Point, box, shape  # noqa: E402

from map_config import MapConfig  # noqa: E402

MAX_PX = 1800
MAX_POINTS = 500_000
INK, MUTED, RULE = "#1B2430", "#5B6573", "#C9C4BA"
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
    return re.sub(r"[_\-]+", " ", stem).strip() or "слой"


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
            raise ValueError("в CSV не найдены координаты (lon/lat, x/y, долгота/широта) или колонка WKT")
    else:
        gdf = gpd.read_file(f"zip://{path}" if ext == ".zip" else str(path))

    gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()
    if gdf.empty:
        raise ValueError("в файле нет геометрий")

    if gdf.crs is None:
        b = np.abs(gdf.total_bounds)
        if np.nanmax(b) > 360:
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


# --------------------------------------------------------------------------
# Стили слоёв
# --------------------------------------------------------------------------
def _geom_kinds(gdf: gpd.GeoDataFrame) -> pd.Series:
    def kind(t: str) -> str:
        return "point" if "Point" in t else "line" if "Line" in t else "poly" if "Polygon" in t else "other"

    return gdf.geom_type.map(kind)


def _choose_attribute(gdf: gpd.GeoDataFrame, requested: str | None) -> str | None:
    """Заданная колонка, иначе осторожный автоподбор категориальной (category/type/status…)."""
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
        low = str(c).lower()
        rank = next((i for i, h in enumerate(CAT_HINTS) if h in low), None)
        if rank is None:
            continue
        cand = (rank, n, str(c))
        if best is None or cand < best:
            best = cand
    return best[2] if best else None


def _style_by_attribute(gdf: gpd.GeoDataFrame, col: str, cfg: MapConfig, cmap):
    s = gdf[col]
    numeric = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)

    if cfg.classification_method == "categorical" or not numeric:
        top = list(s.value_counts().index[:12])
        pal = [cmap(i) for i in range(len(top))] if cmap.name in QUALITATIVE else CATEGORICAL
        cmap_map = {v: to_rgba(pal[i % len(pal)]) for i, v in enumerate(top)}
        colors, other = [], False
        for v in s:
            if pd.isna(v):
                colors.append(to_rgba(NODATA_COLOR))
            elif v in cmap_map:
                colors.append(cmap_map[v])
            else:
                colors.append(to_rgba("#a0a0a0"))
                other = True
        items = [(str(k), c) for k, c in cmap_map.items()]
        if other:
            items.append(("Прочие", to_rgba("#a0a0a0")))
        if s.isna().any():
            items.append(("Нет данных", to_rgba(NODATA_COLOR)))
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
    colors = [pal[i] if good else to_rgba(NODATA_COLOR) for i, good in zip(idx, ok)]
    if k == 1:
        items = [(f"{lo:.4g}", pal[0])]
    else:
        items = [(f"{breaks[i]:.4g} – {breaks[i + 1]:.4g}", pal[i]) for i in range(k)]
    if (~ok).any():
        items.append(("Нет данных", to_rgba(NODATA_COLOR)))
    return colors, items


def _draw_vector(ax, layer: dict[str, Any], idx: int, n_layers: int, cfg: MapConfig, cmap,
                 warnings: list[str]) -> list[dict[str, Any]]:
    gdf: gpd.GeoDataFrame = layer["gdf"]
    n = len(gdf)
    base = LAYER_COLORS[idx % len(LAYER_COLORS)]
    kinds = _geom_kinds(gdf)

    colors: list | str = base
    items: list[tuple[str, Any]] = []
    title = None
    try:
        col = _choose_attribute(gdf, cfg.value_column)
        if col:
            colors, items = _style_by_attribute(gdf, col, cfg, cmap)
            title = f"{layer['name']} · {col}" if n_layers > 1 else col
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
            sub.plot(ax=ax, color=sub_colors, edgecolor="white", linewidth=0.4 if n < 5000 else 0.15, zorder=2)
        elif kind == "line":
            sub.plot(ax=ax, color=sub_colors, linewidth=1.3 if n < 2000 else 0.6, zorder=3)
        else:
            ms = 30 if n < 300 else 14 if n < 3000 else 6
            sub.plot(ax=ax, color=sub_colors, markersize=ms, edgecolor="white", linewidth=0.3,
                     alpha=0.9, zorder=4)
    if (kinds == "other").any():
        warnings.append(f"«{layer['file']}»: объекты сложного типа (GeometryCollection) пропущены.")

    main_kind = kinds[kinds != "other"].value_counts().index[0] if (kinds != "other").any() else "poly"
    if not items:
        items = [(f"{layer['name']} ({n:,})".replace(",", " "), to_rgba(base))]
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


def _draw_raster(ax, layer: dict[str, Any], cfg: MapConfig, cmap, utm: int, extent: tuple):
    """Возвращает (блоки легенды, GeoDataFrame для экспорта | None)."""
    arr = layer["data"]
    west, south, east, north = layer["bounds"]
    ext = (west, east, south, north)

    if layer["mode"] == "rgb":
        rgb = np.nan_to_num(np.dstack([arr[0], arr[1], arr[2]]) / 255.0)
        alpha = (np.isfinite(arr).all(axis=0) & (np.nansum(arr, axis=0) > 0)).astype(float)
        ax.imshow(np.dstack([rgb, alpha]), extent=ext, origin="upper", interpolation="nearest", zorder=1)
        return [{"title": None, "kind": "poly", "items": [(f"{layer['name']} (изображение)", to_rgba("#8a8a8a"))]}], None

    band = arr[0]
    if cfg.vectorize_raster:
        thr = cfg.raster_threshold if cfg.raster_threshold is not None else float(np.nanmedian(band))
        gdf = _vectorize(band, layer["transform"], thr, utm)
        palette = {1: to_rgba(cmap(0.85)), 0: to_rgba(cmap(0.25))}
        gdf.plot(ax=ax, color=[palette[i] for i in gdf["class_id"]], edgecolor="none", zorder=1)
        total = gdf["area_km2"].sum() or 1.0
        items = []
        for cid in (1, 0):
            part = gdf[gdf["class_id"] == cid]
            if not part.empty:
                items.append((f"{part['class_label'].iloc[0]} ({part['area_km2'].sum() / total * 100:.0f}% площади)",
                              palette[cid]))
        return [{"title": layer["name"], "kind": "poly", "items": items}], gdf

    if layer["cat_vals"] is not None:
        vals = layer["cat_vals"]
        pal = [to_rgba(CATEGORICAL[i % len(CATEGORICAL)]) for i in range(len(vals))]
        img = np.zeros(band.shape + (4,), dtype=float)
        for v, c in zip(vals, pal):
            img[band == v] = c
        ax.imshow(img, extent=ext, origin="upper", interpolation="nearest", zorder=1)
        items = [(f"{v:g}", c) for v, c in zip(vals, pal)]
        return [{"title": layer["name"], "kind": "poly", "items": items}], None

    vmin, vmax = (float(v) for v in np.nanpercentile(band, [2, 98]))
    if vmin == vmax:
        vmin, vmax = float(np.nanmin(band)), float(np.nanmax(band)) + 1e-9
    cm = cmap.copy()
    cm.set_bad((1, 1, 1, 0))
    ax.imshow(np.ma.masked_invalid(band), extent=ext, origin="upper", cmap=cm, vmin=vmin, vmax=vmax,
              interpolation="nearest", zorder=1)
    return [{"title": cfg.value_column or layer["name"], "kind": "gradient",
             "cmap": cm, "vmin": vmin, "vmax": vmax, "items": []}], None


# --------------------------------------------------------------------------
# Лист: рамка, сетка, масштаб, легенда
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


def _padded_extent(bounds: tuple) -> tuple[float, float, float, float]:
    west, south, east, north = bounds
    mx = max((east - west) * 0.05, 0.005)
    my = max((north - south) * 0.05, 0.005)
    return west - mx, east + mx, south - my, north + my


def _draw_panel(leg_ax, blocks: list[dict[str, Any]], leg_w: float, leg_h: float, cfg: MapConfig) -> None:
    leg_ax.axis("off")
    y = leg_h - 0.4
    if cfg.show_north_arrow:
        cx = 0.45
        leg_ax.annotate("", xy=(cx, y), xytext=(cx, y - 0.55),
                        arrowprops=dict(arrowstyle="-|>", color=INK, lw=2, mutation_scale=18))
        leg_ax.text(cx, y + 0.04, "N", ha="center", va="bottom", fontsize=14, fontweight="bold",
                    color=INK, family="DejaVu Serif")
    y -= 0.95

    if cfg.show_legend and blocks:
        leg_ax.text(0.05, y, "УСЛОВНЫЕ ОБОЗНАЧЕНИЯ", fontsize=8, fontweight="bold", color=MUTED, va="center")
        y -= 0.14
        leg_ax.plot([0.05, leg_w - 0.1], [y, y], color=RULE, lw=0.8)
        y -= 0.28

        rows = 0.0
        for b in blocks:
            rows += (1.2 if b.get("title") else 0) + (3.2 if b["kind"] == "gradient" else len(b["items"])) + 0.5
        step = min(0.27, max(0.15, (y - 0.15) / max(rows, 1)))

        for b in blocks:
            if b.get("title"):
                leg_ax.text(0.05, y, textwrap.shorten(str(b["title"]), 34, placeholder="…"),
                            fontsize=8.5, fontweight="bold", color=INK, va="center")
                y -= step * 1.2
            if b["kind"] == "gradient":
                grad = np.linspace(0, 1, 256)[None, :]
                leg_ax.imshow(grad, extent=(0.1, leg_w - 0.5, y - 0.2, y), aspect="auto",
                              cmap=b["cmap"], zorder=1)
                leg_ax.add_patch(Rectangle((0.1, y - 0.2), leg_w - 0.6, 0.2, fill=False, ec=MUTED, lw=0.6))
                leg_ax.text(0.1, y - 0.3, f"{b['vmin']:.4g}", fontsize=8, color=INK, va="top")
                leg_ax.text(leg_w - 0.5, y - 0.3, f"{b['vmax']:.4g}", fontsize=8, color=INK, va="top", ha="right")
                y -= 0.75
            else:
                for label, color in b["items"]:
                    if b["kind"] == "point":
                        leg_ax.scatter([0.27], [y], s=34, color=[color], edgecolors="white", linewidths=0.4, zorder=3)
                    elif b["kind"] == "line":
                        leg_ax.plot([0.1, 0.44], [y, y], color=color, lw=2.2, solid_capstyle="round")
                    else:
                        leg_ax.add_patch(Rectangle((0.1, y - 0.075), 0.34, 0.15, fc=color, ec=MUTED, lw=0.5))
                    leg_ax.text(0.58, y, textwrap.shorten(label, 30, placeholder="…"), fontsize=8.5,
                                color=INK, va="center")
                    y -= step
            y -= step * 0.5

    leg_ax.set_xlim(0, leg_w)
    leg_ax.set_ylim(0, leg_h)
    leg_ax.set_aspect("auto")


def _decorate(ax, bounds: tuple, cfg: MapConfig, utm: int, title: str, subtitle: str, footer: str,
              map_w: float) -> None:
    x0, x1, y0, y1 = _padded_extent(bounds)
    lon0, lat0 = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect(1 / np.cos(np.radians(min(max(lat0, -80), 80))))
    ax.set_facecolor("#F3F5F7")
    for sp in ax.spines.values():
        sp.set_linewidth(1.3)
        sp.set_edgecolor(INK)

    if cfg.show_graticule:
        sx, sy = _nice_step(x1 - x0), _nice_step(y1 - y0)
        ax.set_xticks(np.arange(np.ceil(x0 / sx) * sx, x1 + 1e-9, sx))
        ax.set_yticks(np.arange(np.ceil(y0 / sy) * sy, y1 + 1e-9, sy))
        ax.xaxis.set_major_formatter(plt.FuncFormatter(_fmt_lon))
        ax.yaxis.set_major_formatter(plt.FuncFormatter(_fmt_lat))
        ax.tick_params(labelsize=8, colors=MUTED, length=3)
        ax.grid(True, linestyle="--", linewidth=0.4, color="#9AA3AD", alpha=0.7)
        ax.set_axisbelow(True)
    else:
        ax.set_xticks([])
        ax.set_yticks([])

    if cfg.show_scalebar:
        ax.add_artist(ScaleBar(_meters_per_degree_lon(lon0, lat0, utm), "m", location="lower left",
                               length_fraction=0.22, box_alpha=0.85, border_pad=0.6))

    wrapped = textwrap.fill(title, width=max(30, int(map_w * 6.0)))
    lines = wrapped.count("\n") + 1
    ax.set_title(wrapped, loc="left", fontsize=17, fontweight="bold", family="DejaVu Serif", color=INK,
                 pad=14 + 22 * (lines - 1) + (16 if subtitle else 0))
    if subtitle:
        ax.text(0, 1.012, textwrap.shorten(subtitle, 150, placeholder="…"), transform=ax.transAxes,
                fontsize=10, color=MUTED, va="bottom")
    ax.annotate(textwrap.fill(footer, width=max(40, int(map_w / 0.062))), xy=(0, 0), xycoords="axes fraction",
                xytext=(0, -34 if cfg.show_graticule else -10), textcoords="offset points",
                fontsize=7.5, color=MUTED, va="top", linespacing=1.4)


# --------------------------------------------------------------------------
# Публичная функция
# --------------------------------------------------------------------------
def build_map(data_paths: Any = None, config: Any = None, out_dir: str | Path | None = None) -> dict[str, Any]:
    cfg = config if isinstance(config, MapConfig) else MapConfig.model_validate(config or {})
    if data_paths is None:
        paths: list[Path] = []
    elif isinstance(data_paths, (str, Path)):
        paths = [Path(data_paths)]
    else:
        paths = [Path(p) for p in data_paths]

    warnings: list[str] = []
    out = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="map_"))
    out.mkdir(parents=True, exist_ok=True)

    layers: list[dict[str, Any]] = []
    if not paths:
        gdf = make_demo_gdf()
        layers.append({"kind": "vector", "name": "Демо-слой", "file": "demo", "gdf": gdf,
                       "bounds": tuple(float(v) for v in gdf.total_bounds)})
    else:
        for p in paths:
            try:
                layers.append(_load_layer(p, warnings))
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"«{p.name}»: не удалось прочитать ({type(exc).__name__}: {exc})")
        if not layers:
            raise ValueError("Ни один файл не удалось прочитать. " + " ".join(warnings))

    west = min(l["bounds"][0] for l in layers)
    south = min(l["bounds"][1] for l in layers)
    east = max(l["bounds"][2] for l in layers)
    north = max(l["bounds"][3] for l in layers)
    bounds = (west, south, east, north)
    lon0, lat0 = (west + east) / 2, (south + north) / 2
    utm = _utm_epsg(lon0, lat0)

    # --- размеры листа по пропорциям данных
    x0, x1, y0, y1 = _padded_extent(bounds)
    ratio = (x1 - x0) * np.cos(np.radians(min(max(lat0, -80), 80))) / (y1 - y0)
    ratio = min(max(ratio, 0.25), 5.0)
    map_w, map_h = (9.0, 9.0 / ratio) if ratio >= 1 else (9.0 * ratio, 9.0)
    has_panel = cfg.show_legend or cfg.show_north_arrow
    lm, gap, tm, bm = 0.95, 0.35, 1.0, 1.1
    leg_w = 2.8 if has_panel else 0.0
    leg_h = max(map_h, 5.0)
    fig_w = lm + map_w + (gap + leg_w if has_panel else 0.0) + 0.2
    fig_h = bm + max(map_h, leg_h if has_panel else 0) + tm

    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="white")
    ax = fig.add_axes([lm / fig_w, (fig_h - tm - map_h) / fig_h, map_w / fig_w, map_h / fig_h])
    ax.set_anchor("NW")
    leg_ax = None
    if has_panel:
        leg_ax = fig.add_axes([(lm + map_w + gap) / fig_w, (fig_h - tm - leg_h) / fig_h, leg_w / fig_w, leg_h / fig_h])

    # --- слои: растры снизу, затем полигоны, линии, точки
    from matplotlib import colormaps

    try:
        cmap = plt.get_cmap(cfg.cmap)
    except ValueError:
        cmap = colormaps["viridis"]
        warnings.append(f"Палитра «{cfg.cmap}» не найдена — использована viridis.")

    blocks: list[dict[str, Any]] = []
    geo_export = None
    rasters = [l for l in layers if l["kind"] == "raster"]
    vectors = [l for l in layers if l["kind"] == "vector"]
    order = {"poly": 0, "line": 1, "point": 2}
    vectors.sort(key=lambda l: min((order.get(k, 3) for k in set(_geom_kinds(l["gdf"]))), default=3))

    for l in rasters:
        try:
            b, g = _draw_raster(ax, l, cfg, cmap, utm, bounds)
            blocks += b
            geo_export = g if g is not None else geo_export
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"«{l['file']}»: растр не отрисован ({type(exc).__name__}: {exc})")
    for i, l in enumerate(vectors):
        blocks += _draw_vector(ax, l, i, len(vectors), cfg, cmap, warnings)

    # --- оформление
    names = [l["file"] for l in layers]
    title = cfg.title if cfg.title and cfg.title != GENERIC_TITLE else (
        layers[0]["name"].capitalize() if len(layers) == 1 else "Компоновка карты")
    parts = []
    for l in layers:
        if l["kind"] == "vector":
            parts.append(f"{l['name']}: {len(l['gdf']):,} объектов".replace(",", " "))
        else:
            parts.append(f"{l['name']}: растр")
    subtitle = cfg.subtitle or " · ".join(parts)
    note = " · масштаб приблизителен (охват шире одной зоны UTM)" if (east - west) > 6 else ""
    footer = (f"Источник данных: {', '.join(names) if paths else 'демонстрационные данные'}\n"
              f"Отображение: WGS 84 (EPSG:4326) · Масштаб и площади: UTM (EPSG:{utm}){note} · "
              f"Дата: {time.strftime('%d.%m.%Y')}")
    _decorate(ax, bounds, cfg, utm, title, subtitle, footer, map_w)
    if leg_ax is not None:
        _draw_panel(leg_ax, blocks, leg_w, leg_h, cfg)

    stem = re.sub(r"[^\w\-]+", "_", Path(paths[0]).stem) if paths else "demo"
    stamp = int(time.time())
    png, pdf = out / f"{stem}_{stamp}.png", out / f"{stem}_{stamp}.pdf"
    try:
        fig.savefig(png, dpi=300, bbox_inches="tight", facecolor="white")
        fig.savefig(pdf, bbox_inches="tight", facecolor="white")
    finally:
        plt.close(fig)

    geojson = None
    if geo_export is not None:
        geojson = out / f"{stem}_{stamp}.geojson"
        geo_export.to_file(geojson, driver="GeoJSON")

    info = f"Слоёв: {len(layers)} ({'; '.join(parts)})."
    return {"png": str(png), "pdf": str(pdf), "geojson": str(geojson) if geojson else None,
            "utm_epsg": utm, "info": info, "warnings": warnings}


if __name__ == "__main__":
    print(build_map(None, {"title": "Демо"}))
