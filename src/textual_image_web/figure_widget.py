"""Interactive matplotlib figure widget for Textual apps.

Works in both terminal (sixel) and browser (web overlay) modes.
Provides a toolbar, keyboard shortcuts, figure captions, and
resize handling that mirrors matplotlib's default UI.

Usage::

    from textual_image_web.figure_widget import FigureWidget, FigureTabs
    from PIL import Image

    class MyApp(App):
        def compose(self):
            with FigureTabs():
                yield FigureWidget(some_pil_image, caption="Plot 1", id="fig1")
                yield FigureWidget(another_image, caption="Plot 2", id="fig2")

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import io
import logging
import os
from pathlib import Path
from typing import Callable, Optional

from PIL import Image as PILImage
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.geometry import Size
from textual.message import Message
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import Button, Static, TabbedContent, TabPane

from textual_image_web.conversion import pil_to_base64
from textual_image_web.widget import _is_web_driver

logger = logging.getLogger(__name__)


# ── Toolbar ─────────────────────────────────────────────────────────────


class FigureToolbar(Horizontal):
    """Matplotlib-style toolbar for figure widgets.

    Provides Home, Back, Forward, Pan, Zoom, and Save buttons.
    Active mode (pan/zoom) is highlighted.
    """

    DEFAULT_CSS = """
    FigureToolbar {
        height: 1;
        dock: top;
        background: $surface;
        padding: 0 1;
    }
    FigureToolbar Button {
        min-width: 5;
        height: 1;
        margin: 0 0;
        border: none;
        background: $surface;
        color: $text-muted;
    }
    FigureToolbar Button:hover {
        background: $primary-background;
        color: $text;
    }
    FigureToolbar Button.-active {
        background: $primary;
        color: $text;
    }
    FigureToolbar .tb-sep {
        width: 1;
        height: 1;
        color: $text-muted;
    }
    """

    class ToolbarAction(Message):
        """Sent when a toolbar button is pressed."""

        def __init__(self, action: str) -> None:
            super().__init__()
            self.action = action

    def compose(self) -> ComposeResult:
        yield Button("\u2302", id="tb-home", classes="tb-btn")       # Home
        yield Button("\u25c0", id="tb-back", classes="tb-btn")       # Back
        yield Button("\u25b6", id="tb-forward", classes="tb-btn")    # Forward
        yield Static("\u2502", classes="tb-sep")
        yield Button("\u2726", id="tb-pan", classes="tb-btn")        # Pan
        yield Button("\U0001f50d", id="tb-zoom", classes="tb-btn")   # Zoom
        yield Static("\u2502", classes="tb-sep")
        yield Button("\U0001f4be", id="tb-save", classes="tb-btn")   # Save
        yield Button("\u21bb", id="tb-refresh", classes="tb-btn")    # Refresh

    def on_button_pressed(self, event: Button.Pressed) -> None:
        action_map = {
            "tb-home": "home",
            "tb-back": "back",
            "tb-forward": "forward",
            "tb-pan": "pan",
            "tb-zoom": "zoom",
            "tb-save": "save",
            "tb-refresh": "refresh",
        }
        action = action_map.get(event.button.id, "")
        if action:
            self.post_message(self.ToolbarAction(action))
            event.stop()

    def set_active_mode(self, mode: str) -> None:
        """Highlight the active mode button (pan/zoom/none)."""
        for btn_id in ("tb-pan", "tb-zoom"):
            btn = self.query_one(f"#{btn_id}", Button)
            btn.remove_class("-active")
        if mode in ("pan", "zoom"):
            self.query_one(f"#tb-{mode}", Button).add_class("-active")


# ── View stack (Home/Back/Forward) ──────────────────────────────────────


class ViewStack:
    """Manages a stack of view states for Home/Back/Forward navigation."""

    def __init__(self) -> None:
        self._stack: list[dict] = []
        self._pos: int = -1

    def push(self, state: dict) -> None:
        """Push a new view state, truncating any forward history."""
        self._pos += 1
        self._stack = self._stack[: self._pos]
        self._stack.append(state)

    def home(self) -> Optional[dict]:
        """Return to the first view state."""
        if self._stack:
            self._pos = 0
            return self._stack[0]
        return None

    def back(self) -> Optional[dict]:
        """Go back one step."""
        if self._pos > 0:
            self._pos -= 1
            return self._stack[self._pos]
        return None

    def forward(self) -> Optional[dict]:
        """Go forward one step."""
        if self._pos < len(self._stack) - 1:
            self._pos += 1
            return self._stack[self._pos]
        return None

    @property
    def current(self) -> Optional[dict]:
        if 0 <= self._pos < len(self._stack):
            return self._stack[self._pos]
        return None


# ── FigureWidget ────────────────────────────────────────────────────────


class FigureWidget(Widget):
    """Interactive matplotlib-style figure widget.

    Wraps a PIL Image with a toolbar, caption, and keyboard shortcuts.
    Auto-detects terminal vs web mode for rendering.

    Features:
        - Toolbar: Home, Back, Forward, Pan, Zoom, Save, Refresh
        - Keyboard shortcuts matching matplotlib defaults
        - Figure caption below the image
        - View stack for navigating between zoom/pan states
        - Works in both terminal (sixel) and browser (web overlay)

    Messages:
        FigureWidget.ViewChanged: Sent when the view state changes
            (e.g., after pan/zoom/home). Includes the action name.
        FigureWidget.SaveRequested: Sent when user clicks Save.
    """

    DEFAULT_CSS = """
    FigureWidget {
        width: 1fr;
        height: 1fr;
        layout: vertical;
    }
    FigureWidget .figure-canvas {
        width: 1fr;
        height: 1fr;
    }
    FigureWidget .figure-caption {
        height: auto;
        max-height: 3;
        padding: 0 1;
        color: $text-muted;
        text-style: italic;
    }
    """

    BINDINGS = [
        Binding("h", "fig_home", "Home", show=False),
        Binding("home", "fig_home", "Home", show=False),
        Binding("r", "fig_home", "Home", show=False),
        Binding("left", "fig_back", "Back", show=False),
        Binding("right", "fig_forward", "Forward", show=False),
        Binding("p", "fig_pan", "Pan", show=False),
        Binding("o", "fig_zoom", "Zoom", show=False),
        Binding("ctrl+s", "fig_save", "Save", show=False),
        Binding("g", "fig_grid", "Grid", show=False),
    ]

    class ViewChanged(Message):
        """Sent when toolbar action triggers a view change."""

        def __init__(self, action: str, state: Optional[dict] = None) -> None:
            super().__init__()
            self.action = action
            self.state = state

    class SaveRequested(Message):
        """Sent when user requests to save the figure."""
        pass

    # Reactive properties
    caption: reactive[str] = reactive("")
    mode: reactive[str] = reactive("")  # "", "pan", "zoom"

    def __init__(
        self,
        image: Optional[PILImage.Image] = None,
        caption: str = "",
        on_view_change: Optional[Callable[[str, Optional[dict]], None]] = None,
        show_toolbar: bool = True,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._image: Optional[PILImage.Image] = image
        self.caption = caption
        self._on_view_change = on_view_change
        self._show_toolbar = show_toolbar
        self._view_stack = ViewStack()
        self._image_widget: Optional[Widget] = None
        self._is_web = _is_web_driver()

    @property
    def image(self) -> Optional[PILImage.Image]:
        return self._image

    @image.setter
    def image(self, value: Optional[PILImage.Image]) -> None:
        self._image = value
        self._update_display()

    def compose(self) -> ComposeResult:
        if self._show_toolbar:
            yield FigureToolbar()
        yield Vertical(classes="figure-canvas")
        if self.caption:
            yield Static(self.caption, classes="figure-caption")

    def on_mount(self) -> None:
        self._setup_image_widget()
        if self._image:
            self._update_display()

    def _setup_image_widget(self) -> None:
        """Create the appropriate image widget for the current mode."""
        canvas = self.query_one(".figure-canvas")

        if self._is_web:
            from textual_image_web.widget import WebImageWidget
            self._image_widget = WebImageWidget(
                self._image or PILImage.new("RGB", (1, 1)),
                id="fig-img",
            )
        else:
            from textual_image_web.fast_widget import FastImageWidget
            self._image_widget = FastImageWidget(
                self._image,
                id="fig-img",
            )
        canvas.mount(self._image_widget)

    def _update_display(self) -> None:
        """Update the rendered image."""
        if self._image_widget is None:
            return

        if self._is_web:
            from textual_image_web.widget import WebImageWidget
            if isinstance(self._image_widget, WebImageWidget):
                self._image_widget.refresh_image(self._image)
        else:
            from textual_image_web.fast_widget import FastImageWidget
            if isinstance(self._image_widget, FastImageWidget):
                self._image_widget.image = self._image

    def push_view(self, state: dict) -> None:
        """Push a view state onto the navigation stack."""
        self._view_stack.push(state)

    def watch_caption(self, value: str) -> None:
        try:
            caption_widget = self.query_one(".figure-caption", Static)
            caption_widget.update(value)
        except Exception:
            pass

    # ── Toolbar handling ────────────────────────────────────────────

    def on_figure_toolbar_toolbar_action(
        self, event: FigureToolbar.ToolbarAction
    ) -> None:
        action = event.action
        if action == "home":
            self.action_fig_home()
        elif action == "back":
            self.action_fig_back()
        elif action == "forward":
            self.action_fig_forward()
        elif action == "pan":
            self.action_fig_pan()
        elif action == "zoom":
            self.action_fig_zoom()
        elif action == "save":
            self.action_fig_save()
        elif action == "refresh":
            self._update_display()

    # ── Actions ─────────────────────────────────────────────────────

    def action_fig_home(self) -> None:
        state = self._view_stack.home()
        self._emit_view_changed("home", state)

    def action_fig_back(self) -> None:
        state = self._view_stack.back()
        if state:
            self._emit_view_changed("back", state)

    def action_fig_forward(self) -> None:
        state = self._view_stack.forward()
        if state:
            self._emit_view_changed("forward", state)

    def action_fig_pan(self) -> None:
        self.mode = "pan" if self.mode != "pan" else ""
        if self._show_toolbar:
            self.query_one(FigureToolbar).set_active_mode(self.mode)
        self._emit_view_changed("pan_mode", {"mode": self.mode})

    def action_fig_zoom(self) -> None:
        self.mode = "zoom" if self.mode != "zoom" else ""
        if self._show_toolbar:
            self.query_one(FigureToolbar).set_active_mode(self.mode)
        self._emit_view_changed("zoom_mode", {"mode": self.mode})

    def action_fig_save(self) -> None:
        self.post_message(self.SaveRequested())
        if self._image:
            # Save to file
            path = Path("figure_export.png")
            self._image.save(path, "PNG")
            self.notify(f"Saved to {path.resolve()}")

    def action_fig_grid(self) -> None:
        self._emit_view_changed("grid", None)

    def _emit_view_changed(self, action: str, state: Optional[dict]) -> None:
        self.post_message(self.ViewChanged(action, state))
        if self._on_view_change:
            self._on_view_change(action, state)


# ── FigureTabs ──────────────────────────────────────────────────────────


class FigureTabs(Widget):
    """Container that manages multiple FigureWidgets in tabs.

    Usage::

        class MyApp(App):
            def compose(self):
                with FigureTabs(id="figures"):
                    pass  # Figures added dynamically

            def on_mount(self):
                tabs = self.query_one(FigureTabs)
                tabs.add_figure(some_image, "Plot 1", "fig1")
                tabs.add_figure(other_image, "Plot 2", "fig2")
    """

    DEFAULT_CSS = """
    FigureTabs {
        width: 1fr;
        height: 1fr;
    }
    FigureTabs TabbedContent {
        height: 1fr;
    }
    """

    def __init__(
        self,
        on_view_change: Optional[Callable[[str, Optional[dict]], None]] = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self._on_view_change = on_view_change
        self._figure_count = 0

    def compose(self) -> ComposeResult:
        yield TabbedContent()

    def add_figure(
        self,
        image: PILImage.Image,
        title: str = "",
        fig_id: str = "",
        caption: str = "",
    ) -> FigureWidget:
        """Add a new figure tab.

        Returns the FigureWidget for further customization.
        """
        self._figure_count += 1
        if not fig_id:
            fig_id = f"fig-{self._figure_count}"
        if not title:
            title = f"Figure {self._figure_count}"

        fig_widget = FigureWidget(
            image=image,
            caption=caption,
            on_view_change=self._on_view_change,
            id=fig_id,
        )

        pane = TabPane(title, id=f"tab-{fig_id}")
        pane.compose_add_child(fig_widget)

        tabbed = self.query_one(TabbedContent)
        tabbed.add_pane(pane)

        return fig_widget

    def get_figure(self, fig_id: str) -> Optional[FigureWidget]:
        """Get a FigureWidget by its ID."""
        try:
            return self.query_one(f"#{fig_id}", FigureWidget)
        except Exception:
            return None

    @property
    def active_figure(self) -> Optional[FigureWidget]:
        """Get the currently visible FigureWidget."""
        try:
            tabbed = self.query_one(TabbedContent)
            active = tabbed.active
            if active:
                pane = tabbed.query_one(f"#{active}", TabPane)
                return pane.query_one(FigureWidget)
        except Exception:
            pass
        return None
