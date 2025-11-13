"""Basic tests for textual-image-web package."""

import pytest
from PIL import Image
import numpy as np

import textual_image_web
from textual_image_web import WebImageWidget, detect_terminal_capabilities, TerminalCapabilities
from textual_image_web.conversion import to_pil_image, pil_to_base64, resize_for_display


def test_import():
    """Test that package can be imported."""
    assert textual_image_web.__version__ == "0.1.0"


def test_detect_terminal_capabilities():
    """Test terminal capability detection."""
    caps = detect_terminal_capabilities()
    assert isinstance(caps, TerminalCapabilities)
    assert isinstance(caps.terminal_type, str)
    assert isinstance(caps.supports_graphics, bool)
    assert caps.best_protocol in [None, "kitty", "sixel", "iterm2", "web"]


def test_to_pil_image_from_pil():
    """Test converting PIL Image to PIL Image (no-op)."""
    img = Image.new("RGB", (100, 100), color="red")
    result = to_pil_image(img)
    assert result is img


def test_to_pil_image_from_numpy_rgb():
    """Test converting numpy RGB array to PIL Image."""
    array = np.zeros((100, 100, 3), dtype=np.uint8)
    array[:, :, 0] = 255  # Red channel
    
    img = to_pil_image(array)
    assert isinstance(img, Image.Image)
    assert img.mode == "RGB"
    assert img.size == (100, 100)


def test_to_pil_image_from_numpy_grayscale():
    """Test converting numpy grayscale array to PIL Image."""
    array = np.ones((100, 100), dtype=np.uint8) * 128
    
    img = to_pil_image(array)
    assert isinstance(img, Image.Image)
    assert img.mode == "L"
    assert img.size == (100, 100)


def test_to_pil_image_invalid_source():
    """Test that invalid source raises ValueError."""
    with pytest.raises(ValueError):
        to_pil_image(12345)


def test_pil_to_base64():
    """Test converting PIL Image to base64 data URI."""
    img = Image.new("RGB", (10, 10), color="blue")
    data_uri = pil_to_base64(img)
    
    assert isinstance(data_uri, str)
    assert data_uri.startswith("data:image/png;base64,")
    assert len(data_uri) > 50  # Should have substantial base64 data


def test_resize_for_display_no_resize_needed():
    """Test resize when image is already small enough."""
    img = Image.new("RGB", (100, 100))
    result = resize_for_display(img, max_width=200, max_height=200)
    
    # Should return same image
    assert result.size == (100, 100)


def test_resize_for_display_resize_needed():
    """Test resize when image exceeds max dimensions."""
    img = Image.new("RGB", (1000, 1000))
    result = resize_for_display(img, max_width=500, max_height=500)
    
    # Should be resized
    assert result.width <= 500
    assert result.height <= 500


def test_widget_creation():
    """Test WebImageWidget can be created."""
    img = Image.new("RGB", (100, 100))
    widget = WebImageWidget(img)
    
    assert widget.source is img
    assert widget.max_width == 800
    assert widget.max_height == 600
    assert widget.alt_text == "Image"
