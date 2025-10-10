# textual-image-web

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

Web-based image rendering support for [Textual](https://github.com/Textualize/textual) applications.

## Features

- 🖼️ **Web-based image rendering** in Textual applications
- 🌐 **Browser compatibility** for environments without terminal graphics protocol support
- 🔄 **Automatic fallback** from terminal graphics to web rendering
- ⚡ **Base64 data URI** encoding for efficient image delivery
- 🎨 **Custom CSS/JS** injection for enhanced image controls
- 🔍 **Zoom and pan controls** (planned)
- 📱 **Responsive design** adapting to terminal and browser viewports

## Installation

```bash
pip install textual-image-web
```

### Development Installation

```bash
git clone https://github.com/rolveb/textual-image-web.git
cd textual-image-web
pip install -e ".[dev]"
```

## Quick Start

```python
from textual.app import App
from textual_image_web import WebImageWidget

class ImageApp(App):
    def compose(self):
        yield WebImageWidget("path/to/image.png")

if __name__ == "__main__":
    app = ImageApp()
    app.run()
```

## Use Cases

### When Terminal Graphics Aren't Available

Many modern terminals support graphics protocols (Kitty, iTerm2, WezTerm), but when you need to share your Textual app via:
- **Web browsers** (via textual-web)
- **SSH sessions** without graphics support
- **CI/CD pipelines** for visual testing
- **Remote terminals** with limited capabilities

This package automatically detects the environment and uses web-based rendering when needed.

## Architecture

```
textual-image-web/
├── Terminal Detection → Graphics Protocol Available?
│   ├── Yes → Use textual-image (Kitty/Sixel)
│   └── No  → Use web rendering (Base64 + HTML)
└── Web Mode Enhancements
    ├── Base64 data URI encoding
    ├── Custom CSS for layout
    └── JavaScript controls (optional)
```

## Requirements

- Python 3.8+
- textual >= 0.40.0
- textual-image >= 0.7.0  (LGPL-3.0)
- pillow >= 9.0.0
- rich >= 13.0.0

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

**Important:** This package depends on `textual-image` which is licensed under LGPL-3.0. See [LICENSE_SUMMARY.md](LICENSE_SUMMARY.md) for full details and [NOTICE](NOTICE) for third-party attributions.

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Development Setup

```bash
# Clone the repository
git clone https://github.com/rolveb/textual-image-web.git
cd textual-image-web

# Install with development dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
ruff check .

# Format code
black .
```

## Credits

See [CREDITS.md](CREDITS.md) for full attribution to all contributors and dependencies.

**Created by:** Rolv Erlend Bredesen ([@rolveb](https://github.com/rolveb))  
**AI Assistant:** Claude Sonnet (Anthropic)

### Special Thanks

- **Textual** by Will McGugan and the Textualize team
- **textual-image** by Simon Hayessen (@lnqs)
- The Python community

## Roadmap

- [ ] Enhanced zoom and pan controls
- [ ] Image caching for performance
- [ ] Multiple image format support
- [ ] Animation support (GIF, APNG)
- [ ] Lazy loading for large images
- [ ] Keyboard shortcuts customization
- [ ] Touch gesture support (mobile browsers)

## Support

- **Issues:** [GitHub Issues](https://github.com/rolveb/textual-image-web/issues)
- **Discussions:** [GitHub Discussions](https://github.com/rolveb/textual-image-web/discussions)

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history and updates.

---

**Made with ❤️ for the Textual community**