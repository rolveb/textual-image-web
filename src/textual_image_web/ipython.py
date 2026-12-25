"""IPython/Jupyter display integration for textual-image-web.

Provides a matplotlib backend and IPython hooks that render figures
inline in the terminal (via sixel or img2sixel) or as PNGs in Jupyter.

Supports both plt.show() (explicit) and plt.ion() (interactive mode,
auto-redraw on every cell execution when figures are stale).

Usage in IPython/Jupyter::

    # Activate (once per session)
    from textual_image_web.ipython import activate
    activate()

    # Explicit show
    import matplotlib.pyplot as plt
    plt.plot([1, 2, 3], [1, 4, 9])
    plt.show()

    # Interactive mode: auto-redraws after each command
    plt.ion()
    plt.plot([1, 2, 3])   # auto-displayed
    plt.title("hello")    # auto-redisplayed (figure is stale)

Usage as IPython extension::

    %load_ext textual_image_web.ipython

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess


# ── Rendering backends ──────────────────────────────────────────────────

def _terminal_pixel_size() -> tuple[int, int, int, int]:
    """Get terminal rows, cols, xpix, ypix. Falls back to estimates."""
    sz = shutil.get_terminal_size()
    rows, cols = sz.lines, sz.columns
    xpix, ypix = 0, 0

    # Try ioctl
    try:
        import struct, fcntl, termios, sys
        data = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, bytes(8))
        r, c, xp, yp = struct.unpack("HHHH", data)
        if xp > 0 and yp > 0:
            return r, c, xp, yp
    except Exception:
        pass

    # Estimate from cell size
    if xpix == 0:
        xpix = cols * 9
        ypix = rows * 18
    return rows, cols, xpix, ypix


def _render_figure_sixel(figure, scale: float = 0.75) -> None:
    """Render a matplotlib figure as sixel via img2sixel."""
    buf = io.BytesIO()
    figure.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    buf.seek(0)

    rows, cols, xpix, ypix = _terminal_pixel_size()
    max_h = int(ypix * scale)

    fig_w, fig_h = figure.get_size_inches()
    aspect = fig_h / fig_w
    scaled_h = int(xpix * aspect)

    if scaled_h <= max_h:
        cmd = ["img2sixel", "-w", str(xpix)]
    else:
        cmd = ["img2sixel", "-h", str(max_h)]

    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p.communicate(input=buf.getvalue())
    print(flush=True)


def _render_figure_ipython(figure) -> None:
    """Render a matplotlib figure as inline PNG via IPython display."""
    from IPython.display import display, Image as IPImage

    buf = io.BytesIO()
    figure.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    buf.seek(0)
    display(IPImage(data=buf.getvalue(), format="png"))


def _get_renderer():
    """Choose the best figure renderer for the current environment."""
    # In Jupyter notebook/lab, use IPython display
    try:
        from IPython import get_ipython
        ip = get_ipython()
        if ip and ip.__class__.__name__ == "ZMQInteractiveShell":
            return _render_figure_ipython
    except ImportError:
        pass

    # In terminal, prefer sixel via img2sixel
    if shutil.which("img2sixel"):
        return _render_figure_sixel

    # Fallback to IPython display (works in some terminals)
    return _render_figure_ipython


# ── Matplotlib backend ──────────────────────────────────────────────────

def _install_backend() -> bool:
    """Install a custom matplotlib backend for inline rendering.

    Returns True if successful.
    """
    try:
        import matplotlib
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.backend_bases import FigureManagerBase
        from matplotlib._pylab_helpers import Gcf
        from matplotlib.backend_bases import _Backend
    except ImportError:
        return False

    renderer = _get_renderer()

    class _InlineManager(FigureManagerBase):
        def show(self):
            renderer(self.canvas.figure)

    class _InlineCanvas(FigureCanvasAgg):
        manager_class = _InlineManager

    @_Backend.export
    class _BackendInline(_Backend):
        FigureCanvas = _InlineCanvas
        FigureManager = _InlineManager
        mainloop = staticmethod(lambda: None)

        @classmethod
        def show(cls, *args, **kwargs):
            # Render all figures but do NOT close them.
            # Closing would break plt.ion() interactive mode where
            # figures persist and auto-redraw on stale.
            for manager in Gcf.get_all_fig_managers():
                renderer(manager.canvas.figure)
                manager.canvas.figure.stale = False

    # Register this module as a matplotlib backend
    # matplotlib.use("module://textual_image_web.ipython") would work
    # but we inject directly to avoid import-order issues
    import sys
    sys.modules["textual_image_web._mpl_backend"] = type(sys)(
        "textual_image_web._mpl_backend"
    )
    mod = sys.modules["textual_image_web._mpl_backend"]
    mod.FigureCanvas = _InlineCanvas
    mod.FigureManager = _InlineManager
    mod._BackendInline = _BackendInline

    matplotlib.use("module://textual_image_web._mpl_backend")
    return True


# ── Post-execute hook (plt.ion() support) ───────────────────────────────

def _make_post_execute_hook():
    """Create a post_execute hook that auto-renders stale figures in interactive mode.

    This is the plt.ion() magic: after every cell/command, if interactive mode
    is on and any figure is stale (modified since last render), it gets
    re-rendered automatically. Figures are NOT closed — they stay open for
    further modification.
    """
    renderer = _get_renderer()

    def _auto_render_stale_figures(*args, **kwargs):
        import matplotlib
        if not matplotlib.is_interactive():
            return

        from matplotlib._pylab_helpers import Gcf
        for manager in Gcf.get_all_fig_managers():
            fig = manager.canvas.figure
            if fig.stale:
                renderer(fig)
                fig.stale = False

    return _auto_render_stale_figures


# ── PIL display ─────────────────────────────────────────────────────────

def _pil_to_png_bytes(image) -> bytes:
    """Convert a PIL Image to PNG bytes."""
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _pil_repr_png(self) -> bytes:
    """PNG representation for PIL Images in IPython."""
    return _pil_to_png_bytes(self)


def _pil_repr_html(self) -> str:
    """HTML representation for PIL Images in IPython."""
    import base64
    png = _pil_to_png_bytes(self)
    b64 = base64.b64encode(png).decode("ascii")
    w, h = self.size
    return (
        f'<img src="data:image/png;base64,{b64}" '
        f'width="{w}" height="{h}" '
        f'style="image-rendering: pixelated;" />'
    )


# ── Activation ──────────────────────────────────────────────────────────

def activate(sixel_scale: float = 0.75) -> None:
    """Activate inline image display for IPython.

    This:
    1. Installs a custom matplotlib backend (sixel in terminal, PNG in Jupyter)
    2. Registers a post_execute hook for plt.ion() auto-redraw
    3. Adds _repr_png_ to PIL.Image.Image for automatic display

    Args:
        sixel_scale: Maximum height as fraction of terminal height (0.0-1.0).
            Only used for sixel rendering.
    """
    # 1. PIL display
    try:
        from PIL import Image
        Image.Image._repr_png_ = _pil_repr_png
        Image.Image._repr_html_ = _pil_repr_html
    except ImportError:
        pass

    # 2. Matplotlib backend
    _install_backend()

    # 3. Post-execute hook for plt.ion()
    try:
        from IPython import get_ipython
        ip = get_ipython()
        if ip is not None:
            hook = _make_post_execute_hook()
            ip.events.register("post_execute", hook)
    except ImportError:
        pass

    # 4. IPython formatters for PIL
    try:
        from IPython import get_ipython
        ip = get_ipython()
        if ip is not None:
            from PIL import Image
            fmt = ip.display_formatter.formatters.get("image/png")
            if fmt:
                fmt.for_type(Image.Image, _pil_to_png_bytes)
    except (ImportError, AttributeError):
        pass


def load_ipython_extension(ipython) -> None:
    """IPython extension entry point. Called by %load_ext."""
    activate()


def unload_ipython_extension(ipython) -> None:
    """IPython extension cleanup. Called by %unload_ext."""
    try:
        from PIL import Image
        for attr in ("_repr_png_", "_repr_html_"):
            if hasattr(Image.Image, attr):
                delattr(Image.Image, attr)
    except ImportError:
        pass

    try:
        from IPython import get_ipython
        ip = get_ipython()
        if ip:
            callbacks = ip.events.callbacks.get("post_execute", [])
            ip.events.callbacks["post_execute"] = [
                cb for cb in callbacks
                if not getattr(cb, "__name__", "").startswith("_auto_render")
            ]
    except (ImportError, AttributeError):
        pass
