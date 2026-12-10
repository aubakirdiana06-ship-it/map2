# Полный код проекта «Картографическая компоновка»

Сохраните каждый блок в файл с указанным именем (`.streamlit/config.toml` — в подпапке `.streamlit` в корне репозитория). Запуск: `pip install -r requirements.txt`, затем `streamlit run app.py`.

## requirements.txt

```text
streamlit
geopandas
shapely
rasterio
matplotlib
matplotlib-scalebar
pypdf
python-docx
google-genai
pydantic
```

## .streamlit/config.toml

```toml
[server]
maxUploadSize = 2000
maxMessageSize = 2000

[theme]
base = "light"
primaryColor = "#1F3A5F"
backgroundColor = "#FBFAF7"
secondaryBackgroundColor = "#F1EEE8"
textColor = "#1B2430"
```

## app.py

```python
"""app.py — Streamlit-интерфейс: данные и описание -> картографическая компоновка."""
import tempfile
from pathlib import Path

import streamlit as st

# --- подключение модулей (с заглушками, если модуль ещё не создан) -----------
IMPORT_ERRORS = []

try:
    from prompt_builder import build_prompt_ex, inspect_file
except ImportError as _e:
    IMPORT_ERRORS.append(f"prompt_builder: {_e}")

    def build_prompt_ex(text, paths=None, use_ai=True):
        return {"prompt": f"Тема: {text}", "source": "stub", "warning": "prompt_builder.py не найден — заглушка."}

    def inspect_file(path):
        return {"name": Path(path).name, "kind": "unknown"}

try:
    from map_config import build_map_config_ex
except ImportError as _e:
    IMPORT_ERRORS.append(f"map_config: {_e}")
    build_map_config_ex = None

try:
    from map_builder import build_map
except ImportError as _e:
    IMPORT_ERRORS.append(f"map_builder: {_e}")
    build_map = None

DATA_EXTS = {".geojson", ".json", ".zip", ".shp", ".gpkg", ".kml", ".csv", ".tif", ".tiff"}
UPLOAD_TYPES = ["geojson", "json", "zip", "gpkg", "kml", "csv", "tif", "tiff", "txt", "md", "pdf", "docx"]

st.set_page_config(page_title="Картографическая компоновка", page_icon="🧭", layout="centered")

# ------------------------------- оформление ----------------------------------
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@500;600&family=Inter:wght@400;500;600&display=swap');

html, body, .stApp, [data-testid="stAppViewContainer"] { background: #FBFAF7; color: #1B2430; }
.stApp, .stApp p, .stApp label, .stApp li, .stApp span, .stApp textarea, .stApp input {
    font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif;
}
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer { visibility: hidden; }
.block-container { max-width: 960px; padding-top: 3.2rem; padding-bottom: 4rem; }

/* шапка */
.hero { border-bottom: 1px solid #D9D4CA; padding-bottom: 1.4rem; margin-bottom: 1.2rem; }
.hero .eyebrow { font-size: .72rem; letter-spacing: .16em; text-transform: uppercase; color: #8A7A5A; font-weight: 600; }
.hero h1 { font-family: 'Source Serif 4', Georgia, serif; font-weight: 600; font-size: 2.3rem;
           line-height: 1.15; margin: .35rem 0 .6rem 0; color: #1F3A5F; letter-spacing: -.01em; }
.hero p { color: #5B6573; font-size: .98rem; max-width: 640px; margin: 0; line-height: 1.55; }

/* вкладки */
[data-baseweb="tab-list"] { gap: 1.6rem; }
button[data-baseweb="tab"] { padding: .6rem 0; background: transparent; }
button[data-baseweb="tab"] p { font-size: .8rem; letter-spacing: .07em; text-transform: uppercase;
                               font-weight: 600; color: #7A8493; }
button[data-baseweb="tab"][aria-selected="true"] p { color: #1F3A5F; }
[data-baseweb="tab-highlight"] { background-color: #1F3A5F; height: 2px; }
[data-baseweb="tab-border"] { background-color: #D9D4CA; }

/* подписи и заголовки секций */
.stApp label p { font-size: .78rem; font-weight: 600; letter-spacing: .04em; color: #3A4552; }
.section { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.25rem; font-weight: 600;
           color: #1B2430; margin: 1.4rem 0 .2rem 0; }
.hint { color: #6B7480; font-size: .86rem; margin: 0 0 .9rem 0; line-height: 1.5; }

/* поля */
.stTextArea textarea, .stTextInput input { background: #FFFFFF; border: 1px solid #D9D4CA; border-radius: 2px; }
.stTextArea textarea:focus { border-color: #1F3A5F; box-shadow: none; }
[data-baseweb="select"] > div { background: #FFFFFF; border: 1px solid #D9D4CA; border-radius: 2px; }
[data-testid="stFileUploaderDropzone"] { background: #FFFFFF; border: 1px dashed #B9B2A4; border-radius: 2px; }

/* кнопки */
.stButton > button, .stDownloadButton > button {
    border-radius: 2px; border: 1px solid #1F3A5F; background: #FFFFFF; color: #1F3A5F;
    font-weight: 500; font-size: .88rem; letter-spacing: .02em; padding: .55rem 1.4rem; box-shadow: none;
}
.stButton > button:hover, .stDownloadButton > button:hover { background: #1F3A5F; color: #FFFFFF; border-color: #1F3A5F; }
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"] {
    background: #1F3A5F; color: #FFFFFF; }
.stButton > button[kind="primary"]:hover, .stButton > button[data-testid="stBaseButton-primary"]:hover {
    background: #162B47; border-color: #162B47; }

/* уведомления, раскрывающиеся блоки, изображение */
[data-testid="stAlert"] { border-radius: 2px; }
[data-testid="stExpander"] { border: 1px solid #E4DFD5; border-radius: 2px; background: #FFFFFF; }
[data-testid="stImage"] img { border: 1px solid #D9D4CA; background: #FFFFFF; }
.caption { color: #6B7480; font-size: .82rem; margin-top: .4rem; }
hr { border-color: #E4DFD5; }
</style>
<div class="hero">
  <div class="eyebrow">Картографическая компоновка</div>
  <h1>Лист карты из ваших данных</h1>
  <p>Загрузите готовый слой — вектор или растр. Приложение оформит его в картографический лист:
  заголовок, рамка, градусная сетка, масштабная линейка, стрелка севера и условные обозначения.</p>
</div>
""",
    unsafe_allow_html=True,
)

if IMPORT_ERRORS:
    st.error(
        "Не удалось подключить модули (проверьте, что файлы лежат в корне репозитория рядом с app.py, "
        "а библиотеки есть в requirements.txt):\n\n" + "\n\n".join(IMPORT_ERRORS)
    )

st.session_state.setdefault("prompt_text", "")
st.session_state.setdefault("map_prompt", "")


def save_uploads(files) -> dict[str, Path]:
    folder = Path(st.session_state.setdefault("upload_dir", tempfile.mkdtemp(prefix="mapapp_")))
    saved = {}
    for f in files or []:
        p = folder / f.name
        if not p.exists() or p.stat().st_size != f.size:
            p.write_bytes(f.getbuffer())
        saved[f.name] = p
    return saved


def summarize(paths: list[Path]) -> dict:
    """Сводка по колонкам выбранных слоёв для настройки карты."""
    summary = {"kind": "", "columns": [], "numeric_columns": [], "text_columns": []}
    for p in paths:
        inf = inspect_file(p)
        summary["kind"] = summary["kind"] or inf.get("kind", "")
        for key, src in (("columns", "columns"), ("numeric_columns", "numeric"), ("text_columns", "text_cols")):
            vals = inf.get(src, [])
            for c in (vals if isinstance(vals, list) else list(vals)):
                if c not in summary[key]:
                    summary[key].append(c)
    return summary


def show_image(path: str) -> None:
    try:
        st.image(path, width="stretch")
    except Exception:  # noqa: BLE001 — старые версии Streamlit
        st.image(path, use_container_width=True)


tab1, tab2 = st.tabs(["1. Промпт и файлы", "2. Сборка карты"])

# ------------------------------- Вкладка 1 -----------------------------------
with tab1:
    st.markdown('<div class="section">Данные и описание</div>'
                '<p class="hint">Файлы подойдут любые: GeoJSON, Shapefile (.zip), GeoPackage, KML, CSV с координатами, '
                'GeoTIFF. Описание необязательно — оно помогает подобрать заголовок, палитру и оформление.</p>',
                unsafe_allow_html=True)
    topic = st.text_area("Тема или задача карты", key="topic", height=90,
                         placeholder="Например: железные дороги Казахстана")
    files = st.file_uploader("Файлы данных и документы", type=UPLOAD_TYPES,
                             accept_multiple_files=True, key="uploads")
    saved = save_uploads(files)
    st.session_state["saved_files"] = saved
    use_ai = st.checkbox("Использовать Gemini (если задан GEMINI_API_KEY)", value=True, key="use_ai")

    if st.button("Сгенерировать промпт"):
        with st.spinner("Собираю промпт…"):
            res = build_prompt_ex(topic, list(saved.values()), use_ai)
        st.session_state["prompt_text"] = res["prompt"]
        if res.get("warning"):
            st.warning(res["warning"])

    st.text_area("Сгенерированный промпт", key="prompt_text", height=300)

    if st.button("Передать во вкладку 2"):
        st.session_state["map_prompt"] = st.session_state.get("prompt_text", "")
        st.success("Промпт передан. Откройте вкладку «2. Сборка карты».")

# ------------------------------- Вкладка 2 -----------------------------------
with tab2:
    saved = st.session_state.get("saved_files", {})
    data_names = [n for n, p in saved.items() if p.suffix.lower() in DATA_EXTS]

    st.markdown('<div class="section">Компоновка листа</div>'
                '<p class="hint">Выберите слои — они будут наложены на один лист. '
                'Промпт можно не заполнять: заголовок и оформление подберутся по данным.</p>',
                unsafe_allow_html=True)

    prompt = st.text_area("Описание карты (необязательно)", key="map_prompt", height=150)

    if data_names:
        chosen = st.multiselect("Слои для компоновки", data_names, default=data_names)
    else:
        chosen = []
        st.info("Файлы не загружены — будет построен демонстрационный лист. "
                "Загрузите данные во вкладке «1. Промпт и файлы».")

    if st.button("Построить карту", type="primary"):
        if build_map is None or build_map_config_ex is None:
            st.error("Модули map_builder.py / map_config.py не найдены.")
        elif data_names and not chosen:
            st.warning("Выберите хотя бы один слой.")
        else:
            try:
                paths = [saved[n] for n in chosen]
                with st.spinner("Выполняю компоновку…"):
                    cfg_res = build_map_config_ex(prompt or "", summarize(paths), st.session_state.get("use_ai", True))
                    cfg = cfg_res["config"]
                    result = build_map([str(p) for p in paths] or None, cfg)
                st.session_state["map_result"] = {**result, "config": cfg.model_dump(),
                                                  "cfg_warning": cfg_res["warning"]}
            except Exception as exc:  # noqa: BLE001
                st.session_state.pop("map_result", None)
                st.error(f"Не удалось построить карту: {type(exc).__name__}: {exc}")

    res = st.session_state.get("map_result")
    if res:
        st.markdown("---")
        for w in [res.get("cfg_warning"), *res.get("warnings", [])]:
            if w:
                st.warning(w)
        show_image(res["png"])
        st.markdown(f'<div class="caption">{res["info"]} Проекция расчётов масштаба: EPSG:{res["utm_epsg"]}.</div>',
                    unsafe_allow_html=True)
        with st.expander("Параметры оформления"):
            st.json(res["config"])
        c1, c2, c3 = st.columns(3)
        c1.download_button("Скачать PNG (300 DPI)", Path(res["png"]).read_bytes(), "map.png", "image/png")
        c2.download_button("Скачать PDF", Path(res["pdf"]).read_bytes(), "map.pdf", "application/pdf")
        if res.get("geojson"):
            c3.download_button("Скачать GeoJSON", Path(res["geojson"]).read_bytes(), "map.geojson",
                               "application/geo+json")
    else:
        st.markdown('<p class="hint">Здесь появится готовый лист и кнопки скачивания.</p>', unsafe_allow_html=True)
```

## prompt_builder.py

```python
"""prompt_builder.py — сборка подробного картографического промпта.

Публичный API:
    build_prompt(user_text, file_paths=None, use_ai=True) -> str
    build_prompt_ex(user_text, file_paths=None, use_ai=True) -> dict
        {"prompt": str, "source": "gemini" | "fallback", "warning": str | None}
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Iterable

MODEL_NAME = "gemini-2.5-flash"
MAX_DOC_CHARS = 2500
VECTOR_EXTS = {".geojson", ".json", ".shp", ".gpkg", ".zip"}
RASTER_EXTS = {".tif", ".tiff"}
DOC_EXTS = {".txt", ".md", ".pdf", ".docx"}

SYSTEM_INSTRUCTION = (
    "Ты — опытный картограф и ГИС-аналитик. Составь подробный, чёткий промпт "
    "(на русском языке) для автоматической сборки карты на Python "
    "(geopandas, rasterio, matplotlib, matplotlib-scalebar). Промпт должен "
    "содержать разделы: заголовок карты; целевой показатель/слой; логика "
    "классификации и пороги; цветовая палитра; проекция (при необходимости UTM "
    "для точного масштаба); координатная/градусная сетка; легенда; масштабная "
    "линейка (scale bar); стрелка севера (north arrow); источники и подпись. "
    "Опирайся только на переданные данные, не выдумывай колонки и значения. "
    "Верни только текст промпта без вступлений."
)


# --------------------------------------------------------------------------
# Ключ API
# --------------------------------------------------------------------------
def _get_api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key
    try:
        import streamlit as st

        return st.secrets.get("GEMINI_API_KEY")  # type: ignore[no-any-return]
    except Exception:
        return None


# --------------------------------------------------------------------------
# Чтение документов
# --------------------------------------------------------------------------
def read_document(path: Path, limit: int = MAX_DOC_CHARS) -> tuple[str, str | None]:
    """Возвращает (выдержка, пометка_об_ошибке). Никогда не падает."""
    ext = path.suffix.lower()
    try:
        if ext in {".txt", ".md"}:
            raw = path.read_bytes()
            for enc in ("utf-8-sig", "utf-8", "cp1251"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                text = raw.decode("utf-8", errors="ignore")
        elif ext == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return "", "pypdf не установлен — PDF пропущен"
            reader = PdfReader(str(path))
            parts: list[str] = []
            for page in reader.pages[:10]:
                parts.append(page.extract_text() or "")
                if sum(map(len, parts)) >= limit:
                    break
            text = "\n".join(parts)
        elif ext == ".docx":
            try:
                from docx import Document
            except ImportError:
                return "", "python-docx не установлен — DOCX пропущен"
            doc = Document(str(path))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        else:
            return "", "неподдерживаемый тип документа"
    except Exception as exc:  # noqa: BLE001
        return "", f"не удалось прочитать ({type(exc).__name__})"

    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "", "файл пуст или текст не извлечён"
    return text[:limit] + ("…" if len(text) > limit else ""), None


# --------------------------------------------------------------------------
# Анализ данных
# --------------------------------------------------------------------------
def _num_stats(values: Any) -> dict[str, float] | None:
    import numpy as np

    arr = np.asarray(values, dtype="float64")
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return None
    q = np.quantile(arr, [0.2, 0.4, 0.6, 0.8])
    return {
        "min": float(arr.min()),
        "max": float(arr.max()),
        "mean": float(arr.mean()),
        "q": [float(x) for x in q],
    }


def _is_id_like(name: str) -> bool:
    return bool(re.search(r"(^|_)(id|fid|oid|objectid|gid|code|index)(_|$)", name.lower()))


def _inspect_vector(path: Path) -> dict[str, Any]:
    import geopandas as gpd

    src = f"zip://{path}" if path.suffix.lower() == ".zip" else str(path)
    gdf = gpd.read_file(src)
    info: dict[str, Any] = {
        "kind": "vector",
        "rows": len(gdf),
        "crs": str(gdf.crs) if gdf.crs else "не задана",
        "geom": ", ".join(sorted({str(g) for g in gdf.geom_type.dropna().unique()})),
        "columns": [c for c in gdf.columns if c != gdf.geometry.name],
        "numeric": {},
        "text_cols": [],
        "bbox": None,
    }
    try:
        g84 = gdf.to_crs(4326) if gdf.crs else gdf
        info["bbox"] = tuple(float(v) for v in g84.total_bounds)
    except Exception:  # noqa: BLE001
        pass
    for col in info["columns"]:
        s = gdf[col]
        if str(s.dtype).startswith(("int", "float", "Int", "Float")):
            st = _num_stats(s.dropna().values)
            if st:
                info["numeric"][col] = st
        elif str(s.dtype) == "object":
            info["text_cols"].append(col)
    return info


def _inspect_csv(path: Path) -> dict[str, Any]:
    import pandas as pd

    df = pd.read_csv(path, sep=None, engine="python", nrows=20000)
    info: dict[str, Any] = {
        "kind": "table",
        "rows": len(df),
        "columns": list(df.columns),
        "numeric": {},
        "text_cols": [],
        "bbox": None,
    }
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            st = _num_stats(df[col].dropna().values)
            if st:
                info["numeric"][col] = st
        else:
            info["text_cols"].append(col)
    lat = next((c for c in df.columns if re.fullmatch(r"(?i)lat|latitude|y|широта", str(c))), None)
    lon = next((c for c in df.columns if re.fullmatch(r"(?i)lon|lng|long|longitude|x|долгота", str(c))), None)
    if lat and lon:
        info["latlon"] = (lat, lon)
        try:
            info["bbox"] = (
                float(df[lon].min()), float(df[lat].min()),
                float(df[lon].max()), float(df[lat].max()),
            )
        except Exception:  # noqa: BLE001
            pass
    return info


def _inspect_raster(path: Path) -> dict[str, Any]:
    import rasterio

    with rasterio.open(path) as ds:
        info: dict[str, Any] = {
            "kind": "raster",
            "size": f"{ds.width}×{ds.height}",
            "bands": ds.count,
            "dtype": ds.dtypes[0],
            "crs": str(ds.crs) if ds.crs else "не задана",
            "res": tuple(round(abs(r), 6) for r in ds.res),
            "nodata": ds.nodata,
            "bbox": None,
            "stats": None,
        }
        try:
            if ds.crs:
                from rasterio.warp import transform_bounds

                info["bbox"] = tuple(transform_bounds(ds.crs, "EPSG:4326", *ds.bounds))
            else:
                info["bbox"] = tuple(ds.bounds)
        except Exception:  # noqa: BLE001
            pass
        try:
            arr = ds.read(
                1,
                out_shape=(min(ds.height, 512), min(ds.width, 512)),
                masked=True,
            )
            info["stats"] = _num_stats(arr.compressed())
        except Exception:  # noqa: BLE001
            pass
    return info


def inspect_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    info: dict[str, Any] = {"name": p.name, "kind": "unknown", "note": None}
    ext = p.suffix.lower()
    try:
        if ext in VECTOR_EXTS:
            info.update(_inspect_vector(p))
        elif ext == ".csv":
            info.update(_inspect_csv(p))
        elif ext in RASTER_EXTS:
            info.update(_inspect_raster(p))
        elif ext in DOC_EXTS:
            text, note = read_document(p)
            info.update(kind="document", text=text, note=note)
        else:
            info["note"] = "неизвестный формат, файл пропущен"
    except ImportError as exc:
        info["note"] = f"не хватает библиотеки: {exc.name}"
    except Exception as exc:  # noqa: BLE001
        info["note"] = f"не удалось прочитать ({type(exc).__name__}: {str(exc)[:80]})"
    return info


# --------------------------------------------------------------------------
# Картографические правила
# --------------------------------------------------------------------------
def recommend_projection(bbox: tuple[float, float, float, float] | None) -> str:
    if not bbox:
        return (
            "Охват неизвестен: использовать проекцию, подходящую под охват данных. "
            "Для территории в пределах одной 6° зоны — подходящую UTM (WGS 84 / UTM, "
            "EPSG:326xx для севера, 327xx для юга); для региона — Albers Equal Area "
            "или Lambert Conformal Conic; для мира — Equal Earth (EPSG:8857). "
            "Web Mercator (EPSG:3857) не применять для измерения площадей и расстояний."
        )
    minx, miny, maxx, maxy = bbox
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    width, height = maxx - minx, maxy - miny
    zone = int((cx + 180) // 6) + 1
    zone = max(1, min(60, zone))
    if abs(cy) >= 75:
        return "Полярная стереографическая проекция (EPSG:3413 для Арктики, EPSG:3031 для Антарктики)."
    if width <= 6:
        epsg = (32600 if cy >= 0 else 32700) + zone
        return (
            f"WGS 84 / UTM зона {zone}{'N' if cy >= 0 else 'S'} (EPSG:{epsg}) — охват "
            f"≈{width:.1f}° по долготе укладывается в одну зону, что даёт точный "
            "метрический масштаб; расстояния в метрах/километрах."
        )
    if width <= 30:
        p1 = miny + height / 6
        p2 = maxy - height / 6
        return (
            f"Albers Equal Area (равновеликая) с центральным меридианом {cx:.1f}° и "
            f"стандартными параллелями {p1:.1f}° и {p2:.1f}° (широта центра {cy:.1f}°). "
            "Охват шире одной UTM-зоны, поэтому UTM даст искажения на краях; для "
            "локальных врезок можно использовать UTM зоны "
            f"{zone}."
        )
    return "Equal Earth (EPSG:8857) для обзорной карты крупного региона/мира; для площадей — равновеликая проекция."


def recommend_grid_step(bbox: tuple[float, float, float, float] | None) -> str:
    if not bbox:
        return "шаг подобрать так, чтобы на карте было 4–6 линий по каждой оси"
    span = max(bbox[2] - bbox[0], bbox[3] - bbox[1], 1e-6)
    steps = [0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30]
    step = min(steps, key=lambda s: abs(span / s - 5))
    return f"{step}° (≈{span / step:.0f} линий по большей оси)"


PALETTES = [
    (r"температур|жар|тепл|климат", "RdYlBu_r (дивергентная, холодное→тёплое)", True),
    (r"осадк|вод|влажн|река|озер|гидро", "Blues (последовательная)", False),
    (r"ndvi|растит|лес|зелен|урожай|сельск", "YlGn (последовательная)", False),
    (r"населен|плотност|город|урбан|застрой", "YlOrRd (последовательная)", False),
    (r"высот|рельеф|dem|уклон", "terrain / cividis (гипсометрическая)", False),
    (r"загрязн|pm2|выброс|риск|опасн", "OrRd / Reds (последовательная)", False),
    (r"изменени|разниц|аномал|динамик", "RdBu (дивергентная с центром в нуле)", True),
]


def choose_palette(topic: str, stats: dict | None) -> str:
    low = topic.lower()
    for pattern, palette, _div in PALETTES:
        if re.search(pattern, low):
            return palette
    if stats and stats["min"] < 0 < stats["max"]:
        return "RdBu (дивергентная с центром в нуле)"
    return "viridis (перцептивно равномерная, безопасна для дальтоников)"


def pick_target(infos: list[dict[str, Any]], topic: str) -> tuple[str | None, str | None, dict | None]:
    """Возвращает (имя_файла, колонка/«растр», статистика)."""
    topic_l = topic.lower()
    best: tuple[int, str, str, dict] | None = None
    for inf in infos:
        if inf.get("kind") in {"vector", "table"}:
            for col, st in inf.get("numeric", {}).items():
                if _is_id_like(col) or re.fullmatch(r"(?i)lat|lon|lng|x|y|latitude|longitude", col):
                    continue
                score = 2 if col.lower() in topic_l else 1
                if best is None or score > best[0]:
                    best = (score, inf["name"], col, st)
    if best:
        return best[1], best[2], best[3]
    for inf in infos:
        if inf.get("kind") == "raster":
            return inf["name"], "значения растра (band 1)", inf.get("stats")
    return None, None, None


def _fmt(v: float) -> str:
    return f"{v:.4g}"


def _classification_text(stats: dict | None) -> str:
    if not stats:
        return (
            "5 классов по квантилям (или естественным разрывам Фишера–Дженкса при "
            "выраженной асимметрии); пороги вычислить по данным, указать их в легенде; "
            "NoData/пропуски — отдельный серый класс."
        )
    br = [stats["min"], *stats["q"], stats["max"]]
    parts = [f"{_fmt(br[i])} – {_fmt(br[i + 1])}" for i in range(5)]
    return (
        "5 классов по квантилям (равное число объектов/пикселей в классе). Ориентировочные "
        "пороги: " + "; ".join(parts) + f". Среднее ≈ {_fmt(stats['mean'])}. При сильной "
        "асимметрии заменить на естественные разрывы (Jenks) или логарифмическую шкалу. "
        "NoData/пропуски — отдельный серый класс «нет данных»."
    )


def _data_summary(infos: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    for inf in infos:
        k, n = inf.get("kind"), inf["name"]
        if k == "vector":
            cols = ", ".join(map(str, inf["columns"][:15])) or "—"
            lines.append(
                f"- Вектор «{n}»: {inf['rows']} объектов, геометрия: {inf['geom'] or '—'}, "
                f"CRS: {inf['crs']}; колонки: {cols}."
            )
        elif k == "table":
            cols = ", ".join(map(str, inf["columns"][:15]))
            ll = inf.get("latlon")
            geo = f"; координаты: {ll[0]}/{ll[1]}" if ll else "; координатных колонок не найдено"
            lines.append(f"- Таблица «{n}»: {inf['rows']} строк; колонки: {cols}{geo}.")
        elif k == "raster":
            st = inf.get("stats")
            s = f"; значения {_fmt(st['min'])}…{_fmt(st['max'])}" if st else ""
            lines.append(
                f"- Растр «{n}»: {inf['size']} px, каналов {inf['bands']}, тип {inf['dtype']}, "
                f"CRS {inf['crs']}, размер пикселя {inf['res']}, NoData={inf['nodata']}{s}."
            )
        elif k == "document":
            if inf.get("text"):
                lines.append(f"- Документ «{n}», выдержка: {inf['text']}")
        if inf.get("note"):
            lines.append(f"  ⚠ «{n}»: {inf['note']}.")
    return lines


# --------------------------------------------------------------------------
# Сборка промпта (fallback по правилам)
# --------------------------------------------------------------------------
def _combined_bbox(infos: list[dict[str, Any]]) -> tuple[float, float, float, float] | None:
    boxes = [i["bbox"] for i in infos if i.get("bbox")]
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes), min(b[1] for b in boxes),
        max(b[2] for b in boxes), max(b[3] for b in boxes),
    )


def _requirements_block(topic: str, infos: list[dict[str, Any]]) -> str:
    bbox = _combined_bbox(infos)
    file_name, target, stats = pick_target(infos, topic)
    target_text = (
        f"столбец/слой «{target}» из файла «{file_name}»"
        if target
        else "основной числовой показатель из данных (определить по колонкам; если нет — показать геометрию слоёв)"
    )
    title = topic.strip().rstrip(".") or "Тематическая карта"
    return "\n".join([
        f"1. Заголовок: «{title}»; подзаголовок — территория, период и единицы измерения.",
        f"2. Целевой показатель/слой: {target_text}.",
        f"3. Классификация и пороги: {_classification_text(stats)}",
        f"4. Цветовая палитра: {choose_palette(topic, stats)}; порядок цветов от меньших "
        "значений к большим, контрастные границы, пригодность для печати и дальтоников.",
        f"5. Проекция: {recommend_projection(bbox)} Все слои перепроецировать в одну CRS.",
        f"6. Координатная/градусная сетка: подписанная градусная сетка (graticule) с шагом "
        f"{recommend_grid_step(bbox)}, тонкие светло-серые линии, подписи по краям рамки.",
        "7. Легенда: заголовок с единицами измерения, интервалы классов, отдельный "
        "элемент «нет данных», размещение вне плотной части карты.",
        "8. Масштабная линейка (scale bar): matplotlib-scalebar, в метрах/километрах для "
        "проекции с метрической CRS (при градусной CRS — с поправкой на широту), "
        "нижний левый угол.",
        "9. Стрелка севера (north arrow): буква «N» со стрелкой, верхний правый угол, "
        "с учётом возможного поворота проекции.",
        "10. Оформление: рамка карты, источник данных и дата, подпись авторства; "
        "экспорт PNG (300 dpi) и PDF (векторный).",
    ])


def _fallback_prompt(topic: str, infos: list[dict[str, Any]]) -> str:
    summary = _data_summary(infos)
    parts = [
        "Построй тематическую карту на Python (geopandas, rasterio, matplotlib, "
        "matplotlib-scalebar).",
        f"\nТЕМА/ЗАДАЧА: {topic.strip() or 'не указана — определить по данным'}",
        "\nИСХОДНЫЕ ДАННЫЕ:",
        *(summary or ["- Файлы не загружены: использовать демонстрационные данные."]),
        "\nТРЕБОВАНИЯ К КАРТЕ:",
        _requirements_block(topic, infos),
        "\nНе выдумывай несуществующие колонки; если данных не хватает — сообщи об этом "
        "и предложи ближайший допустимый вариант.",
    ]
    return "\n".join(parts)


# --------------------------------------------------------------------------
# Gemini
# --------------------------------------------------------------------------
_REQUIRED_MARKERS = [
    (r"заголов|тема", "заголовок"),
    (r"классиф|порог", "классификация"),
    (r"палитр|цветов", "палитра"),
    (r"utm|проекц", "проекция"),
    (r"сетк", "сетка"),
    (r"легенд", "легенда"),
    (r"масштабн|scale\s*bar", "scale bar"),
    (r"север|north", "стрелка севера"),
]


def _call_gemini(api_key: str, topic: str, infos: list[dict[str, Any]], fallback: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    contents = (
        f"Тема/задача пользователя: {topic or 'не указана'}\n\n"
        "Сводка по данным:\n" + "\n".join(_data_summary(infos) or ["файлов нет"]) +
        "\n\nРекомендации по правилам (учти и улучши):\n" + fallback
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.4,
            max_output_tokens=2048,
        ),
    )
    text = (resp.text or "").strip()
    if not text:
        raise ValueError("пустой ответ модели")
    return text


# --------------------------------------------------------------------------
# Публичный API
# --------------------------------------------------------------------------
def build_prompt_ex(
    user_text: str,
    file_paths: Iterable[str | Path] | None = None,
    use_ai: bool = True,
) -> dict[str, Any]:
    topic = (user_text or "").strip()
    infos = [inspect_file(p) for p in (file_paths or [])]
    fallback = _fallback_prompt(topic, infos)

    api_key = _get_api_key() if use_ai else None
    if not api_key:
        warn = None if not use_ai else "GEMINI_API_KEY не найден — промпт собран по правилам."
        return {"prompt": fallback, "source": "fallback", "warning": warn}

    try:
        text = _call_gemini(api_key, topic, infos, fallback)
        low = text.lower()
        missing = [name for pat, name in _REQUIRED_MARKERS if not re.search(pat, low)]
        if missing:
            text += (
                "\n\nОБЯЗАТЕЛЬНЫЕ ЭЛЕМЕНТЫ (дополнено автоматически: "
                + ", ".join(missing) + "):\n" + _requirements_block(topic, infos)
            )
        return {"prompt": text, "source": "gemini", "warning": None}
    except Exception as exc:  # noqa: BLE001 — сеть, лимиты, ключ, SDK
        return {
            "prompt": fallback,
            "source": "fallback",
            "warning": f"Gemini недоступен ({type(exc).__name__}) — промпт собран по правилам.",
        }


def build_prompt(
    user_text: str,
    file_paths: Iterable[str | Path] | None = None,
    use_ai: bool = True,
) -> str:
    return build_prompt_ex(user_text, file_paths, use_ai)["prompt"]


if __name__ == "__main__":
    print(build_prompt("Плотность населения по областям Казахстана", [], use_ai=False))
```

## map_config.py

```python
"""map_config.py — текстовый промпт + сводка по данным -> строгий MapConfig.

Публичный API:
    MapConfig                                   — Pydantic-модель настроек карты
    build_map_config(prompt, summary, use_ai)   -> MapConfig
    build_map_config_ex(prompt, summary, use_ai)-> {"config", "source", "warning"}
    fallback_config(prompt, summary)            -> MapConfig (только правила, без API)

summary — dict вида {"kind": "vector|table|raster", "columns": [...],
"numeric_columns": [...], "text_columns": [...]} или просто строка.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

MODEL_NAME = "gemini-2.5-flash"
DEFAULT_CMAP = "YlOrRd"


class MapConfig(BaseModel):
    title: str = Field("Тематическая карта", description="Заголовок карты")
    subtitle: str = Field("", description="Подзаголовок: территория, период, единицы")
    value_column: Optional[str] = Field(
        None, description="Колонка с показателем (строго из списка колонок) или null"
    )
    classification_method: Literal["quantiles", "equal_interval", "categorical"] = "quantiles"
    num_classes: int = Field(5, ge=3, le=7, description="Число классов, 3..7")
    cmap: str = Field(DEFAULT_CMAP, description="Имя палитры matplotlib, напр. YlOrRd, Blues, viridis")
    show_legend: bool = True
    show_scalebar: bool = True
    show_north_arrow: bool = True
    show_graticule: bool = True
    vectorize_raster: bool = Field(False, description="Векторизовать растр по порогу в полигоны")
    raster_threshold: Optional[float] = Field(None, description="Порог растра или null (тогда медиана)")

    @field_validator("num_classes", mode="before")
    @classmethod
    def _clamp_classes(cls, v: Any) -> int:
        try:
            return max(3, min(7, int(v)))
        except (TypeError, ValueError):
            return 5

    @field_validator("cmap", mode="before")
    @classmethod
    def _check_cmap(cls, v: Any) -> str:
        from matplotlib import colormaps

        v = str(v or "").strip()
        return v if v in colormaps else "viridis"

    @field_validator("title", mode="before")
    @classmethod
    def _title(cls, v: Any) -> str:
        v = str(v or "").strip()
        return v or "Тематическая карта"


# --------------------------------------------------------------------------
# Вспомогательное
# --------------------------------------------------------------------------
def _get_api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key
    try:
        import streamlit as st

        return st.secrets.get("GEMINI_API_KEY")  # type: ignore[no-any-return]
    except Exception:
        return None


def _normalize_summary(summary: Any) -> dict[str, Any]:
    base: dict[str, Any] = {"kind": "", "columns": [], "numeric_columns": [], "text_columns": [], "text": ""}
    if isinstance(summary, dict):
        for k in ("kind", "columns", "numeric_columns", "text_columns"):
            if summary.get(k):
                base[k] = summary[k]
        base["columns"] = [str(c) for c in base["columns"]]
        base["numeric_columns"] = [str(c) for c in base["numeric_columns"]]
        base["text_columns"] = [str(c) for c in base["text_columns"]]
    elif isinstance(summary, str):
        base["text"] = summary
        if re.search(r"растр|\.tif", summary.lower()):
            base["kind"] = "raster"
    return base


def _is_service_col(name: str) -> bool:
    low = name.lower()
    return bool(
        re.search(r"(^|_)(id|fid|oid|objectid|gid|index)(_|$)", low)
        or re.fullmatch(r"lat|lon|lng|long|latitude|longitude|x|y|широта|долгота", low)
    )


_CMAP_RULES = [
    (r"температур|жар|тепл|климат", "RdYlBu_r"),
    (r"осадк|вод|влажн|река|озер|гидро", "Blues"),
    (r"ndvi|растит|лес|зелен|урожай|сельск", "YlGn"),
    (r"населен|плотност|город|урбан|застрой", "YlOrRd"),
    (r"высот|рельеф|dem|уклон", "terrain"),
    (r"загрязн|pm2|выброс|риск|опасн", "OrRd"),
    (r"изменени|разниц|аномал|динамик", "RdBu"),
]

_KNOWN_CMAPS = [
    "YlOrRd", "YlOrBr", "YlGnBu", "YlGn", "Blues", "Greens", "Reds", "Oranges", "Purples",
    "Greys", "OrRd", "PuRd", "RdPu", "BuPu", "GnBu", "PuBu", "BuGn", "RdYlBu", "RdYlGn",
    "RdBu", "Spectral", "coolwarm", "viridis", "plasma", "inferno", "magma", "cividis",
    "terrain", "turbo",
]
_CMAP_LOOKUP = {n.lower(): n for n in _KNOWN_CMAPS}


def _extract_cmap(text: str) -> str | None:
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9_]*", text):
        low = tok.lower()
        rev = low.endswith("_r")
        base = low[:-2] if rev else low
        if base in _CMAP_LOOKUP:
            return _CMAP_LOOKUP[base] + ("_r" if rev else "")
    return None


def _to_float(s: str) -> float | None:
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Fallback по ключевым словам
# --------------------------------------------------------------------------
def fallback_config(prompt: str, summary: Any = None) -> MapConfig:
    text = prompt or ""
    s = _normalize_summary(summary)
    low = text.lower()

    # убираем шаблонные строки prompt_builder, чтобы не ловить ложные ключевые слова
    clean = re.sub(r"(?m)^\s*3\.[^\n]*$", "", low)
    clean = re.sub(r"(?m)^\s*-\s*(?:вектор|таблица|растр)\s+«[^\n]*$", "", clean)

    def has(pattern: str, src: str = clean) -> bool:
        return bool(re.search(pattern, src))

    # --- заголовок
    title = ""
    m = re.search(r"заголовок[^«\n]*«([^»]+)»", text, flags=re.I)
    if m:
        title = m.group(1)
    if not title:
        m = re.search(r"тема/задача:\s*(.+)", text, flags=re.I)
        if m:
            title = m.group(1)
    if not title:
        title = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    title = re.sub(r"\s+", " ", title).strip(" .:;")[:90] or "Тематическая карта"

    # --- колонка показателя
    value_column: str | None = None
    for col in sorted(s["columns"], key=len, reverse=True):
        if not _is_service_col(col) and col.lower() in clean:
            value_column = col
            break
    if value_column is None and s["kind"] != "raster":
        # числовой показатель подбираем только по «измеряемому» имени колонки;
        # иначе слой рисуется как есть (компоновка готовых данных)
        measure = re.compile(
            r"(?i)value|count|density|pop|area|length|price|total|sum|score|rate|index|share|"
            r"знач|плотн|числ|насел|площад|длин|сумм|индекс|доля"
        )
        value_column = next(
            (c for c in s["numeric_columns"] if not _is_service_col(c) and measure.search(c)), None
        )

    # --- классификация
    method: str = "quantiles"
    if has(r"категори|по\s+типам|тип\w*\s+(?:объект|земл|покрыт)") or (
        value_column and value_column in s["text_columns"]
    ):
        method = "categorical"
    elif has(r"равн\w+\s+интервал|equal[\s_]interval"):
        method = "equal_interval"

    n = 5
    m = re.search(r"(\d)\s*(?:класс|интервал|градац)", clean)
    if m:
        n = max(3, min(7, int(m.group(1))))

    # --- палитра
    cmap = _extract_cmap(text)
    if cmap is None:
        cmap = next((c for pat, c in _CMAP_RULES if re.search(pat, clean)), "viridis")
    if cmap == "viridis" and not any(re.search(p, clean) for p, _ in _CMAP_RULES):
        cmap = DEFAULT_CMAP if s["kind"] != "raster" else "viridis"

    # --- элементы оформления
    show_legend = not has(r"без\s+(?:\w+\s+){0,2}легенд")
    show_scalebar = not has(r"без\s+(?:\w+\s+){0,2}масштаб")
    show_north = not has(r"без\s+(?:\w+\s+){0,2}(?:стрелк|севера)")
    graticule = has(r"сетк|градус|graticule|координатн") and not has(r"без\s+(?:\w+\s+){0,2}сетк")

    # --- растр: векторизация и порог
    vectorize = has(r"вектор|порог|полигон|threshold")
    threshold: float | None = None
    m = re.search(r"порог\w*[^\d\-+\n]{0,25}(-?\d+(?:[.,]\d+)?)", clean) or re.search(
        r"(?:выше|ниже|больше|меньше|>=|<=|≥|≤|>|<)\s*(-?\d+(?:[.,]\d+)?)", clean
    )
    if m:
        threshold = _to_float(m.group(1))
        vectorize = True

    subtitle = f"Показатель: {value_column}" if value_column else ""

    return MapConfig(
        title=title,
        subtitle=subtitle,
        value_column=value_column,
        classification_method=method,  # type: ignore[arg-type]
        num_classes=n,
        cmap=cmap,
        show_legend=show_legend,
        show_scalebar=show_scalebar,
        show_north_arrow=show_north,
        show_graticule=graticule,
        vectorize_raster=vectorize,
        raster_threshold=threshold,
    )


# --------------------------------------------------------------------------
# Gemini (structured output)
# --------------------------------------------------------------------------
_SYSTEM = (
    "Ты — картограф. Преобразуй описание карты и сводку по данным в настройки карты. "
    "Отвечай строго JSON по схеме. value_column выбирай ТОЛЬКО из списка колонок "
    "(иначе null). cmap — валидное имя палитры matplotlib. num_classes от 3 до 7. "
    "vectorize_raster=true только если речь о растре и векторизации/пороге; "
    "raster_threshold — число из текста или null. Элементы оформления включены, "
    "если пользователь явно не просит их убрать."
)


def _call_gemini(api_key: str, prompt: str, summary: dict[str, Any]) -> MapConfig:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    contents = (
        "ОПИСАНИЕ КАРТЫ:\n" + (prompt or "")[:6000]
        + "\n\nСВОДКА ПО ДАННЫМ:\n" + json.dumps(summary, ensure_ascii=False)
    )
    resp = client.models.generate_content(
        model=MODEL_NAME,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=_SYSTEM,
            response_mime_type="application/json",
            response_schema=MapConfig,
            temperature=0.2,
        ),
    )
    parsed = getattr(resp, "parsed", None)
    if isinstance(parsed, MapConfig):
        return parsed
    if isinstance(parsed, dict):
        return MapConfig.model_validate(parsed)
    return MapConfig.model_validate_json(resp.text or "")


def _sanitize(cfg: MapConfig, summary: dict[str, Any]) -> MapConfig:
    cols = summary["columns"]
    if cfg.value_column and cols and cfg.value_column not in cols:
        match = next((c for c in cols if c.lower() == cfg.value_column.lower()), None)
        cfg = cfg.model_copy(update={"value_column": match})
    return cfg


# --------------------------------------------------------------------------
# Публичный API
# --------------------------------------------------------------------------
def build_map_config_ex(prompt: str, summary: Any = None, use_ai: bool = True) -> dict[str, Any]:
    norm = _normalize_summary(summary)
    fb = fallback_config(prompt, norm)
    key = _get_api_key() if use_ai else None
    if not key:
        warn = "GEMINI_API_KEY не найден — настройки определены по ключевым словам." if use_ai else None
        return {"config": fb, "source": "fallback", "warning": warn}
    try:
        cfg = _sanitize(_call_gemini(key, prompt, norm), norm)
        return {"config": cfg, "source": "gemini", "warning": None}
    except Exception as exc:  # noqa: BLE001 — сеть, лимиты, невалидный JSON
        return {
            "config": fb,
            "source": "fallback",
            "warning": f"Gemini недоступен ({type(exc).__name__}) — использованы правила.",
        }


def build_map_config(prompt: str, summary: Any = None, use_ai: bool = True) -> MapConfig:
    return build_map_config_ex(prompt, summary, use_ai)["config"]


if __name__ == "__main__":
    demo = "Карта плотности населения по районам, 5 классов, палитра YlOrRd, с градусной сеткой"
    print(build_map_config(demo, {"columns": ["name", "density"], "numeric_columns": ["density"]}, False).model_dump_json(indent=2))
```

## map_builder.py

```python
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
```
