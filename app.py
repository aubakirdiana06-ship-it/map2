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
