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
