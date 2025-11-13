"""Quarto QMD document viewer for Textual with inline image support.

Renders Quarto markdown documents in the terminal with:
- Rich markdown formatting
- Inline images using WebImageWidget
- Code syntax highlighting
- Support for matplotlib/plotly figures from code execution
"""

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, List, Tuple

from textual.app import App, ComposeResult
from textual.containers import VerticalScroll, Container
from textual.widgets import Header, Footer, Markdown, Static
from textual.binding import Binding

from textual_image_web import WebImageWidget


class QuartoDocument:
    """Parse and extract content from Quarto QMD files."""
    
    def __init__(self, qmd_path: Path):
        self.qmd_path = qmd_path
        self.content = qmd_path.read_text(encoding='utf-8')
        self.markdown_content: Optional[str] = None
        self.images: List[Tuple[str, Path]] = []  # (placeholder, image_path)
    
    def render_to_markdown(self) -> str:
        """Render QMD to markdown using quarto.
        
        Returns:
            str: Rendered markdown content
        """
        try:
            # Try using quarto render to markdown
            with tempfile.TemporaryDirectory() as tmpdir:
                output_file = Path(tmpdir) / "output.md"
                
                result = subprocess.run(
                    ["quarto", "render", str(self.qmd_path), "--to", "gfm", "--output", str(output_file)],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result.returncode == 0 and output_file.exists():
                    self.markdown_content = output_file.read_text(encoding='utf-8')
                else:
                    # Fallback: just strip YAML frontmatter
                    self.markdown_content = self._simple_qmd_to_markdown()
                    
        except (subprocess.TimeoutExpired, FileNotFoundError):
            # Quarto not installed or timeout - use simple conversion
            self.markdown_content = self._simple_qmd_to_markdown()
        
        # Extract image references
        self._extract_images()
        
        return self.markdown_content
    
    def _simple_qmd_to_markdown(self) -> str:
        """Simple QMD to Markdown conversion (strip YAML frontmatter).
        
        Returns:
            str: Markdown content without YAML
        """
        content = self.content
        
        # Remove YAML frontmatter (between --- markers)
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                content = parts[2].strip()
        
        return content
    
    def _extract_images(self):
        """Extract image paths from markdown content."""
        if not self.markdown_content:
            return
        
        # Match markdown image syntax: ![alt](path)
        pattern = r'!\[([^\]]*)\]\(([^\)]+)\)'
        
        for match in re.finditer(pattern, self.markdown_content):
            alt_text = match.group(1)
            image_path = match.group(2)
            
            # Resolve relative paths
            if not image_path.startswith(('http://', 'https://')):
                full_path = (self.qmd_path.parent / image_path).resolve()
                if full_path.exists():
                    placeholder = f"__IMAGE_{len(self.images)}__"
                    self.images.append((placeholder, full_path))


class QuartoViewer(App):
    """Textual app for viewing Quarto QMD documents with inline images.
    
    Features:
    - Renders QMD to markdown
    - Displays inline images
    - Syntax highlighting for code blocks
    - Scrollable document view
    
    Args:
        qmd_path: Path to .qmd file
        
    Example:
        >>> from pathlib import Path
        >>> from textual_image_web.quarto_viewer import QuartoViewer
        >>> 
        >>> app = QuartoViewer(Path("document.qmd"))
        >>> app.run()
    """
    
    CSS = """
    Screen {
        background: $surface;
    }
    
    #content-container {
        width: 100%;
        height: 1fr;
        padding: 2;
    }
    
    Markdown {
        width: 100%;
        margin-bottom: 2;
    }
    
    .image-section {
        width: 100%;
        margin: 2 0;
        border: solid $primary;
        padding: 1;
    }
    
    .image-caption {
        text-align: center;
        color: $text-muted;
        margin-top: 1;
    }
    """
    
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("r", "reload", "Reload"),
        ("ctrl+c", "quit", "Quit"),
    ]
    
    def __init__(self, qmd_path: Path):
        super().__init__()
        self.qmd_path = qmd_path
        self.doc = QuartoDocument(qmd_path)
    
    def compose(self) -> ComposeResult:
        """Compose the application UI."""
        yield Header()
        
        with VerticalScroll(id="content-container"):
            # Render markdown
            markdown_content = self.doc.render_to_markdown()
            
            # Split content by image placeholders and render sections
            sections = self._split_content_with_images(markdown_content)
            
            for section_type, content in sections:
                if section_type == "markdown":
                    yield Markdown(content)
                elif section_type == "image":
                    # Render image with caption
                    image_path, caption = content
                    with Container(classes="image-section"):
                        yield WebImageWidget(image_path, max_width=800, max_height=600)
                        if caption:
                            yield Static(caption, classes="image-caption")
        
        yield Footer()
    
    def _split_content_with_images(self, markdown_content: str) -> List[Tuple[str, any]]:
        """Split markdown content into sections with images.
        
        Args:
            markdown_content: Markdown text with image references
            
        Returns:
            List of (section_type, content) tuples
        """
        sections = []
        current_pos = 0
        
        # Find all image references in order
        pattern = r'!\[([^\]]*)\]\(([^\)]+)\)'
        
        for match in re.finditer(pattern, markdown_content):
            # Add markdown before image
            if match.start() > current_pos:
                text_before = markdown_content[current_pos:match.start()].strip()
                if text_before:
                    sections.append(("markdown", text_before))
            
            # Add image section
            alt_text = match.group(1)
            image_path = match.group(2)
            
            # Resolve path
            if not image_path.startswith(('http://', 'https://')):
                full_path = (self.qmd_path.parent / image_path).resolve()
                if full_path.exists():
                    sections.append(("image", (full_path, alt_text)))
            
            current_pos = match.end()
        
        # Add remaining markdown
        if current_pos < len(markdown_content):
            remaining = markdown_content[current_pos:].strip()
            if remaining:
                sections.append(("markdown", remaining))
        
        return sections
    
    def action_reload(self):
        """Reload the document."""
        self.doc = QuartoDocument(self.qmd_path)
        self.refresh(layout=True)
        self.notify("Document reloaded")


def view_qmd(qmd_path: Path):
    """View a Quarto QMD file in the terminal.
    
    Args:
        qmd_path: Path to .qmd file
    """
    app = QuartoViewer(qmd_path)
    app.run()


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python -m textual_image_web.quarto_viewer document.qmd")
        sys.exit(1)
    
    qmd_file = Path(sys.argv[1])
    if not qmd_file.exists():
        print(f"Error: File not found: {qmd_file}")
        sys.exit(1)
    
    view_qmd(qmd_file)
