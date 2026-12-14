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
