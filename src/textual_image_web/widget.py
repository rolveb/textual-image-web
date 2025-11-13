"""WebImageWidget for displaying images in Textual apps.

Automatically selects the best rendering method based on terminal capabilities.
"""

from pathlib import Path
from typing import Optional, Union

from textual.widget import Widget
from textual.widgets import Static
from PIL import Image

from textual_image_web.detection import detect_terminal_capabilities, should_use_textual_image
from textual_image_web.conversion import to_pil_image, pil_to_base64, resize_for_display, ImageSource


class WebImageWidget(Widget):
    """Image widget that works in both terminal and web modes.
    
    Automatically detects terminal capabilities and uses the best rendering method:
    - Terminal graphics (Kitty, Sixel, iTerm2) via textual-image
    - Web fallback for unsupported terminals or web mode
    
    Args:
        source: Image source (PIL Image, file path, numpy array, or matplotlib figure)
        max_width: Maximum width for display (pixels)
        max_height: Maximum height for display (pixels)
        alt_text: Alternative text for accessibility
        
    Example:
        ```python
        from textual.app import App
        from textual_image_web import WebImageWidget
        
        class MyApp(App):
            def compose(self):
                yield WebImageWidget("path/to/image.png")
        
        MyApp().run()
        ```
    """
    
    DEFAULT_CSS = """
    WebImageWidget {
        width: auto;
        height: auto;
    }
    
    WebImageWidget > Static {
        width: 100%;
        height: 100%;
    }
    """
    
    def __init__(
        self,
        source: ImageSource,
        max_width: int = 800,
        max_height: int = 600,
        alt_text: str = "Image",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.source = source
        self.max_width = max_width
        self.max_height = max_height
        self.alt_text = alt_text
        self._pil_image: Optional[Image.Image] = None
        self._rendering_method: Optional[str] = None
    
    def on_mount(self) -> None:
        """Initialize the widget when mounted."""
        try:
            # Convert source to PIL Image
            self._pil_image = to_pil_image(self.source)
            
            # Resize if needed
            self._pil_image = resize_for_display(
                self._pil_image,
                self.max_width,
                self.max_height,
            )
            
            # Detect capabilities and render
            self._render_image()
            
        except Exception as e:
            # Show error message
            self.mount(Static(f"[red]Error loading image: {e}[/red]"))
    
    def _render_image(self) -> None:
        """Render the image using the best available method."""
        caps = detect_terminal_capabilities()
        
        if should_use_textual_image():
            self._render_with_textual_image(caps.best_protocol)
        else:
            self._render_web_fallback()
    
    def _render_with_textual_image(self, protocol: Optional[str]) -> None:
        """Render using textual-image package.
        
        Args:
            protocol: Graphics protocol to use (kitty, sixel, iterm2)
        """
        try:
            # Lazy import to avoid issues if textual-image isn't installed
            from textual_image.widget import Image as TextualImage
            
            self._rendering_method = f"textual-image ({protocol})"
            
            # Create temporary file for textual-image
            # (textual-image expects file paths)
            import tempfile
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                self._pil_image.save(tmp.name, "PNG")
                tmp_path = tmp.name
            
            # Mount the textual-image widget
            self.mount(TextualImage(tmp_path))
            
        except ImportError:
            # Fallback to web if textual-image not installed
            self._render_web_fallback()
        except Exception as e:
            # Fallback on any error
            self.log.warning(f"textual-image rendering failed: {e}, falling back to web")
            self._render_web_fallback()
    
    def _render_web_fallback(self) -> None:
        """Render using web fallback (base64 data URI)."""
        self._rendering_method = "web (base64)"
        
        # Convert to base64 data URI
        data_uri = pil_to_base64(self._pil_image)
        
        # Create markup for web display
        # Note: This is a placeholder - actual web rendering would need
        # integration with textual-web to inject HTML/CSS
        markup = f"[dim]Image: {self.alt_text}[/dim]\n"
        markup += f"[dim]Size: {self._pil_image.width}x{self._pil_image.height}[/dim]\n"
        markup += f"[dim]Method: {self._rendering_method}[/dim]\n"
        markup += "[dim italic]Note: Web rendering requires textual-web integration[/dim]"
        
        self.mount(Static(markup))
    
    def refresh_image(self, new_source: Optional[ImageSource] = None) -> None:
        """Refresh the displayed image.
        
        Args:
            new_source: Optional new image source. If None, reloads current source.
        """
        if new_source is not None:
            self.source = new_source
        
        # Remove existing children
        self.remove_children()
        
        # Re-render
        self.on_mount()
