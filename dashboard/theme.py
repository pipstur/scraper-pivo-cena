"""Colors and global CSS for the dashboard.

The base colors live in .streamlit/config.toml ([theme.light] / [theme.dark]).
This module mirrors them for our own HTML and charts, picking the set that
matches the theme the viewer currently has.
"""

from pathlib import Path

import streamlit as st

LIGHT = {
    "bg": "#fffdf8",
    "card": "#ffffff",
    "border": "#e8dfcf",
    "text": "#1f1a14",
    "muted": "#6b6255",
    "accent": "#b45309",
    "accent_soft": "#fdf0dc",
    "good": "#15803d",
    "good_soft": "#e6f4ea",
    "bad": "#b91c1c",
    "bad_soft": "#fdecec",
    "grid": "#ece6db",
    "wash": "rgba(180, 83, 9, 0.12)",
    # Categorical slots 1-3 (validated colorblind-safe as a set) and the
    # diverging cheaper/pricier pair, from the reference data-viz palette.
    "series": ["#2a78d6", "#eb6834", "#1baf7a"],
    "cheaper": "#2a78d6",
    "pricier": "#e34948",
    "map_style": "carto-positron",
}

DARK = {
    "bg": "#16130f",
    "card": "#211c16",
    "border": "#3a3229",
    "text": "#f3eee6",
    "muted": "#a89f91",
    "accent": "#f5a524",
    "accent_soft": "#3a2a12",
    "good": "#4ade80",
    "good_soft": "#173322",
    "bad": "#f87171",
    "bad_soft": "#3b1a1a",
    "grid": "#332c24",
    "wash": "rgba(245, 165, 36, 0.14)",
    "series": ["#3987e5", "#d95926", "#199e70"],
    "cheaper": "#3987e5",
    "pricier": "#e66767",
    "map_style": "carto-darkmatter",
}

_CSS = (Path(__file__).parent / "style.css").read_text()


def palette() -> dict:
    """Colors for the viewer's current theme (light until Streamlit reports otherwise)."""
    return DARK if st.context.theme.type == "dark" else LIGHT


def inject_css() -> None:
    p = palette()
    variables = "".join(
        f"--pc-{name.replace('_', '-')}: {value};"
        for name, value in p.items()
        if isinstance(value, str) and name != "map_style"
    )
    st.html(f"<style>:root {{{variables}}}\n{_CSS}</style>")


def chart_layout(**overrides) -> dict:
    """Shared plotly layout: transparent surface, hairline grid, theme text colors."""
    p = palette()
    axis = dict(
        gridcolor=p["grid"],
        linecolor=p["grid"],
        zeroline=False,
        tickfont=dict(color=p["muted"], size=12),
        title=dict(font=dict(color=p["muted"], size=12)),
    )
    layout = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=p["text"], size=13),
        margin=dict(l=8, r=8, t=8, b=8),
        xaxis=axis,
        yaxis=dict(axis),
        hoverlabel=dict(bgcolor=p["card"], bordercolor=p["border"], font=dict(color=p["text"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=p["text"])),
    )
    layout.update(overrides)
    return layout
