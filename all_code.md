# SYZBA — полный код проекта

Структура репозитория: все .py и requirements.txt — в корне; `.streamlit/config.toml` — в папке `.streamlit`; логотипы — в папке `assets` (logo_mark_small.png обязателен для шапки). Запуск: `pip install -r requirements.txt`, затем `streamlit run app.py`.

## requirements.txt

```text
streamlit>=1.40
geopandas
shapely
pyproj
rasterio
matplotlib
matplotlib-scalebar
pandas
pillow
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
"""app.py — SYZBA: картографическая компоновка (Streamlit).

Файлы данных -> лист карты -> редактор (легенда, стрелка севера, масштаб, шрифты, проекция…) -> PNG/PDF/GeoJSON.
Интерфейс и подписи на листе: қазақша / русский / English.
"""
import base64
import io
import json
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from i18n import LANG_LABELS, LANGS, make_tr

BASE = Path(__file__).parent

try:
    from PIL import Image

    _ICON = Image.open(BASE / "assets" / "logo_mark_small.png")
except Exception:  # noqa: BLE001
    _ICON = "🧭"

st.set_page_config(page_title="SYZBA", page_icon=_ICON, layout="wide", initial_sidebar_state="collapsed")

# --- подключение модулей -----------------------------------------------------
IMPORT_ERRORS = []

try:
    from prompt_builder import build_prompt_ex
except ImportError as _e:
    IMPORT_ERRORS.append(f"prompt_builder: {_e}")

    def build_prompt_ex(text, paths=None, use_ai=True):
        return {"prompt": f"Тема: {text}", "source": "stub", "warning": "prompt_builder.py не найден."}

GENERIC_TITLE_DEFAULT = "Тематическая карта"
try:
    from map_config import MapConfig, build_map_config_ex
except ImportError as _e:
    IMPORT_ERRORS.append(f"map_config: {_e}")
    MapConfig = build_map_config_ex = None

try:
    from map_builder import DEFAULT_STYLE, attribute_columns, layer_default_colors, load_layers, render_map
except ImportError as _e:
    IMPORT_ERRORS.append(f"map_builder: {_e}")
    DEFAULT_STYLE = {}
    attribute_columns = layer_default_colors = load_layers = render_map = None

DATA_EXTS = {".geojson", ".json", ".zip", ".shp", ".gpkg", ".kml", ".csv", ".tif", ".tiff"}
UPLOAD_TYPES = ["geojson", "json", "zip", "gpkg", "kml", "csv", "tif", "tiff", "txt", "md", "pdf", "docx"]
PALETTES = ["YlOrRd", "YlGnBu", "Blues", "Greens", "Reds", "Purples", "viridis", "plasma", "cividis",
            "magma", "RdYlBu_r", "RdBu", "coolwarm", "terrain", "Spectral_r"]
OPTIONS = {
    "title_font": ["serif", "sans", "mono"], "body_font": ["sans", "serif", "mono"],
    "title_align": ["left", "center"],
    "orientation": ["auto", "landscape", "portrait", "square"],
    "legend_pos": ["right", "left", "inside", "hidden"],
    "north_style": ["arrow", "compass", "triangle", "simple", "hidden"],
    "north_pos": ["panel", "tr", "tl", "br", "bl"],
    "scalebar_style": ["classic", "line", "bold", "minimal", "hidden"],
    "scalebar_pos": ["lower left", "lower right", "upper left", "upper right"],
    "scalebar_units": ["auto", "km", "mi"],
    "projection": ["wgs84", "utm", "albers", "lcc", "laea", "mercator", "equal_earth"],
    "grid_style": ["dashed", "solid", "dotted", "ticks", "hidden"],
    "grid_step": ["auto", "0.1", "0.25", "0.5", "1", "2", "5", "10", "15"],
    "method": ["quantiles", "equal_interval", "categorical"],
}
OPT_PREFIX = {
    "title_font": "opt_font", "body_font": "opt_font", "title_align": "opt_align", "orientation": "opt_orient",
    "legend_pos": "opt_legend", "north_style": "opt_north", "north_pos": "opt_npos",
    "scalebar_style": "opt_sb", "scalebar_pos": "opt_sbpos", "scalebar_units": "opt_units",
    "projection": "opt_proj", "grid_style": "opt_grid", "method": "opt_method",
}

# ------------------------------------------------------------------ язык
st.session_state.setdefault("lang", "ru")
lang = st.session_state["lang"]
tr = make_tr(lang)

# ------------------------------------------------------------------ оформление
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Serif+4:wght@500;600;700&family=Inter:wght@400;500;600;700&display=swap');

.stApp { background: linear-gradient(180deg, #06142E 0%, #0A2147 38%, #0B2650 100%) fixed;
         font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif; }
[data-testid="stAppViewContainer"], [data-testid="stMain"], .main { background: transparent; }
header[data-testid="stHeader"], #MainMenu, footer { display: none; }
.block-container { max-width: 1080px; padding-top: 5.2rem; padding-bottom: 3rem; }
html { scroll-behavior: smooth; }

/* верхняя панель */
.topbar { position: fixed; top: 0; left: 0; right: 0; height: 62px; z-index: 1000;
          background: rgba(6,20,46,.93); backdrop-filter: blur(8px); border-bottom: 1px solid rgba(255,255,255,.08); }
.tb-in { max-width: 1080px; margin: 0 auto; height: 100%; display: flex; align-items: center; gap: 16px; }
.tb-in img { width: 40px; height: 40px; border-radius: 50%; background: #fff; }
.brand { font-family: 'Source Serif 4', Georgia, serif; font-weight: 600; font-size: 1.35rem; letter-spacing: .22em; color: #EEF2FA; }
.tb-sep { width: 1px; height: 28px; background: rgba(255,255,255,.25); margin: 0 10px; }
.tb-in a { color: #B9C6DC; font-size: .82rem; text-decoration: none; margin-right: 12px; }
.tb-in a:hover { color: #fff; }
.st-key-lang { position: fixed; top: 12px; right: max(18px, calc((100vw - 1080px) / 2)); z-index: 1002; width: auto !important; }
.st-key-lang [role="radiogroup"] { gap: 0; background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.25);
                                   border-radius: 8px; padding: 3px 6px; flex-wrap: nowrap; }
.st-key-lang label { padding: 2px 9px; margin: 0; cursor: pointer; }
.st-key-lang label > div:first-child { display: none; }
.st-key-lang label p { color: #9FB2D0; font-size: .82rem; font-weight: 600; margin: 0; }
.st-key-lang label:has(input:checked) p { color: #E8C77E; }

/* hero */
.hero { text-align: center; padding: 1.6rem 0 2rem 0; }
.pill { display: inline-block; border: 1px solid rgba(214,179,106,.65); color: #E3C27E; border-radius: 999px;
        padding: .28rem 1rem; font-size: .7rem; letter-spacing: .09em; text-transform: uppercase; margin-bottom: 1.3rem; }
.hero h1 { font-family: 'Source Serif 4', Georgia, serif; font-weight: 600; font-size: 3.1rem; line-height: 1.12;
           color: #F4F1E8; margin: 0 0 1rem 0; letter-spacing: -.01em; }
.hero h1 span { color: #D6B36A; }
.hero p { color: #C3CFE3; font-size: 1.02rem; max-width: 640px; margin: 0 auto; line-height: 1.6; }

/* белые карточки */
.st-key-card_upload, .st-key-card_step1, .st-key-card_step2 {
    background: #FFFFFF; border-radius: 14px; padding: 1.5rem 1.7rem; box-shadow: 0 14px 40px rgba(2,10,28,.45);
    margin-bottom: 1.6rem; }
.st-key-card_upload { max-width: 760px; margin: 0 auto 2rem auto; }
.card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; }
.card-title { font-size: 1.05rem; font-weight: 700; color: #14305E; letter-spacing: .02em; text-transform: uppercase; }
.badge { background: #EEF1F6; color: #52617A; font-size: .7rem; font-weight: 600; letter-spacing: .06em;
         text-transform: uppercase; padding: .25rem .7rem; border-radius: 999px; }
.sub-title { font-weight: 700; color: #14305E; font-size: .86rem; letter-spacing: .05em; text-transform: uppercase; margin: .2rem 0 .5rem 0; }
.hint { color: #6B7480; font-size: .85rem; margin: 0 0 .8rem 0; line-height: 1.5; }
.preview-title { text-align: center; font-weight: 700; font-size: .82rem; color: #14305E; letter-spacing: .05em;
                 text-transform: uppercase; margin: .2rem 0 .7rem 0; }
.caption { color: #6B7480; font-size: .82rem; margin: .5rem 0 .8rem 0; }

/* поля */
.stApp label p { font-size: .8rem; font-weight: 600; color: #3A4552; }
.stTextArea textarea, .stTextInput input { background: #FFFFFF; border: 1px solid #D5DBE6; border-radius: 6px; }
[data-baseweb="select"] > div { background: #FFFFFF; border: 1px solid #D5DBE6; border-radius: 6px; }
[data-baseweb="tag"] { background: #14305E !important; border-radius: 999px !important; }
[data-baseweb="tag"] span, [data-baseweb="tag"] svg { color: #FFFFFF !important; fill: #FFFFFF !important; }
[data-testid="stFileUploaderDropzone"] { background: #FFFFFF; border: 1.5px dashed #9FB0CC; border-radius: 10px; padding: 1.4rem; }
[data-testid="stFileUploaderDropzoneInstructions"] > div > span, [data-testid="stFileUploaderDropzoneInstructions"] small { display: none; }
[data-testid="stFileUploaderDropzoneInstructions"]::before { content: "__DROP__"; color: #33425B; font-size: .9rem; }
[data-testid="stFileUploaderDropzone"] button { font-size: 0 !important; background: #FFFFFF; color: #14305E;
                                                border: 1px solid #C8D1E0; border-radius: 6px; }
[data-testid="stFileUploaderDropzone"] button::after { content: "__UPLOAD__"; font-size: .85rem; font-weight: 600; color: #14305E; }

/* кнопки */
.stButton > button, .stDownloadButton > button { border-radius: 6px; font-weight: 600; font-size: .78rem; letter-spacing: .07em;
    text-transform: uppercase; padding: .7rem 1.3rem; box-shadow: none; border: 1px solid #14305E; }
.stButton > button[kind="primary"], .stButton > button[data-testid="stBaseButton-primary"],
.stDownloadButton > button { background: #14305E; color: #FFFFFF; }
.stButton > button[kind="primary"] p, .stButton > button[data-testid="stBaseButton-primary"] p,
.stDownloadButton > button p { color: #FFFFFF; }
.stButton > button[kind="primary"]:hover, .stDownloadButton > button:hover { background: #1D417B; border-color: #1D417B; }
.stButton > button[kind="secondary"], .stButton > button[data-testid="stBaseButton-secondary"] { background: #FFFFFF; color: #14305E; }
.stButton > button[kind="secondary"] p, .stButton > button[data-testid="stBaseButton-secondary"] p { color: #14305E; }
.st-key-gen_btn button { width: 100%; }
.st-key-build_btn { display: flex; justify-content: center; margin: .6rem 0 1.2rem 0; }
.st-key-build_btn button { min-width: 260px; }

/* вкладки редактора */
button[data-baseweb="tab"] p { font-size: .74rem; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; }
[data-baseweb="tab-highlight"] { background-color: #14305E; }

[data-testid="stImage"] img { border: 1px solid #D5DBE6; border-radius: 4px; background: #fff; }

/* полоса возможностей */
.band { background: rgba(255,255,255,.04); border-radius: 14px; padding: 1.8rem 1.4rem 1.6rem 1.4rem; margin: 1rem 0 2rem 0; }
.band h2 { font-family: 'Source Serif 4', Georgia, serif; color: #F4F1E8; text-align: center; font-weight: 600; font-size: 1.7rem; margin: 0 0 1.3rem 0; }
.feat-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; }
.feat { background: linear-gradient(180deg, #FFFFFF, #EEF2F8); border-radius: 12px; padding: 1.1rem .9rem; text-align: center; }
.feat svg { width: 38px; height: 38px; stroke: #14305E; fill: none; stroke-width: 1.6; margin-bottom: .5rem; }
.feat b { display: block; color: #14305E; font-size: .88rem; margin-bottom: .3rem; }
.feat span { color: #5B6573; font-size: .76rem; line-height: 1.4; }
.foot { text-align: center; color: #8FA2C3; font-size: .78rem; padding: 1rem 0 0 0; }
@media (max-width: 760px) { .hero h1 { font-size: 2.1rem; } .tb-in nav { display: none; } }
</style>
"""

ICONS = {
    "grid": '<svg viewBox="0 0 40 40"><rect x="6" y="6" width="28" height="28"/><path d="M6 16h28M6 26h28M16 6v28M26 6v28"/></svg>',
    "north": '<svg viewBox="0 0 40 40"><circle cx="20" cy="20" r="14"/><path d="M20 9l5 13-5-3-5 3z"/></svg>',
    "ruler": '<svg viewBox="0 0 40 40"><path d="M6 14h28v12H6z"/><path d="M12 14v6M18 14v4M24 14v6M30 14v4"/></svg>',
    "down": '<svg viewBox="0 0 40 40"><path d="M20 8v17M13 18l7 7 7-7M8 31h24"/></svg>',
    "sliders": '<svg viewBox="0 0 40 40"><path d="M8 12h24M8 20h24M8 28h24"/><circle cx="15" cy="12" r="3"/><circle cx="26" cy="20" r="3"/><circle cx="18" cy="28" r="3"/></svg>',
}


def logo_b64() -> str:
    try:
        return base64.b64encode((BASE / "assets" / "logo_mark_small.png").read_bytes()).decode()
    except Exception:  # noqa: BLE001
        return ""


st.markdown(CSS.replace("__DROP__", tr("drop_text")).replace("__UPLOAD__", tr("upload_btn")), unsafe_allow_html=True)
st.markdown(
    f'<div class="topbar"><div class="tb-in"><img src="data:image/png;base64,{logo_b64()}" alt="SYZBA"/>'
    f'<span class="brand">SYZBA</span><span class="tb-sep"></span>'
    f'<nav><a href="#home">{tr("nav_home")}</a><a href="#about">{tr("nav_about")}</a>'
    f'<a href="#features">{tr("nav_features")}</a><a href="#docs">{tr("nav_docs")}</a></nav></div></div>',
    unsafe_allow_html=True,
)
st.radio("lang", LANGS, format_func=lambda c: LANG_LABELS[c], horizontal=True, key="lang",
         label_visibility="collapsed")

st.markdown(
    f'<div class="hero" id="home"><div class="pill">{tr("eyebrow")}</div>'
    f'<h1>{tr("hero_a")} <span>{tr("hero_b")}</span></h1><p>{tr("hero_text")}</p></div><div id="about"></div>',
    unsafe_allow_html=True,
)

if IMPORT_ERRORS:
    st.error(tr("import_err") + "\n\n" + "\n\n".join(IMPORT_ERRORS))
    st.stop()

# ------------------------------------------------------------------ состояние и вспомогательные функции
st.session_state.setdefault("prompt_text", "")
st.session_state.setdefault("map_prompt", "")
st.session_state.setdefault("saved_files", {})


def save_uploads(files) -> dict:
    folder = Path(st.session_state.setdefault("upload_dir", tempfile.mkdtemp(prefix="syzba_")))
    saved = {}
    for f in files or []:
        p = folder / f.name
        if not p.exists() or p.stat().st_size != f.size:
            p.write_bytes(f.getbuffer())
        saved[f.name] = p
    return saved


def layers_signature(paths) -> str:
    return "|".join(f"{p}:{p.stat().st_size}:{int(p.stat().st_mtime)}" for p in paths) or "demo"


@st.cache_resource(show_spinner=False, max_entries=6)
def get_layers(signature: str, paths: tuple):
    warnings: list = []
    layers = load_layers(list(paths) or None, warnings)
    return layers, warnings


def summarize(layers) -> dict:
    cols, num, txt = [], [], []
    for l in layers:
        if l["kind"] != "vector":
            continue
        g = l["gdf"]
        for c in g.columns:
            if c == g.geometry.name:
                continue
            c = str(c)
            if c not in cols:
                cols.append(c)
            (num if pd.api.types.is_numeric_dtype(g[c]) else txt).append(c)
    kind = "raster" if any(l["kind"] == "raster" for l in layers) else "vector"
    return {"kind": kind, "columns": cols, "numeric_columns": num, "text_columns": txt}


def default_title(cfg, layers) -> str:
    if cfg.title and cfg.title != GENERIC_TITLE_DEFAULT:
        return cfg.title
    if len(layers) == 1:
        return (tr("sheet_demo") if layers[0].get("is_demo") else layers[0]["name"]).capitalize()
    return tr("sheet_default_title")


def init_style(cfg, layers) -> None:
    """Заполняет виджеты редактора значениями по умолчанию и из настроек карты."""
    ss = st.session_state
    for k, v in DEFAULT_STYLE.items():
        if k != "layer_colors":
            ss[f"st_{k}"] = v
    ss["st_classes"] = int(cfg.num_classes)
    ss["st_title"] = default_title(cfg, layers)
    ss["st_legend_pos"] = "right" if cfg.show_legend else "hidden"
    ss["st_north_style"] = "arrow" if cfg.show_north_arrow else "hidden"
    ss["st_scalebar_style"] = "classic" if cfg.show_scalebar else "hidden"
    ss["st_grid_style"] = "dashed" if cfg.show_graticule else "hidden"
    ss["st_cmap"] = cfg.cmap if cfg.cmap in PALETTES else PALETTES[0]
    ss["st_method"] = cfg.classification_method
    cols = attribute_columns(layers)
    ss["st_value_col"] = cfg.value_column if cfg.value_column in cols else ""
    for f, color in layer_default_colors(layers).items():
        ss[f"stc_{f}"] = color


def ensure_style_defaults(layers) -> None:
    ss = st.session_state
    for k, v in DEFAULT_STYLE.items():
        if k != "layer_colors":
            ss.setdefault(f"st_{k}", v)
    ss.setdefault("st_classes", 5)
    ss.setdefault("st_cmap", PALETTES[0])
    ss.setdefault("st_method", "quantiles")
    for f, color in layer_default_colors(layers).items():
        ss.setdefault(f"stc_{f}", color)


def load_style_cb() -> None:
    ss = st.session_state
    up = ss.get("style_upload")
    if up is None:
        return
    try:
        data = json.loads(up.getvalue().decode("utf-8"))
        for k, default in DEFAULT_STYLE.items():
            if k == "layer_colors" or k not in data:
                continue
            v = data[k]
            if k in OPTIONS and str(v) not in OPTIONS[k]:
                continue
            if k == "grid_step":
                v = str(v)
            elif isinstance(default, bool):
                v = bool(v)
            elif isinstance(default, int):
                v = int(v)
            elif isinstance(default, float):
                v = float(v)
            else:
                v = str(v)
            ss[f"st_{k}"] = v
        for f, color in (data.get("layer_colors") or {}).items():
            if f"stc_{f}" in ss:
                ss[f"stc_{f}"] = str(color)
        if ss.get("st_cmap") not in PALETTES:
            ss["st_cmap"] = PALETTES[0]
        ss["style_msg"] = ("ok", tr("style_loaded"))
    except Exception:  # noqa: BLE001
        ss["style_msg"] = ("err", tr("style_bad"))


def reset_style_cb() -> None:
    st.session_state["_do_reset"] = True


def sel(name: str, label: str, fmt=None):
    prefix = OPT_PREFIX.get(name)
    fmt = fmt or ((lambda v: tr(f"{prefix}_{v}")) if prefix else (lambda v: v))
    return st.selectbox(tr(label), OPTIONS[name], key=f"st_{name}", format_func=fmt)


def editor_controls(layers, columns) -> dict:
    """Рисует элементы редактора и возвращает словарь стиля."""
    s: dict = {}
    t_text, t_layout, t_sym, t_grid, t_layers = st.tabs(
        [tr("tab_text"), tr("tab_layout"), tr("tab_symbols"), tr("tab_grid"), tr("tab_layers")])

    with t_text:
        s["title"] = st.text_input(tr("lbl_title"), key="st_title")
        s["subtitle"] = st.text_input(tr("lbl_subtitle"), key="st_subtitle")
        s["source_text"] = st.text_input(tr("lbl_source"), key="st_source_text")
        c1, c2 = st.columns(2)
        with c1:
            s["title_font"] = sel("title_font", "lbl_title_font")
        with c2:
            s["body_font"] = sel("body_font", "lbl_body_font")
        s["title_align"] = sel("title_align", "lbl_title_align")
        s["title_size"] = st.slider(tr("lbl_title_size"), 10.0, 32.0, step=0.5, key="st_title_size")
        s["subtitle_size"] = st.slider(tr("lbl_subtitle_size"), 7.0, 16.0, step=0.5, key="st_subtitle_size")
        s["text_size"] = st.slider(tr("lbl_text_size"), 6.0, 14.0, step=0.5, key="st_text_size")
        s["show_footer"] = st.checkbox(tr("lbl_show_footer"), key="st_show_footer")

    with t_layout:
        s["orientation"] = sel("orientation", "lbl_orientation")
        s["map_width"] = st.slider(tr("lbl_map_width"), 5.0, 14.0, step=0.5, key="st_map_width")
        s["zoom"] = st.slider(tr("lbl_zoom"), 0.5, 4.0, step=0.1, key="st_zoom")
        s["pan_x"] = st.slider(tr("lbl_pan_x"), -50, 50, step=1, key="st_pan_x")
        s["pan_y"] = st.slider(tr("lbl_pan_y"), -50, 50, step=1, key="st_pan_y")
        s["margin"] = st.slider(tr("lbl_margin"), 0, 30, step=1, key="st_margin")
        c1, c2 = st.columns(2)
        with c1:
            s["map_bg"] = st.color_picker(tr("lbl_map_bg"), key="st_map_bg")
        with c2:
            s["frame_width"] = st.slider(tr("lbl_frame_width"), 0.5, 4.0, step=0.1, key="st_frame_width")

    with t_sym:
        st.markdown(f'<div class="sub-title">{tr("lbl_legend_pos")}</div>', unsafe_allow_html=True)
        s["legend_pos"] = sel("legend_pos", "lbl_legend_pos")
        s["legend_title"] = st.text_input(tr("lbl_legend_title"), key="st_legend_title")
        s["legend_frame"] = st.checkbox(tr("lbl_legend_frame"), key="st_legend_frame")
        st.markdown(f'<div class="sub-title">{tr("lbl_north_style")}</div>', unsafe_allow_html=True)
        s["north_style"] = sel("north_style", "lbl_north_style")
        s["north_pos"] = sel("north_pos", "lbl_north_pos")
        s["north_size"] = st.slider(tr("lbl_north_size"), 0.6, 2.0, step=0.1, key="st_north_size")
        st.markdown(f'<div class="sub-title">{tr("lbl_scalebar_style")}</div>', unsafe_allow_html=True)
        s["scalebar_style"] = sel("scalebar_style", "lbl_scalebar_style")
        s["scalebar_pos"] = sel("scalebar_pos", "lbl_scalebar_pos")
        s["scalebar_units"] = sel("scalebar_units", "lbl_scalebar_units")
        s["scalebar_len"] = st.slider(tr("lbl_scalebar_len"), 0.1, 0.4, step=0.01, key="st_scalebar_len")

    with t_grid:
        s["projection"] = sel("projection", "lbl_projection")
        s["grid_style"] = sel("grid_style", "lbl_grid_style")
        s["grid_step"] = sel("grid_step", "lbl_grid_step", fmt=lambda v: tr("opt_auto") if v == "auto" else v)

    with t_layers:
        s["cmap"] = st.selectbox(tr("lbl_cmap"), PALETTES, key="st_cmap")
        s["opacity"] = st.slider(tr("lbl_opacity"), 0.2, 1.0, step=0.05, key="st_opacity")
        c1, c2 = st.columns(2)
        with c1:
            s["point_scale"] = st.slider(tr("lbl_point_scale"), 0.3, 4.0, step=0.1, key="st_point_scale")
        with c2:
            s["line_scale"] = st.slider(tr("lbl_line_scale"), 0.3, 4.0, step=0.1, key="st_line_scale")
        if columns:
            s["value_col"] = st.selectbox(
                tr("lbl_value_col"), ["", "__none__", *columns], key="st_value_col",
                format_func=lambda v: tr("opt_auto") if v == "" else tr("opt_none") if v == "__none__" else v)
        else:
            s["value_col"] = ""
        s["method"] = sel("method", "lbl_method")
        s["classes"] = st.slider(tr("lbl_classes"), 3, 7, step=1, key="st_classes")
        colors = layer_default_colors(layers)
        if colors:
            st.markdown(f'<div class="sub-title">{tr("lbl_layer_colors")}</div>', unsafe_allow_html=True)
            names = {l["file"]: l["name"] for l in layers}
            s["layer_colors"] = {}
            for f in colors:
                s["layer_colors"][f] = st.color_picker(names.get(f, f), key=f"stc_{f}")
    s.setdefault("layer_colors", {})
    return s


def show_image(data) -> None:
    try:
        st.image(data, width="stretch")
    except Exception:  # noqa: BLE001 — старые версии Streamlit
        st.image(data, use_container_width=True)


@st.cache_data(show_spinner=False, max_entries=24)
def render_preview(signature: str, cfg_json: str, style_json: str, lang_code: str, _layers):
    buf = io.BytesIO()
    res = render_map(_layers, MapConfig.model_validate_json(cfg_json), json.loads(style_json), lang_code,
                     png=buf, pdf=None, dpi=110)
    return buf.getvalue(), res["warnings"], res["projection"], res["utm_epsg"]


def card_head(title: str, badge: str) -> None:
    st.markdown(f'<div class="card-head"><div class="card-title">{title}</div><div class="badge">{badge}</div></div>',
                unsafe_allow_html=True)


# ------------------------------------------------------------------ загрузка файлов
with st.container(key="card_upload"):
    files = st.file_uploader(tr("uploader_label"), type=UPLOAD_TYPES, accept_multiple_files=True,
                             key="uploads", label_visibility="collapsed")
    saved = save_uploads(files)
    st.session_state["saved_files"] = saved

# ------------------------------------------------------------------ шаг 1
with st.container(key="card_step1"):
    card_head(tr("step1_title"), tr("badge1"))
    c1, c2 = st.columns(2, gap="large")
    with c1:
        topic = st.text_area(tr("topic_label"), key="topic", height=120, placeholder=tr("topic_ph"))
        st.checkbox(tr("use_ai"), value=True, key="use_ai")
        with st.container(key="gen_btn"):
            gen = st.button(tr("btn_generate"), type="primary")
        if gen:
            with st.spinner(tr("spin_prompt")):
                res = build_prompt_ex(topic, list(saved.values()), st.session_state.get("use_ai", True))
            st.session_state["prompt_text"] = res["prompt"]
            if res.get("warning"):
                st.warning(res["warning"])
    with c2:
        st.text_area(tr("prompt_label"), key="prompt_text", height=210)
        if st.button(tr("btn_transfer")):
            st.session_state["map_prompt"] = st.session_state.get("prompt_text", "")
            st.success(tr("transferred"))

# ------------------------------------------------------------------ возможности
feats = [("grid", "f1"), ("north", "f2"), ("ruler", "f3"), ("down", "f4"), ("sliders", "f5")]
cards = "".join(f'<div class="feat">{ICONS[i]}<b>{tr(k + "_t")}</b><span>{tr(k + "_d")}</span></div>' for i, k in feats)
st.markdown(f'<div class="band" id="features"><h2>{tr("feat_title")}</h2><div class="feat-grid">{cards}</div></div>'
            f'<div id="docs"></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ шаг 2
with st.container(key="card_step2"):
    card_head(tr("step2_title"), tr("badge2"))
    data_names = [n for n, p in saved.items() if p.suffix.lower() in DATA_EXTS]
    if data_names:
        chosen = st.multiselect(tr("layers_label"), data_names, default=data_names)
    else:
        chosen = []
        st.info(tr("no_files_info"))
    st.text_area(tr("desc_label"), key="map_prompt", height=100)

    with st.container(key="build_btn"):
        build = st.button(tr("btn_build"), type="primary")

    if build:
        if data_names and not chosen:
            st.warning(tr("warn_pick_layer"))
        else:
            try:
                paths = [saved[n] for n in chosen]
                sig = layers_signature(paths)
                with st.spinner(tr("spin_build")):
                    layers, load_warn = get_layers(sig, tuple(str(p) for p in paths))
                    cfg_res = build_map_config_ex(st.session_state.get("map_prompt", ""), summarize(layers),
                                                  st.session_state.get("use_ai", True))
                init_style(cfg_res["config"], layers)
                st.session_state["built"] = {"sig": sig, "paths": [str(p) for p in paths],
                                            "cfg": cfg_res["config"].model_dump_json(),
                                            "warnings": list(load_warn) + ([cfg_res["warning"]] if cfg_res["warning"] else [])}
                st.session_state.pop("export", None)
            except Exception as exc:  # noqa: BLE001
                st.session_state.pop("built", None)
                st.error(f"{tr('err_build')}: {type(exc).__name__}: {exc}")

    built = st.session_state.get("built")
    if not built:
        st.markdown(f'<p class="hint">{tr("empty_hint")}</p>', unsafe_allow_html=True)
    else:
        layers, _ = get_layers(built["sig"], tuple(built["paths"]))
        if st.session_state.pop("_do_reset", False):
            init_style(MapConfig.model_validate_json(built["cfg"]), layers)
        ensure_style_defaults(layers)
        columns = attribute_columns(layers)

        for w in built["warnings"]:
            st.warning(w)

        left, right = st.columns([5, 7], gap="large")
        with left:
            st.markdown(f'<div class="sub-title">{tr("editor_title")}</div><p class="hint">{tr("editor_hint")}</p>',
                        unsafe_allow_html=True)
            style = editor_controls(layers, columns)
            b1, b2 = st.columns(2)
            with b1:
                st.button(tr("btn_reset"), on_click=reset_style_cb)
            with b2:
                st.download_button(tr("btn_save_style"), json.dumps(style, ensure_ascii=False, indent=2).encode("utf-8"),
                                   "syzba_style.json", "application/json")
            st.file_uploader(tr("load_style"), type=["json"], key="style_upload", on_change=load_style_cb)
            msg = st.session_state.pop("style_msg", None)
            if msg:
                (st.success if msg[0] == "ok" else st.error)(msg[1])

        style_json = json.dumps(style, sort_keys=True, ensure_ascii=False)
        with right:
            st.markdown(f'<div class="preview-title">{tr("preview_title")}</div>', unsafe_allow_html=True)
            try:
                png, warns, proj, utm = render_preview(built["sig"], built["cfg"], style_json, lang, layers)
                for w in warns:
                    st.warning(w)
                show_image(png)
                st.markdown(f'<div class="caption">{tr("caption_layers")}: {len(layers)} · {tr("sheet_projection")}: '
                            f'{proj} · UTM EPSG:{utm}</div>', unsafe_allow_html=True)
            except Exception as exc:  # noqa: BLE001
                st.error(f"{tr('err_build')}: {type(exc).__name__}: {exc}")

            sig_now = style_json + lang + built["sig"] + built["cfg"]
            if st.button(tr("btn_prepare"), type="primary"):
                try:
                    with st.spinner(tr("spin_export")):
                        out = Path(tempfile.mkdtemp(prefix="syzba_out_"))
                        res = render_map(layers, MapConfig.model_validate_json(built["cfg"]), style, lang,
                                         png=out / "map.png", pdf=out / "map.pdf", dpi=300)
                        gj = None
                        if res["geo"] is not None:
                            res["geo"].to_file(out / "map.geojson", driver="GeoJSON")
                            gj = (out / "map.geojson").read_bytes()
                    st.session_state["export"] = {"sig": sig_now, "png": (out / "map.png").read_bytes(),
                                                  "pdf": (out / "map.pdf").read_bytes(), "geojson": gj}
                except Exception as exc:  # noqa: BLE001
                    st.error(f"{tr('err_build')}: {type(exc).__name__}: {exc}")
            exp = st.session_state.get("export")
            if exp and exp["sig"] == sig_now:
                d1, d2, d3 = st.columns(3)
                d1.download_button(tr("dl_png"), exp["png"], "syzba_map.png", "image/png")
                d2.download_button(tr("dl_pdf"), exp["pdf"], "syzba_map.pdf", "application/pdf")
                if exp["geojson"]:
                    d3.download_button(tr("dl_geojson"), exp["geojson"], "syzba_map.geojson", "application/geo+json")
            elif exp:
                st.info(tr("stale_export"))

st.markdown(f'<div class="foot">{tr("footer")}</div>', unsafe_allow_html=True)
```

## i18n.py

```python
"""i18n.py — строки интерфейса и картографического листа: русский, қазақша, English.

Использование:  tr = make_tr("kk");  tr("btn_build")
Каждая запись: ключ -> (русский, қазақша, English).
"""
from __future__ import annotations

from typing import Callable

LANGS = ["kk", "ru", "en"]
LANG_LABELS = {"kk": "Kz", "ru": "RU", "en": "en"}
_IDX = {"ru": 0, "kk": 1, "en": 2}

_S: dict[str, tuple[str, str, str]] = {
    # ---------------- шапка и hero ----------------
    "nav_home": ("Главная", "Басты бет", "Home"),
    "nav_about": ("О сервисе", "Қызмет туралы", "About"),
    "nav_features": ("Возможности", "Мүмкіндіктер", "Features"),
    "nav_docs": ("Документация", "Құжаттама", "Docs"),
    "eyebrow": ("Картографическая компоновка · Modern Prestige",
                "Картографиялық макеттеу · Modern Prestige",
                "Cartographic layout · Modern Prestige"),
    "hero_a": ("Лист карты", "Карта парағы", "Map sheet"),
    "hero_b": ("из ваших данных", "сіздің деректеріңізден", "from your data"),
    "hero_text": (
        "Загрузите готовый вектор или растр. Сервис мгновенно превратит сырые геоданные в академический "
        "картографический лист: рамка, градусная сетка, масштаб, стрелка севера и легенда.",
        "Дайын вектор немесе растр файлын жүктеңіз. Қызмет шикі геодеректерді академиялық картографиялық "
        "параққа айналдырады: жақтау, градус торы, масштаб, солтүстік көрсеткіші және шартты белгілер.",
        "Upload a ready vector or raster. The service instantly turns raw geodata into an academic "
        "map sheet: frame, graticule, scale, north arrow and legend."),
    "drop_text": ("Перетащите файлы: .geojson, .shp, .zip, .gpkg, .tif до 2 ГБ",
                  "Файлдарды осында сүйреңіз: .geojson, .shp, .zip, .gpkg, .tif — 2 ГБ дейін",
                  "Drag files here: .geojson, .shp, .zip, .gpkg, .tif up to 2 GB"),
    "upload_btn": ("Загрузить файл", "Файл жүктеу", "Upload file"),
    "uploader_label": ("Файлы данных и документы", "Деректер файлдары және құжаттар", "Data files and documents"),

    # ---------------- шаг 1 ----------------
    "step1_title": ("1. Промпт и файлы / Данные и описание", "1. Промпт және файлдар / Деректер мен сипаттама",
                    "1. Prompt and files / Data and description"),
    "badge1": ("Вкладка 1", "1-қойынды", "Tab 1"),
    "badge2": ("Вкладка 2", "2-қойынды", "Tab 2"),
    "topic_label": ("Тема или задача карты", "Картаның тақырыбы немесе міндеті", "Map topic or task"),
    "topic_ph": ("Например: железные дороги и узловые станции Казахстана",
                 "Мысалы: Қазақстанның темір жолдары мен торап станциялары",
                 "For example: railways and junction stations of Kazakhstan"),
    "use_ai": ("Использовать Gemini AI (GEMINI_API_KEY)", "Gemini AI пайдалану (GEMINI_API_KEY)",
               "Use Gemini AI (GEMINI_API_KEY)"),
    "btn_generate": ("Сгенерировать промпт", "Промпт жасау", "Generate prompt"),
    "prompt_label": ("Сгенерированный промпт", "Жасалған промпт", "Generated prompt"),
    "btn_transfer": ("Передать во вкладку 2", "2-қойындыға жіберу", "Send to tab 2"),
    "transferred": ("Промпт передан. Перейдите к шагу 2 ниже.", "Промпт жіберілді. Төмендегі 2-қадамға өтіңіз.",
                    "Prompt sent. Continue to step 2 below."),
    "spin_prompt": ("Собираю промпт…", "Промпт жиналуда…", "Building prompt…"),

    # ---------------- возможности ----------------
    "feat_title": ("Возможности", "Мүмкіндіктер", "Features"),
    "f1_t": ("Градусная сетка и рамка", "Градус торы және жақтау", "Graticule and frame"),
    "f1_d": ("Автоматическая сетка координат WGS84", "WGS84 координаталарының автоматты торы",
             "Automatic WGS84 coordinate grid"),
    "f2_t": ("Стрелка севера и легенда", "Солтүстік көрсеткіші және шартты белгілер", "North arrow and legend"),
    "f2_d": ("Полноценная картографическая панель", "Толыққанды картографиялық панель", "Full cartographic panel"),
    "f3_t": ("Масштабная линейка", "Масштаб сызғышы", "Scale bar"),
    "f3_d": ("Точный расчёт в зонах UTM", "UTM белдеулерінде нақты есептеу", "Accurate calculation in UTM zones"),
    "f4_t": ("Экспорт 300 DPI", "300 DPI экспорт", "300 DPI export"),
    "f4_d": ("Готовые PNG, векторный PDF и GeoJSON", "Дайын PNG, векторлық PDF және GeoJSON",
             "Ready PNG, vector PDF and GeoJSON"),
    "f5_t": ("Редактор листа", "Парақ редакторы", "Sheet editor"),
    "f5_d": ("Легенда, стрелка, масштаб, проекция, шрифты", "Шартты белгілер, көрсеткі, масштаб, проекция, қарыптер",
             "Legend, arrow, scale, projection, fonts"),

    # ---------------- шаг 2 ----------------
    "step2_title": ("2. Сборка карты · Компоновка листа", "2. Картаны құрастыру · Парақ макеті",
                    "2. Map assembly · Sheet layout"),
    "layers_label": ("Слои для компоновки", "Макетке арналған қабаттар", "Layers for the layout"),
    "desc_label": ("Описание карты (необязательно)", "Картаның сипаттамасы (міндетті емес)",
                   "Map description (optional)"),
    "no_files_info": ("Файлы не загружены — будет построен демонстрационный лист. Загрузите данные в шаге 1.",
                      "Файлдар жүктелмеген — демонстрациялық парақ құрылады. Деректерді 1-қадамда жүктеңіз.",
                      "No files uploaded — a demo sheet will be built. Upload data in step 1."),
    "btn_build": ("Построить карту", "Картаны құру", "Build map"),
    "spin_build": ("Выполняю компоновку…", "Макет жасалуда…", "Composing the sheet…"),
    "warn_pick_layer": ("Выберите хотя бы один слой.", "Кемінде бір қабатты таңдаңыз.", "Select at least one layer."),
    "err_build": ("Не удалось построить карту", "Картаны құру мүмкін болмады", "Could not build the map"),
    "preview_title": ("Предпросмотр итогового картографического листа", "Қорытынды картографиялық парақтың алдын ала көрінісі",
                      "Preview of the final map sheet"),
    "empty_hint": ("Здесь появится готовый лист и кнопки скачивания.", "Мұнда дайын парақ және жүктеу батырмалары шығады.",
                   "The finished sheet and download buttons will appear here."),
    "caption_layers": ("Слоёв", "Қабат саны", "Layers"),

    # ---------------- редактор ----------------
    "editor_title": ("Редактор листа", "Парақ редакторы", "Sheet editor"),
    "editor_hint": ("Меняйте параметры — лист обновляется сразу. Настройки можно сохранить и загрузить позже.",
                    "Параметрлерді өзгертіңіз — парақ бірден жаңарады. Параметрлерді сақтап, кейін жүктеуге болады.",
                    "Change the settings — the sheet updates instantly. You can save and reload the settings later."),
    "tab_text": ("Текст", "Мәтін", "Text"),
    "tab_layout": ("Макет", "Макет", "Layout"),
    "tab_symbols": ("Знаки", "Белгілер", "Symbols"),
    "tab_grid": ("Сетка и проекция", "Тор және проекция", "Grid and projection"),
    "tab_layers": ("Слои и цвета", "Қабаттар және түстер", "Layers and colors"),
    "btn_reset": ("Сбросить настройки", "Параметрлерді тастау", "Reset settings"),
    "btn_save_style": ("Сохранить настройки (JSON)", "Параметрлерді сақтау (JSON)", "Save settings (JSON)"),
    "load_style": ("Загрузить настройки (JSON)", "Параметрлерді жүктеу (JSON)", "Load settings (JSON)"),
    "style_loaded": ("Настройки загружены.", "Параметрлер жүктелді.", "Settings loaded."),
    "style_bad": ("Не удалось прочитать файл настроек.", "Параметр файлын оқу мүмкін болмады.",
                  "Could not read the settings file."),
    "btn_prepare": ("Подготовить файлы 300 DPI", "300 DPI файлдарын дайындау", "Prepare 300 DPI files"),
    "spin_export": ("Готовлю PNG и PDF…", "PNG және PDF дайындалуда…", "Preparing PNG and PDF…"),
    "stale_export": ("Настройки изменились — подготовьте файлы заново.", "Параметрлер өзгерді — файлдарды қайта дайындаңыз.",
                     "Settings changed — prepare the files again."),
    "dl_png": ("Скачать PNG (300 DPI)", "PNG жүктеу (300 DPI)", "Download PNG (300 DPI)"),
    "dl_pdf": ("Скачать PDF (вектор)", "PDF жүктеу (вектор)", "Download PDF (vector)"),
    "dl_geojson": ("Скачать GeoJSON", "GeoJSON жүктеу", "Download GeoJSON"),
    "footer": ("© SYZBA · Картографическая компоновка", "© SYZBA · Картографиялық макеттеу", "© SYZBA · Cartographic layout"),
    "import_err": ("Не удалось подключить модули. Проверьте, что все файлы лежат в корне репозитория, а библиотеки есть в requirements.txt:",
                   "Модульдерді қосу мүмкін болмады. Барлық файлдар репозиторий түбірінде екенін және кітапханалар requirements.txt ішінде екенін тексеріңіз:",
                   "Could not import modules. Make sure all files are in the repository root and the libraries are in requirements.txt:"),
    # подписи полей
    "lbl_title": ("Заголовок", "Тақырып", "Title"),
    "lbl_subtitle": ("Подзаголовок", "Қосымша тақырып", "Subtitle"),
    "lbl_source": ("Подпись источника (пусто — по именам файлов)", "Дереккөз жазбасы (бос — файл аттары бойынша)",
                   "Source note (empty — file names)"),
    "lbl_title_font": ("Шрифт заголовка", "Тақырып қарпі", "Title font"),
    "lbl_body_font": ("Шрифт остального текста", "Қалған мәтін қарпі", "Body font"),
    "lbl_title_size": ("Размер заголовка", "Тақырып өлшемі", "Title size"),
    "lbl_subtitle_size": ("Размер подзаголовка", "Қосымша тақырып өлшемі", "Subtitle size"),
    "lbl_text_size": ("Размер текста (легенда, сетка)", "Мәтін өлшемі (шартты белгілер, тор)", "Text size (legend, grid)"),
    "lbl_title_align": ("Выравнивание заголовка", "Тақырыпты туралау", "Title alignment"),
    "lbl_show_footer": ("Подпись под картой", "Картаның астындағы жазба", "Note under the map"),
    "lbl_orientation": ("Ориентация листа", "Парақ бағыты", "Sheet orientation"),
    "lbl_map_width": ("Размер карты на листе", "Картаның парақтағы өлшемі", "Map size on the sheet"),
    "lbl_zoom": ("Приближение", "Жақындату", "Zoom"),
    "lbl_pan_x": ("Сдвиг карты по горизонтали, %", "Картаны көлденең жылжыту, %", "Horizontal shift, %"),
    "lbl_pan_y": ("Сдвиг карты по вертикали, %", "Картаны тік жылжыту, %", "Vertical shift, %"),
    "lbl_margin": ("Поля вокруг данных, %", "Деректер айналасындағы өріс, %", "Margin around data, %"),
    "lbl_map_bg": ("Цвет фона карты", "Карта фонының түсі", "Map background"),
    "lbl_frame_width": ("Толщина рамки", "Жақтау қалыңдығы", "Frame width"),
    "lbl_legend_pos": ("Положение легенды", "Шартты белгілер орны", "Legend position"),
    "lbl_legend_title": ("Заголовок легенды", "Шартты белгілер тақырыбы", "Legend title"),
    "lbl_legend_frame": ("Рамка вокруг легенды", "Шартты белгілер жақтауы", "Legend frame"),
    "lbl_north_style": ("Стиль стрелки севера", "Солтүстік көрсеткішінің стилі", "North arrow style"),
    "lbl_north_pos": ("Положение стрелки севера", "Солтүстік көрсеткішінің орны", "North arrow position"),
    "lbl_north_size": ("Размер стрелки севера", "Солтүстік көрсеткішінің өлшемі", "North arrow size"),
    "lbl_scalebar_style": ("Стиль масштабной линейки", "Масштаб сызғышының стилі", "Scale bar style"),
    "lbl_scalebar_pos": ("Положение линейки", "Сызғыш орны", "Scale bar position"),
    "lbl_scalebar_units": ("Единицы масштаба", "Масштаб бірліктері", "Scale units"),
    "lbl_scalebar_len": ("Длина линейки", "Сызғыш ұзындығы", "Scale bar length"),
    "lbl_projection": ("Проекция", "Проекция", "Projection"),
    "lbl_grid_style": ("Стиль сетки", "Тор стилі", "Grid style"),
    "lbl_grid_step": ("Шаг сетки, °", "Тор қадамы, °", "Grid step, °"),
    "lbl_cmap": ("Палитра", "Палитра", "Palette"),
    "lbl_opacity": ("Непрозрачность слоёв", "Қабаттардың мөлдір еместігі", "Layer opacity"),
    "lbl_point_scale": ("Размер точек", "Нүктелер өлшемі", "Point size"),
    "lbl_line_scale": ("Толщина линий", "Сызықтар қалыңдығы", "Line width"),
    "lbl_layer_colors": ("Цвета слоёв", "Қабат түстері", "Layer colors"),
    "lbl_value_col": ("Колонка для раскраски", "Бояу бағаны", "Color by column"),
    "lbl_method": ("Способ классификации", "Жіктеу тәсілі", "Classification"),
    "lbl_classes": ("Число классов", "Сыныптар саны", "Number of classes"),
    "proj_raster_note": ("Для растров проекция пересчитывается автоматически.", "Растрлар үшін проекция автоматты түрде қайта есептеледі.",
                         "Rasters are re-projected automatically."),
    # варианты
    "opt_auto": ("(авто)", "(авто)", "(auto)"),
    "opt_none": ("(без раскраски)", "(бояусыз)", "(no coloring)"),
    "opt_font_serif": ("С засечками", "Serif (қиықшалы)", "Serif"),
    "opt_font_sans": ("Без засечек", "Sans-serif (қиықшасыз)", "Sans-serif"),
    "opt_font_mono": ("Моноширинный", "Моноширинді", "Monospace"),
    "opt_align_left": ("Слева", "Солға", "Left"),
    "opt_align_center": ("По центру", "Ортада", "Center"),
    "opt_orient_auto": ("Авто", "Авто", "Auto"),
    "opt_orient_landscape": ("Альбомная", "Көлденең", "Landscape"),
    "opt_orient_portrait": ("Книжная", "Тік", "Portrait"),
    "opt_orient_square": ("Квадрат", "Шаршы", "Square"),
    "opt_legend_right": ("Справа", "Оң жақта", "Right"),
    "opt_legend_left": ("Слева", "Сол жақта", "Left"),
    "opt_legend_inside": ("На карте, справа внизу", "Картада, оң жақ төмен", "On the map, bottom right"),
    "opt_legend_hidden": ("Скрыть", "Жасыру", "Hidden"),
    "opt_north_arrow": ("Классическая стрелка", "Классикалық көрсеткі", "Classic arrow"),
    "opt_north_compass": ("Компас", "Компас", "Compass"),
    "opt_north_triangle": ("Треугольник", "Үшбұрыш", "Triangle"),
    "opt_north_simple": ("Простая линия", "Қарапайым сызық", "Simple line"),
    "opt_north_hidden": ("Скрыть", "Жасыру", "Hidden"),
    "opt_npos_panel": ("В панели легенды", "Шартты белгілер панелінде", "In the legend panel"),
    "opt_npos_tr": ("На карте, справа вверху", "Картада, оң жақ жоғары", "On the map, top right"),
    "opt_npos_tl": ("На карте, слева вверху", "Картада, сол жақ жоғары", "On the map, top left"),
    "opt_npos_br": ("На карте, справа внизу", "Картада, оң жақ төмен", "On the map, bottom right"),
    "opt_npos_bl": ("На карте, слева внизу", "Картада, сол жақ төмен", "On the map, bottom left"),
    "opt_sb_classic": ("Классическая", "Классикалық", "Classic"),
    "opt_sb_line": ("Тонкая линия", "Жұқа сызық", "Thin line"),
    "opt_sb_bold": ("Жирная", "Қалың", "Bold"),
    "opt_sb_minimal": ("Минимальная", "Минималды", "Minimal"),
    "opt_sb_hidden": ("Скрыть", "Жасыру", "Hidden"),
    "opt_sbpos_lower left": ("Слева внизу", "Сол жақ төмен", "Bottom left"),
    "opt_sbpos_lower right": ("Справа внизу", "Оң жақ төмен", "Bottom right"),
    "opt_sbpos_upper left": ("Слева вверху", "Сол жақ жоғары", "Top left"),
    "opt_sbpos_upper right": ("Справа вверху", "Оң жақ жоғары", "Top right"),
    "opt_units_auto": ("Авто (м / км)", "Авто (м / км)", "Auto (m / km)"),
    "opt_units_km": ("Километры", "Километр", "Kilometres"),
    "opt_units_mi": ("Мили", "Миля", "Miles"),
    "opt_proj_wgs84": ("WGS 84 (EPSG:4326)", "WGS 84 (EPSG:4326)", "WGS 84 (EPSG:4326)"),
    "opt_proj_utm": ("UTM (зона подбирается автоматически)", "UTM (белдеу автоматты таңдалады)", "UTM (zone chosen automatically)"),
    "opt_proj_albers": ("Альберса, равновеликая", "Альберс, тең аумақты", "Albers equal-area"),
    "opt_proj_lcc": ("Ламберта, конформная коническая", "Ламберт, конформды конустық", "Lambert conformal conic"),
    "opt_proj_mercator": ("Web Mercator (EPSG:3857)", "Web Mercator (EPSG:3857)", "Web Mercator (EPSG:3857)"),
    "opt_proj_equal_earth": ("Equal Earth (EPSG:8857)", "Equal Earth (EPSG:8857)", "Equal Earth (EPSG:8857)"),
    "opt_proj_laea": ("Ламберта азимутальная равновеликая", "Ламберт азимуттық тең аумақты", "Lambert azimuthal equal-area"),
    "opt_grid_dashed": ("Пунктир", "Үзік сызық", "Dashed"),
    "opt_grid_solid": ("Сплошная", "Тұтас", "Solid"),
    "opt_grid_dotted": ("Точечная", "Нүктелі", "Dotted"),
    "opt_grid_ticks": ("Только засечки", "Тек белгілер", "Ticks only"),
    "opt_grid_hidden": ("Скрыть", "Жасыру", "Hidden"),
    "opt_method_quantiles": ("Квантили", "Квантильдер", "Quantiles"),
    "opt_method_equal_interval": ("Равные интервалы", "Тең аралықтар", "Equal intervals"),
    "opt_method_categorical": ("По категориям", "Санаттар бойынша", "Categorical"),
    # ---------------- лист карты ----------------
    "sheet_legend": ("УСЛОВНЫЕ ОБОЗНАЧЕНИЯ", "ШАРТТЫ БЕЛГІЛЕР", "LEGEND"),
    "sheet_source": ("Источник данных", "Дереккөз", "Data source"),
    "sheet_display": ("Отображение", "Көрсету", "Display"),
    "sheet_projection": ("Проекция", "Проекция", "Projection"),
    "sheet_scale": ("Масштаб и площади", "Масштаб және аудандар", "Scale and areas"),
    "sheet_date": ("Дата", "Күні", "Date"),
    "sheet_objects": ("объектов", "нысан", "features"),
    "sheet_raster": ("растр", "растр", "raster"),
    "sheet_image": ("изображение", "сурет", "image"),
    "sheet_nodata": ("Нет данных", "Дерек жоқ", "No data"),
    "sheet_other": ("Прочие", "Басқалар", "Other"),
    "sheet_demo": ("Демо-слой", "Демо-қабат", "Demo layer"),
    "sheet_default_title": ("Компоновка карты", "Карта макеті", "Map layout"),
    "sheet_area_share": ("% площади", "% аудан", "% of area"),
    "sheet_approx": ("масштаб приблизителен: охват шире одной зоны UTM", "масштаб шамамен: қамту бір UTM белдеуінен кең",
                     "scale is approximate: extent wider than one UTM zone"),
    "sheet_merc_note": ("масштаб искажён вдали от экватора", "масштаб экватордан алыста бұрмаланған",
                        "scale is distorted away from the equator"),
    "sheet_demo_src": ("демонстрационные данные", "демонстрациялық деректер", "demonstration data"),
    "proj_wgs84": ("WGS 84 (EPSG:4326)", "WGS 84 (EPSG:4326)", "WGS 84 (EPSG:4326)"),
    "proj_utm": ("UTM", "UTM", "UTM"),
    "proj_albers": ("Альберса, равновеликая", "Альберс, тең аумақты", "Albers equal-area"),
    "proj_lcc": ("Ламберта, конформная коническая", "Ламберт, конформды конустық", "Lambert conformal conic"),
    "proj_mercator": ("Web Mercator (EPSG:3857)", "Web Mercator (EPSG:3857)", "Web Mercator (EPSG:3857)"),
    "proj_equal_earth": ("Equal Earth (EPSG:8857)", "Equal Earth (EPSG:8857)", "Equal Earth (EPSG:8857)"),
    "proj_laea": ("Ламберта азимутальная равновеликая", "Ламберт азимуттық тең аумақты", "Lambert azimuthal equal-area"),
}


def make_tr(lang: str = "ru") -> Callable[[str], str]:
    idx = _IDX.get(lang, 0)

    def tr(key: str) -> str:
        item = _S.get(key)
        return item[idx] if item else key

    return tr


def fmt_date(lang: str, t: float | None = None) -> str:
    import time

    return time.strftime("%Y-%m-%d" if lang == "en" else "%d.%m.%Y", time.localtime(t))
```

## map_elements.py

```python
"""map_elements.py — элементы картографического листа (только matplotlib + numpy).

north_symbol(...)  — стрелка севера нескольких стилей;
draw_panel(...)    — панель условных обозначений (+ стрелка севера в панели);
legend_height(...) — высота панели в дюймах (для легенды «на карте»).
Все размеры в дюймах: оси панели имеют физический размер w x h дюймов.
"""
from __future__ import annotations

import textwrap
from typing import Any

import numpy as np
from matplotlib.patches import Circle, Polygon, Rectangle

INK, MUTED, RULE = "#1B2430", "#5B6573", "#C9C4BA"
FONT_FAMILIES = {"serif": "DejaVu Serif", "sans": "DejaVu Sans", "mono": "DejaVu Sans Mono"}


def north_symbol(parent, pw: float, ph: float, x: float, y: float, size: float = 1.0,
                 style: str = "arrow", color: str = INK, font: str = "DejaVu Serif") -> None:
    """Стрелка севера во вложенных осях. (x, y) — левый нижний угол в дюймах, pw/ph — размер parent."""
    if style == "hidden":
        return
    W, H = 0.62 * size, 1.0 * size
    sub = parent.inset_axes([x / pw, y / ph, W / pw, H / ph], zorder=20)
    sub.set_xlim(0, W)
    sub.set_ylim(0, H)
    sub.axis("off")
    cx = W / 2
    sub.text(cx, H, "N", ha="center", va="top", fontsize=13 * size, fontweight="bold", color=color, family=font)
    top, bot = H * 0.76, H * 0.02

    if style == "arrow":
        mid = bot + (top - bot) * 0.30
        hw = W * 0.34
        sub.add_patch(Polygon([(cx, top), (cx - hw, bot), (cx, mid)], closed=True, fc=color, ec=color, lw=1))
        sub.add_patch(Polygon([(cx, top), (cx + hw, bot), (cx, mid)], closed=True, fc="white", ec=color, lw=1))
    elif style == "compass":
        c_y = (top + bot) / 2
        R = min(W / 2 * 0.96, (top - bot) / 2)
        radii = [R, R * 0.28, R * 0.8, R * 0.28, R * 0.8, R * 0.28, R * 0.8, R * 0.28]
        pts = [(cx + r * np.sin(i * np.pi / 4), c_y + r * np.cos(i * np.pi / 4)) for i, r in enumerate(radii)]
        sub.add_patch(Polygon(pts, closed=True, fc=color, ec=color, lw=0.8))
        sub.add_patch(Circle((cx, c_y), R * 0.92, fc="none", ec=color, lw=0.7))
        sub.add_patch(Circle((cx, c_y), R * 0.10, fc="white", ec="white"))
    elif style == "triangle":
        hw = W * 0.38
        sub.add_patch(Polygon([(cx, top), (cx - hw, bot), (cx, bot)], closed=True, fc=color, ec=color, lw=1))
        sub.add_patch(Polygon([(cx, top), (cx + hw, bot), (cx, bot)], closed=True, fc=MUTED, ec=color, lw=1))
    else:  # simple
        sub.annotate("", xy=(cx, top), xytext=(cx, bot),
                     arrowprops=dict(arrowstyle="-|>", color=color, lw=1.8, mutation_scale=16 * size))


def _rows(blocks: list[dict[str, Any]]) -> float:
    rows = 0.0
    for b in blocks:
        rows += (1.2 if b.get("title") else 0) + (3.2 if b["kind"] == "gradient" else len(b["items"])) + 0.5
    return rows


def legend_height(blocks: list[dict[str, Any]], text_size: float = 8.5, north_style: str | None = None,
                  north_size: float = 1.0, show_legend: bool = True) -> float:
    h = 0.3
    if north_style and north_style != "hidden":
        h += north_size + 0.3
    if show_legend and blocks:
        h += 0.55 + _rows(blocks) * text_size * 0.032
    return h


def draw_panel(ax, blocks: list[dict[str, Any]], w: float, h: float, o: dict[str, Any]) -> None:
    """Панель легенды. o: show_legend, legend_title, text_size, font, frame, background,
    north_style (None/hidden — не рисовать), north_size."""
    fs = float(o.get("text_size", 8.5))
    font = o.get("font", "DejaVu Sans")
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")

    if o.get("frame") or o.get("background"):
        ax.add_patch(Rectangle((0.02, 0.02), w - 0.04, h - 0.04, fc=o.get("background") or "none",
                               ec=RULE if o.get("frame") or o.get("background") else "none", lw=0.9, zorder=0))

    y = h - 0.15
    ns = o.get("north_style")
    if ns and ns != "hidden":
        size = float(o.get("north_size", 1.0))
        north_symbol(ax, w, h, 0.18, y - size, size, ns, INK, o.get("title_font", "DejaVu Serif"))
        y -= size + 0.3

    if o.get("show_legend", True) and blocks:
        ax.text(0.1, y - 0.05, o.get("legend_title") or "", fontsize=fs - 0.5, fontweight="bold",
                color=MUTED, va="center", family=font)
        y -= 0.2
        ax.plot([0.1, w - 0.15], [y, y], color=RULE, lw=0.8)
        y -= 0.25

        step = fs * 0.032
        avail = y - 0.12
        total = _rows(blocks)
        if total * step > avail:
            step = max(0.13, avail / max(total, 1))
        limit = max(10, int(34 * 8.5 / fs))

        for b in blocks:
            if b.get("title"):
                ax.text(0.1, y, textwrap.shorten(str(b["title"]), limit, placeholder="…"), fontsize=fs,
                        fontweight="bold", color=INK, va="center", family=font)
                y -= step * 1.2
            if b["kind"] == "gradient":
                grad = np.linspace(0, 1, 256)[None, :]
                ax.imshow(grad, extent=(0.12, w - 0.55, y - 0.2, y), aspect="auto", cmap=b["cmap"], zorder=1)
                ax.add_patch(Rectangle((0.12, y - 0.2), w - 0.67, 0.2, fill=False, ec=MUTED, lw=0.6))
                ax.text(0.12, y - 0.3, f"{b['vmin']:.4g}", fontsize=fs - 0.5, color=INK, va="top", family=font)
                ax.text(w - 0.55, y - 0.3, f"{b['vmax']:.4g}", fontsize=fs - 0.5, color=INK, va="top",
                        ha="right", family=font)
                y -= 0.75
            else:
                for label, color in b["items"]:
                    if b["kind"] == "point":
                        ax.scatter([0.29], [y], s=34, color=[color], edgecolors="white", linewidths=0.4, zorder=3)
                    elif b["kind"] == "line":
                        ax.plot([0.12, 0.46], [y, y], color=color, lw=2.2, solid_capstyle="round")
                    else:
                        ax.add_patch(Rectangle((0.12, y - 0.075), 0.34, 0.15, fc=color, ec=MUTED, lw=0.5))
                    ax.text(0.6, y, textwrap.shorten(str(label), limit - 3, placeholder="…"), fontsize=fs,
                            color=INK, va="center", family=font)
                    y -= step
            y -= step * 0.5

    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_aspect("auto")
```

## map_builder.py

```python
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
