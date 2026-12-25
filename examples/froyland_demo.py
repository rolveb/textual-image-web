#!/usr/bin/env python3
"""Frøyland Lyapunov map demo with interactive FigureWidget.

Hosts the Lyapunov map explorer in a Textual app with:
- Tabbed figures for each plate (1-5)
- Toolbar with Home/Back/Forward/Pan/Zoom/Save
- Keyboard shortcuts matching matplotlib defaults
- Works in both terminal (sixel) and browser (web overlay)

Usage::

    # Terminal mode (sixel):
    python examples/froyland_demo.py

    # Browser mode (web overlay via ImageServer):
    python examples/froyland_demo.py --web
    python examples/froyland_demo.py --web --port 8080

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image as PILImage

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.timer import Timer
from textual.widgets import Footer, Header, Static, TabbedContent, TabPane

from textual_image_web.figure_widget import FigureWidget, FigureToolbar


# ── Try fast widget, fall back to basic ─────────────────────────────────
try:
    from textual_image_web.fast_widget import FastImageWidget as ImageWidget
except ImportError:
    from textual_image_web.widget import WebImageWidget as ImageWidget


# ── Frøyland colormaps ──────────────────────────────────────────────────

# Original Frøyland colormap for Plates 2-5 (coupled logistic map):
# Red(stable) → Green(quasi-periodic) → Blue → Yellow → White(chaos)
CMAP_STOPS = [
    (0.000, ( 30,   5,   5)), (0.060, ( 80,   8,   8)),
    (0.150, (160,  15,  10)), (0.250, (200,  30,  15)),
    (0.350, (210,  50,  20)), (0.430, (180, 100,  20)),
    (0.480, ( 80, 150,  30)), (0.520, ( 20, 180,  40)),
    (0.560, ( 15, 140,  70)), (0.600, ( 10,  80, 150)),
    (0.660, ( 20,  40, 180)), (0.720, ( 40,  30, 140)),
    (0.780, (130,  80,  40)), (0.840, (220, 180,  30)),
    (0.910, (250, 240, 100)), (0.960, (255, 255, 200)),
    (1.000, (255, 255, 255)),
]

# Book-accurate Plate 1 colormap (circle map).
# Reconstructed from the 1992 print by mapping Lyapunov exponent values
# to pixel colors and optimizing for histogram L2 match (0.238).
# Diverging: dark(superstable) → orange(mode-locked) → yellow(λ=0)
#            → magenta-purple(chaotic) → dark(strongly chaotic)
PLATE1_STOPS = [
    (0.000, ( 18,  12,   8)),  # warm black (superstable)
    (0.350, ( 22,  16,  10)),  # dark warm brown
    (0.450, ( 30,  18,  12)),  # starting warm
    (0.500, ( 55,  22,  14)),  # dark orange
    (0.535, ( 95,  30,  16)),  # red-orange
    (0.565, (150,  42,  22)),  # vivid orange
    (0.595, (210,  58,  28)),  # hot orange
    (0.625, (240,  78,  38)),  # peak orange
    (0.650, (235,  92,  48)),  # orange-pink
    (0.675, (225, 105,  62)),  # warm pink
    (0.695, (240, 160,  88)),  # golden
    (0.712, (255, 240, 115)),  # bright yellow (λ = 0)
    (0.728, (170,  70, 110)),  # magenta — sharp transition
    (0.745, (135,  55,  95)),  # rose-purple
    (0.765, (105,  42,  82)),  # warm purple
    (0.790, ( 75,  32,  72)),  # purple with pink
    (0.820, ( 55,  26,  62)),  # dark purple-pink
    (0.855, ( 42,  22,  55)),  # dark purple
    (0.900, ( 34,  20,  50)),  # darker
    (0.950, ( 26,  18,  42)),  # near-black purple
    (1.000, ( 20,  14,  32)),  # darkest (strongly chaotic)
]

COLORMAPS = {
    "froyland": LinearSegmentedColormap.from_list("froyland", [
        (p, (r/255, g/255, b/255)) for p, (r, g, b) in CMAP_STOPS
    ], N=256),
    "plate1": LinearSegmentedColormap.from_list("plate1", [
        (p, (r/255, g/255, b/255)) for p, (r, g, b) in PLATE1_STOPS
    ], N=4096),
    "inferno": None,
    "inferno_r": None,
    "viridis": None,
    "magma": None,
    "turbo": None,
}
CMAP_NAMES = list(COLORMAPS.keys())


def get_cmap(name: str):
    import matplotlib.pyplot as plt
    cm = COLORMAPS.get(name)
    return cm if cm is not None else plt.get_cmap(name)


# ── Easing ──────────────────────────────────────────────────────────────

def ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3

def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# ── Viewport ────────────────────────────────────────────────────────────

class Viewport:
    """Axis-aligned rectangle with eased transitions."""

    def __init__(self, c0: float, c1: float, d0: float, d1: float,
                 anim_frames: int = 8):
        self.c0, self.c1 = c0, c1
        self.d0, self.d1 = d0, d1
        self.src_c0 = c0; self.src_c1 = c1
        self.src_d0 = d0; self.src_d1 = d1
        self.tgt_c0 = c0; self.tgt_c1 = c1
        self.tgt_d0 = d0; self.tgt_d1 = d1
        self.anim_t = 1.0
        self.anim_frames = anim_frames
        self.anim_step = 1.0 / max(anim_frames, 1)

    @property
    def is_animating(self) -> bool:
        return self.anim_t < 1.0

    def _start_anim(self) -> None:
        self.src_c0 = self.c0; self.src_c1 = self.c1
        self.src_d0 = self.d0; self.src_d1 = self.d1
        self.anim_t = 0.0

    def step(self) -> bool:
        if self.anim_t >= 1.0:
            return False
        self.anim_t = min(1.0, self.anim_t + self.anim_step)
        t = ease_out_cubic(self.anim_t)
        self.c0 = lerp(self.src_c0, self.tgt_c0, t)
        self.c1 = lerp(self.src_c1, self.tgt_c1, t)
        self.d0 = lerp(self.src_d0, self.tgt_d0, t)
        self.d1 = lerp(self.src_d1, self.tgt_d1, t)
        return True

    def pan(self, dx_frac: float, dy_frac: float) -> None:
        dc = self.tgt_c1 - self.tgt_c0
        dd = self.tgt_d1 - self.tgt_d0
        self._start_anim()
        self.tgt_c0 += dc * dx_frac; self.tgt_c1 += dc * dx_frac
        self.tgt_d0 += dd * dy_frac; self.tgt_d1 += dd * dy_frac

    def zoom(self, factor: float) -> None:
        cc = (self.tgt_c0 + self.tgt_c1) / 2
        cd = (self.tgt_d0 + self.tgt_d1) / 2
        dc = (self.tgt_c1 - self.tgt_c0) / factor
        dd = (self.tgt_d1 - self.tgt_d0) / factor
        self._start_anim()
        self.tgt_c0 = cc - dc / 2; self.tgt_c1 = cc + dc / 2
        self.tgt_d0 = cd - dd / 2; self.tgt_d1 = cd + dd / 2

    def jump(self, c0: float, c1: float, d0: float, d1: float) -> None:
        self._start_anim()
        self.tgt_c0 = c0; self.tgt_c1 = c1
        self.tgt_d0 = d0; self.tgt_d1 = d1

    def snap(self, c0: float, c1: float, d0: float, d1: float) -> None:
        self.c0 = c0; self.c1 = c1; self.d0 = d0; self.d1 = d1
        self.tgt_c0 = c0; self.tgt_c1 = c1
        self.tgt_d0 = d0; self.tgt_d1 = d1
        self.anim_t = 1.0

    def state_dict(self) -> dict:
        return {"c0": self.tgt_c0, "c1": self.tgt_c1,
                "d0": self.tgt_d0, "d1": self.tgt_d1}


# ── Map definitions ─────────────────────────────────────────────────────

MAP_DEFS = {
    "circle": {
        "tiff": "circle_map_pyramid.tif",
        "x_range": (-0.5, 0.5), "y_range": (0.0, 8.0),
        "x_label": "\u03a9", "y_label": "K",
        "default_cmap": "plate1",
        "vmin": "auto", "vmax": "auto",
        "presets": {"1": ("Plate 1", -0.5, 0.5, 0.0, 8.0)},
        "plates": [
            ("plate1", "Plate 1 \u2014 Circle map phase diagram",
             -0.5, 0.5, 0.0, 8.0,
             "Phase diagram for the circle map. Horizontal axis is \u03a9, "
             "vertical axis is K. The Arnol\u2019d tongues are clearly visible "
             "as mode-locked regions. See Fr\u00f8yland (1992) \u00a75.3."),
        ],
    },
    "coupled": {
        "tiff": "lyapunov_pyramid.tif",
        "x_range": (-1.5, 1.5), "y_range": (-1.0, 1.0),
        "x_label": "c", "y_label": "d",
        "default_cmap": "froyland",
        "vmin": -1.5, "vmax": 1.5,
        "presets": {
            "2": ("Plate 2", -1.5, 1.5, -1.0, 1.0),
            "3": ("Plate 3", -0.661, -0.322, 0.198, 0.440),
            "4": ("Plate 4", -0.7344, -0.6700, 0.025, 0.11),
            "5": ("Plate 5", -0.697, -0.680, 0.0802, 0.093),
        },
        "plates": [
            ("plate2", "Plate 2 \u2014 Full parameter space",
             -1.5, 1.5, -1.0, 1.0,
             "Phase diagram for the coupled logistic map. "
             "c \u2208 [-1.5, 1.5], d \u2208 [-1.0, 1.0]. "
             "See Fr\u00f8yland (1992) \u00a76.3."),
            ("plate3", "Plate 3 \u2014 Arnol\u2019d tongues",
             -0.661, -0.322, 0.198, 0.440,
             "Enlarged view showing Arnol\u2019d tongues and "
             "overlapping resonances."),
            ("plate4", "Plate 4 \u2014 Hopf bifurcation",
             -0.7344, -0.6700, 0.025, 0.11,
             "Hopf bifurcation with Arnol\u2019d tongues along "
             "the green-red boundary."),
            ("plate5", "Plate 5 \u2014 Nested Hopf structure",
             -0.697, -0.680, 0.0802, 0.093,
             "Enlargement of Plate 4 showing an Arnol\u2019d tongue "
             "undergoing another Hopf bifurcation."),
        ],
    },
}


# ── Data loader ─────────────────────────────────────────────────────────

def find_tiff(name: str) -> Path | None:
    """Search for a TIFF file in common locations."""
    candidates = [
        Path(name),
        Path.cwd() / name,
        Path(__file__).parent.parent.parent / name,  # repo root
        Path.home() / name,
    ]

    for p in candidates:
        if p.exists():
            return p
    return None


def load_pyramids() -> dict[str, dict]:
    """Load all available pyramid TIFFs."""
    import tifffile

    result = {}
    for name, mdef in MAP_DEFS.items():
        tiff_path = find_tiff(mdef["tiff"])
        if tiff_path is None:
            continue
        levels = []
        with tifffile.TiffFile(str(tiff_path)) as tif:
            levels.append(tif.pages[0].asarray())
            for sub in tif.pages[0].pages:
                levels.append(sub.asarray())

        vmin, vmax = mdef["vmin"], mdef["vmax"]
        if vmin == "auto" or vmax == "auto":
            coarse = levels[-1]
            finite = coarse[np.isfinite(coarse)]
            if len(finite) > 0:
                vmin = float(np.percentile(finite, 0.5))
                vmax = float(np.percentile(finite, 99.5))
            else:
                vmin, vmax = -1.0, 1.0

        result[name] = {"levels": levels, "vmin": vmin, "vmax": vmax}
    return result


# ── Rendering ───────────────────────────────────────────────────────────

def render_roi(levels, vp, x_range, y_range,
               render_w, render_h, cmap_name, vmin, vmax):
    """Extract ROI from pyramid, apply colormap, return PIL Image."""
    dc = vp.c1 - vp.c0
    full_dc = x_range[1] - x_range[0]
    needed_res = render_w * (full_dc / max(dc, 1e-10))
    best = 0
    for i, lv in enumerate(levels):
        if lv.shape[1] >= needed_res * 0.5:
            best = i

    data = levels[best]
    h, w = data.shape
    full_dd = y_range[1] - y_range[0]

    px_c0 = max(0, int((vp.c0 - x_range[0]) / full_dc * w))
    px_c1 = min(w, int((vp.c1 - x_range[0]) / full_dc * w))
    px_d0 = max(0, int((vp.d0 - y_range[0]) / full_dd * h))
    px_d1 = min(h, int((vp.d1 - y_range[0]) / full_dd * h))

    if px_c1 <= px_c0 or px_d1 <= px_d0:
        roi = np.full((render_h, render_w), np.nan, dtype=np.float32)
    else:
        roi = data[px_d0:px_d1, px_c0:px_c1]

    rh, rw = roi.shape
    if rw > render_w * 2 or rh > render_h * 2:
        img_f = PILImage.fromarray(roi, mode="F")
        img_f = img_f.resize((render_w, render_h), PILImage.BILINEAR)
        roi = np.asarray(img_f)

    cmap = get_cmap(cmap_name)
    nan_mask = np.isnan(roi)
    norm = np.clip((roi - vmin) / (vmax - vmin), 0, 1)
    rgba = (cmap(norm) * 255).astype(np.uint8)
    rgba[nan_mask] = [0, 0, 0, 255]
    rgb = rgba[:, :, :3]

    img = PILImage.fromarray(rgb, mode="RGB")
    if img.width != render_w or img.height != render_h:
        img = img.resize((render_w, render_h), PILImage.LANCZOS)
    return img


def figure_label(vp, active_map):
    """Return (label, caption, description) for the current viewport."""
    mdef = MAP_DEFS[active_map]
    c0, c1 = vp.c0, vp.c1
    d0, d1 = vp.d0, vp.d1
    dc = c1 - c0
    dd = d1 - d0

    best_match = None
    for tag, title, pc0, pc1, pd0, pd1, desc in mdef["plates"]:
        ic0 = max(c0, pc0); ic1 = min(c1, pc1)
        id0 = max(d0, pd0); id1 = min(d1, pd1)
        if ic0 < ic1 and id0 < id1:
            i_area = (ic1 - ic0) * (id1 - id0)
            v_area = dc * dd
            p_area = (pc1 - pc0) * (pd1 - pd0)
            iou = i_area / (v_area + p_area - i_area)
            if iou > 0.5:
                best_match = (tag, title, desc)

    xl, yl = mdef["x_label"], mdef["y_label"]
    if best_match:
        tag, title, desc = best_match
        label = f"@fig-{tag}"
        caption = (f"{title}  {xl} \u2208 [{c0:.3f}, {c1:.3f}], "
                   f"{yl} \u2208 [{d0:.3f}, {d1:.3f}]")
    else:
        label = "@fig-custom"
        caption = (f"{xl} \u2208 [{c0:.4f}, {c1:.4f}], "
                   f"{yl} \u2208 [{d0:.4f}, {d1:.4f}]")
        desc = ""

    return label, caption, desc


# ── Textual App ─────────────────────────────────────────────────────────

class StatusBar(Static):
    pass


class InfoPanel(Static):
    pass


class FroylandApp(App):
    """Interactive Frøyland Lyapunov map explorer with FigureWidget."""

    TITLE = "Fr\u00f8yland Lyapunov Explorer"
    CSS = """
    Screen {
        layout: vertical;
        background: $surface;
    }
    #main-row {
        height: 1fr;
    }
    #image-col {
        width: 1fr;
        height: 1fr;
    }
    #sidebar {
        width: 38;
        height: 1fr;
        border-left: solid $primary;
        padding: 0 1;
    }
    TabbedContent {
        height: 1fr;
    }
    InfoPanel {
        height: auto;
        padding: 1;
        color: $text;
    }
    .help-text {
        height: auto;
        padding: 1;
        color: $text-muted;
    }
    StatusBar {
        height: 1;
        dock: bottom;
        background: $primary-background;
        color: $text;
        padding: 0 1;
    }
    """

    BINDINGS = [
        Binding("a", "pan_left", "Pan left", show=True),
        Binding("d", "pan_right", "Pan right", show=True),
        Binding("w", "pan_up", "Pan up", show=True),
        Binding("s", "pan_down", "Pan down", show=True),
        Binding("plus", "zoom_in", "+Zoom", show=True),
        Binding("equals", "zoom_in", "+Zoom", show=False),
        Binding("minus", "zoom_out", "-Zoom", show=True),
        Binding("1", "plate_1", "Plate 1"),
        Binding("2", "plate_2", "Plate 2"),
        Binding("3", "plate_3", "Plate 3"),
        Binding("4", "plate_4", "Plate 4"),
        Binding("5", "plate_5", "Plate 5"),
        Binding("c", "cycle_cmap", "Cmap", show=True),
        Binding("r", "reset_view", "Reset", show=True),
        Binding("q", "quit", "Quit", show=True),
    ]

    active_map: reactive[str] = reactive("coupled")
    cmap_idx: reactive[int] = reactive(0)

    PAN = 0.2
    ZOOM = 1.5

    def __init__(self):
        super().__init__()
        self.pyramids = load_pyramids()
        if not self.pyramids:
            raise SystemExit(
                "No pyramid TIFFs found. Run: python lyapunov_pyramid.py\n"
                "Searched: lyapunov_pyramid.tif, circle_map_pyramid.tif"
            )
        self.active_map = "coupled" if "coupled" in self.pyramids else "circle"
        self._init_map()
        self._anim_timer: Timer | None = None
        self._render_w = 640
        self._render_h = 480

    def _init_map(self) -> None:
        mdef = MAP_DEFS[self.active_map]
        pdata = self.pyramids[self.active_map]
        self.vp = Viewport(*mdef["x_range"], *mdef["y_range"], anim_frames=8)
        self.vmin = pdata["vmin"]
        self.vmax = pdata["vmax"]
        cmap_name = mdef["default_cmap"]
        if cmap_name in CMAP_NAMES:
            self.cmap_idx = CMAP_NAMES.index(cmap_name)

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="main-row"):
            with Vertical(id="image-col"):
                yield FigureWidget(
                    caption="",
                    on_view_change=self._on_toolbar_action,
                    id="main-figure",
                )
            with Vertical(id="sidebar"):
                with TabbedContent():
                    with TabPane("Figure", id="tab-fig"):
                        yield InfoPanel(id="fig-info")
                    with TabPane("Equation", id="tab-eq"):
                        yield InfoPanel(id="eq-info")
                    with TabPane("Help", id="tab-help"):
                        yield Static(
                            "[b]Navigation[/b]\n"
                            "  a/d  Pan left/right\n"
                            "  w/s  Pan up/down\n"
                            "  +/-  Zoom in/out\n"
                            "  r    Reset view\n\n"
                            "[b]Plates[/b]\n"
                            "  1    Circle map (Plate 1)\n"
                            "  2    Coupled (Plate 2)\n"
                            "  3    Arnol\u2019d tongues (Plate 3)\n"
                            "  4    Hopf bifurcation (Plate 4)\n"
                            "  5    Nested Hopf (Plate 5)\n\n"
                            "[b]Display[/b]\n"
                            "  c    Cycle colormap\n"
                            "  q    Quit\n\n"
                            "[b]Toolbar shortcuts[/b]\n"
                            "  h    Home (reset zoom stack)\n"
                            "  \u2190/\u2192  Back/Forward in stack\n"
                            "  p    Toggle pan mode\n"
                            "  o    Toggle zoom mode\n"
                            "  Ctrl+S  Save figure",
                            classes="help-text",
                        )
        yield StatusBar(id="status-bar")
        yield Footer()

    def on_mount(self) -> None:
        self._refresh_image()
        self._update_sidebar()
        # Push initial view onto the figure's view stack
        fig = self.query_one("#main-figure", FigureWidget)
        fig.push_view(self.vp.state_dict())

    def _on_toolbar_action(self, action: str, state: dict | None) -> None:
        """Handle toolbar actions from FigureWidget."""
        if action == "home":
            state = state or {}
            if state:
                self.vp.jump(state["c0"], state["c1"], state["d0"], state["d1"])
                self._start_animation()
            else:
                self.action_reset_view()
        elif action == "back" and state:
            self.vp.jump(state["c0"], state["c1"], state["d0"], state["d1"])
            self._start_animation()
        elif action == "forward" and state:
            self.vp.jump(state["c0"], state["c1"], state["d0"], state["d1"])
            self._start_animation()

    def _refresh_image(self) -> None:
        t0 = time.perf_counter()
        mdef = MAP_DEFS[self.active_map]
        pdata = self.pyramids[self.active_map]

        img = render_roi(
            pdata["levels"], self.vp,
            mdef["x_range"], mdef["y_range"],
            self._render_w, self._render_h,
            CMAP_NAMES[self.cmap_idx],
            self.vmin, self.vmax,
        )
        dt = (time.perf_counter() - t0) * 1000

        fig = self.query_one("#main-figure", FigureWidget)
        fig.image = img

        # Update caption
        label, caption, desc = figure_label(self.vp, self.active_map)
        fig.caption = caption

        # Update status bar
        xl, yl = mdef["x_label"], mdef["y_label"]
        cname = CMAP_NAMES[self.cmap_idx]
        anim = " ~" if self.vp.is_animating else ""
        self.query_one("#status-bar", StatusBar).update(
            f" {xl}=[{self.vp.c0:.4f},{self.vp.c1:.4f}]  "
            f"{yl}=[{self.vp.d0:.4f},{self.vp.d1:.4f}]  "
            f"[{cname}]  {dt:.0f}ms{anim}"
        )

    def _update_sidebar(self) -> None:
        label, caption, desc = figure_label(self.vp, self.active_map)
        text = f"[bold cyan]{label}[/]\n{caption}"
        if desc:
            text += f"\n\n[dim]{desc}[/]"
        self.query_one("#fig-info", InfoPanel).update(text)

        mdef = MAP_DEFS[self.active_map]
        eq_lines = [
            "Map: x' = 1 - ax\u00b2 + cy,  y' = dx  (a=1.2)"
            if self.active_map == "coupled" else
            "Map: \u03b8' = \u03b8 + \u03a9 - (K/2\u03c0)sin(2\u03c0\u03b8)",
        ]
        self.query_one("#eq-info", InfoPanel).update("\n".join(eq_lines))

    def _start_animation(self) -> None:
        if self._anim_timer is None or not self._anim_timer._active:
            self._anim_timer = self.set_interval(1 / 30, self._anim_tick)

    def _anim_tick(self) -> None:
        if self.vp.step():
            self._refresh_image()
            self._update_sidebar()
        else:
            if self._anim_timer:
                self._anim_timer.stop()
                self._anim_timer = None
            # Push final view state
            fig = self.query_one("#main-figure", FigureWidget)
            fig.push_view(self.vp.state_dict())

    def _switch_map(self, name: str) -> None:
        if name not in self.pyramids:
            self.notify(f"{name} map not available", severity="warning")
            return
        if self.active_map != name:
            self.active_map = name
            self._init_map()
        self._refresh_image()
        self._update_sidebar()

    # ── Actions ─────────────────────────────────────────────────────

    def action_pan_left(self) -> None:
        self.vp.pan(-self.PAN, 0); self._start_animation()

    def action_pan_right(self) -> None:
        self.vp.pan(self.PAN, 0); self._start_animation()

    def action_pan_up(self) -> None:
        self.vp.pan(0, self.PAN); self._start_animation()

    def action_pan_down(self) -> None:
        self.vp.pan(0, -self.PAN); self._start_animation()

    def action_zoom_in(self) -> None:
        self.vp.zoom(self.ZOOM); self._start_animation()

    def action_zoom_out(self) -> None:
        self.vp.zoom(1 / self.ZOOM); self._start_animation()

    def action_plate_1(self) -> None:
        self._switch_map("circle")
        self.vp.jump(-0.5, 0.5, 0.0, 8.0); self._start_animation()

    def action_plate_2(self) -> None:
        self._switch_map("coupled")
        self.vp.jump(-1.5, 1.5, -1.0, 1.0); self._start_animation()

    def action_plate_3(self) -> None:
        self._switch_map("coupled")
        self.vp.jump(-0.661, -0.322, 0.198, 0.440); self._start_animation()

    def action_plate_4(self) -> None:
        self._switch_map("coupled")
        self.vp.jump(-0.7344, -0.6700, 0.025, 0.11); self._start_animation()

    def action_plate_5(self) -> None:
        self._switch_map("coupled")
        self.vp.jump(-0.697, -0.680, 0.0802, 0.093); self._start_animation()

    def action_cycle_cmap(self) -> None:
        self.cmap_idx = (self.cmap_idx + 1) % len(CMAP_NAMES)
        self._refresh_image()

    def action_reset_view(self) -> None:
        mdef = MAP_DEFS[self.active_map]
        self.vp.jump(*mdef["x_range"], *mdef["y_range"])
        self._start_animation()


# ── CLI ─────────────────────────────────────────────────────────────────

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Fr\u00f8yland Lyapunov map explorer"
    )
    parser.add_argument(
        "--web", "-w", action="store_true",
        help="Serve in browser via ImageServer",
    )
    parser.add_argument(
        "--port", type=int, default=8000,
        help="Port for web mode (default: 8000)",
    )
    parser.add_argument(
        "--host", default="localhost",
        help="Host for web mode (default: localhost)",
    )
    args = parser.parse_args()

    if args.web:
        from textual_image_web.serve import ImageServer

        cmd = f"{sys.executable} {__file__}"
        server = ImageServer(
            cmd,
            host=args.host,
            port=args.port,
            title="Fr\u00f8yland Lyapunov Explorer",
        )
        print(f"Serving at http://{args.host}:{args.port}")
        server.serve()
    else:
        app = FroylandApp()
        app.run()


if __name__ == "__main__":
    main()
