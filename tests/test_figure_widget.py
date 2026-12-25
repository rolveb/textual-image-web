"""Tests for figure_widget module."""
import pytest
from PIL import Image

from textual_image_web.figure_widget import (
    FigureWidget,
    FigureTabs,
    FigureToolbar,
    ViewStack,
)


# ── ViewStack tests ─────────────────────────────────────────────────────

class TestViewStack:
    def test_empty_stack(self):
        vs = ViewStack()
        assert vs.current is None
        assert vs.home() is None
        assert vs.back() is None
        assert vs.forward() is None

    def test_push_and_current(self):
        vs = ViewStack()
        vs.push({"x": 1})
        assert vs.current == {"x": 1}

    def test_back_and_forward(self):
        vs = ViewStack()
        vs.push({"x": 1})
        vs.push({"x": 2})
        vs.push({"x": 3})
        assert vs.current == {"x": 3}
        assert vs.back() == {"x": 2}
        assert vs.back() == {"x": 1}
        assert vs.back() is None  # already at start
        assert vs.forward() == {"x": 2}
        assert vs.forward() == {"x": 3}
        assert vs.forward() is None  # already at end

    def test_home(self):
        vs = ViewStack()
        vs.push({"x": 1})
        vs.push({"x": 2})
        vs.push({"x": 3})
        assert vs.home() == {"x": 1}
        assert vs.current == {"x": 1}

    def test_push_truncates_forward(self):
        vs = ViewStack()
        vs.push({"x": 1})
        vs.push({"x": 2})
        vs.push({"x": 3})
        vs.back()  # at 2
        vs.back()  # at 1
        vs.push({"x": 99})  # should truncate 2, 3
        assert vs.current == {"x": 99}
        assert vs.forward() is None  # forward history gone

    def test_single_item(self):
        vs = ViewStack()
        vs.push({"x": 1})
        assert vs.home() == {"x": 1}
        assert vs.back() is None
        assert vs.forward() is None


# ── FigureWidget class tests ────────────────────────────────────────────

class TestFigureWidgetClass:
    """Test FigureWidget attributes without mounting."""

    def test_init_default(self):
        fw = FigureWidget()
        assert fw.image is None
        assert fw.caption == ""
        assert fw.mode == ""

    def test_init_with_image(self):
        img = Image.new("RGB", (100, 100), "red")
        fw = FigureWidget(image=img, caption="test caption")
        assert fw.image is img
        assert fw.caption == "test caption"

    def test_view_stack_integration(self):
        fw = FigureWidget()
        fw.push_view({"c0": 0, "c1": 1, "d0": 0, "d1": 1})
        fw.push_view({"c0": 0.2, "c1": 0.8, "d0": 0.2, "d1": 0.8})
        assert fw._view_stack.current["c0"] == 0.2
        state = fw._view_stack.back()
        assert state["c0"] == 0

    def test_image_setter(self):
        img1 = Image.new("RGB", (100, 100), "red")
        img2 = Image.new("RGB", (200, 200), "blue")
        fw = FigureWidget(image=img1)
        assert fw.image.size == (100, 100)
        fw._image = img2  # direct set (setter calls _update_display which needs mount)
        assert fw.image.size == (200, 200)


# ── FigureToolbar tests (class-level) ──────────────────────────────────

class TestFigureToolbarMessage:
    def test_toolbar_action_message(self):
        msg = FigureToolbar.ToolbarAction("home")
        assert msg.action == "home"

    def test_view_changed_message(self):
        msg = FigureWidget.ViewChanged("zoom", {"x": 1})
        assert msg.action == "zoom"
        assert msg.state == {"x": 1}

    def test_save_requested_message(self):
        msg = FigureWidget.SaveRequested()
        assert isinstance(msg, FigureWidget.SaveRequested)
