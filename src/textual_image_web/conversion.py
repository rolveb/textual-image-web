"""Image conversion utilities.

Convert various image types (PIL, matplotlib, numpy, paths) to PIL Images.
"""

import base64
import io
from pathlib import Path
from typing import Union
from PIL import Image
import numpy as np


ImageSource = Union[Image.Image, Path, str, np.ndarray, "matplotlib.figure.Figure"]  # noqa: F821


def to_pil_image(source: ImageSource) -> Image.Image:
    """Convert various image sources to PIL Image.
    
    Args:
        source: Image source (PIL Image, file path, numpy array, or matplotlib figure)
        
    Returns:
        PIL.Image.Image: Converted PIL Image
        
    Raises:
        ValueError: If source type is not supported
        FileNotFoundError: If file path doesn't exist
        
    Examples:
        >>> from PIL import Image
        >>> img = to_pil_image("path/to/image.png")
        >>> img = to_pil_image(numpy_array)
        >>> import matplotlib.pyplot as plt
        >>> fig, ax = plt.subplots()
        >>> img = to_pil_image(fig)
    """
    # Already a PIL Image
    if isinstance(source, Image.Image):
        return source
    
    # File path (string or Path)
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"Image file not found: {path}")
        return Image.open(path)
    
    # NumPy array
    if isinstance(source, np.ndarray):
        return _numpy_to_pil(source)
    
    # Matplotlib figure
    if hasattr(source, "savefig"):  # Duck typing for matplotlib figures
        return _matplotlib_to_pil(source)
    
    raise ValueError(f"Unsupported image source type: {type(source)}")


def _numpy_to_pil(array: np.ndarray) -> Image.Image:
    """Convert numpy array to PIL Image.
    
    Args:
        array: NumPy array (2D grayscale or 3D RGB/RGBA)
        
    Returns:
        PIL.Image.Image: Converted image
    """
    # Normalize to 0-255 range if needed
    if array.dtype == np.float32 or array.dtype == np.float64:
        if array.max() <= 1.0:
            array = (array * 255).astype(np.uint8)
        else:
            array = array.astype(np.uint8)
    
    # 2D grayscale
    if array.ndim == 2:
        return Image.fromarray(array, mode="L")
    
    # 3D color
    if array.ndim == 3:
        if array.shape[2] == 3:  # RGB
            return Image.fromarray(array, mode="RGB")
        elif array.shape[2] == 4:  # RGBA
            return Image.fromarray(array, mode="RGBA")
    
    raise ValueError(f"Unsupported array shape: {array.shape}")


def _matplotlib_to_pil(figure) -> Image.Image:
    """Convert matplotlib figure to PIL Image.
    
    Args:
        figure: Matplotlib figure object
        
    Returns:
        PIL.Image.Image: Converted image
    """
    buf = io.BytesIO()
    figure.savefig(buf, format="png", bbox_inches="tight")
    buf.seek(0)
    return Image.open(buf)


def pil_to_base64(image: Image.Image, format: str = "PNG", quality: int = 85) -> str:
    """Convert PIL Image to base64 data URI string.
    
    Args:
        image: PIL Image to convert
        format: Image format (PNG, JPEG, etc.)
        quality: JPEG quality (1-100), ignored for PNG
        
    Returns:
        str: Base64 data URI string (e.g., "data:image/png;base64,...")
        
    Example:
        >>> img = Image.open("test.png")
        >>> data_uri = pil_to_base64(img)
        >>> # Use in HTML: <img src="{data_uri}" />
    """
    buf = io.BytesIO()
    save_kwargs = {"format": format}
    
    if format.upper() == "JPEG":
        save_kwargs["quality"] = quality
        # Convert RGBA to RGB for JPEG
        if image.mode == "RGBA":
            rgb_image = Image.new("RGB", image.size, (255, 255, 255))
            rgb_image.paste(image, mask=image.split()[3])  # Use alpha as mask
            image = rgb_image
    
    image.save(buf, **save_kwargs)
    buf.seek(0)
    
    b64_data = base64.b64encode(buf.read()).decode("utf-8")
    mime_type = f"image/{format.lower()}"
    
    return f"data:{mime_type};base64,{b64_data}"


def resize_for_display(
    image: Image.Image,
    max_width: int = 800,
    max_height: int = 600,
    keep_aspect: bool = True,
) -> Image.Image:
    """Resize image for display while maintaining aspect ratio.
    
    Args:
        image: PIL Image to resize
        max_width: Maximum width in pixels
        max_height: Maximum height in pixels
        keep_aspect: Whether to maintain aspect ratio
        
    Returns:
        PIL.Image.Image: Resized image
    """
    if image.width <= max_width and image.height <= max_height:
        return image
    
    if keep_aspect:
        image.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
        return image
    else:
        return image.resize((max_width, max_height), Image.Resampling.LANCZOS)
