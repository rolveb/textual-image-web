# textual-image-web

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Version 0.2.0](https://img.shields.io/badge/version-0.2.0-green.svg)](https://github.com/rolveb/textual-image-web)
[![Tests: 59 passed](https://img.shields.io/badge/tests-59%20passed-brightgreen.svg)]()
[![Coverage: 37%](https://img.shields.io/badge/coverage-37%25-orange.svg)]()
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

Image rendering for [Textual](https://github.com/Textualize/textual) apps — in terminals **and** browsers.

## What it does

| Mode | How images render |
|------|------------------|
| **Terminal** (sixel) | PIL image -> img2sixel -> sixel escape sequences (~36ms) |
| **Browser** (textual-serve) | PIL image -> base64 PNG -> WebSocket -> `<img>` overlay on xterm.js |
| **IPython** | PIL/matplotlib -> inline PNG or sixel, with `plt.ion()` auto-redraw |

## Installation

```bash
pip install textual-image-web
# For sixel support in terminal:
sudo apt install libsixel-bin   # or: brew install libsixel
```

## Quick start

### Textual app with images

```python
from textual.app import App
from textual_image_web import WebImageWidget

class MyApp(App):
    def compose(self):
        yield WebImageWidget("photo.png")

MyApp().run()
```

### Fast sixel widget

```python
from textual_image_web import FastImageWidget
from PIL import Image

widget = FastImageWidget(Image.open("photo.png"), id="my-image")      # encodes with the program img2sixel
```

### In the browser

```bash
textual-image-web 'python my_app.py'      # one app
textual-image-web                         # all apps of ~/.config/sixel-term/apps.toml on one page
textual-image-web --byobu                 # the running byobu/tmux session, alone on the page: its windows are the windows
```

Open the address it prints. Several apps: a bar with their names, F3 / F4 = previous / next. An app starts when you first look at it and keeps running
while you look at another one. The list:

```toml
[windows]                          # terminal programs
files = "yazi ~"

[apps]                             # Textual apps, with images
wind = "python ~/apps/wind.py"
```

Terminal programs show no images in the browser. `--windows` adds the terminal programs of the list. `--byobu` is shared: everybody who connects sees and controls the same
window as your terminal, and its size follows whoever used it last. `--view-login` prints a second address for people who may only look.

### IPython shell with inline images

```bash
python -m textual_image_web.shell
```

```python
# In the shell:
import matplotlib.pyplot as plt
plt.plot([1, 2, 3], [1, 4, 9])
plt.show()        # renders inline (sixel in terminal, PNG in Jupyter)

plt.ion()          # interactive mode: auto-redraws on every command
plt.title("hi")   # figure updates automatically
```

### Python shell in the browser

```bash
python -m textual_image_web.shell --web --port 8080
```

## Architecture

```
Terminal mode:   PIL image -> BMP -> img2sixel -> sixel escape sequences

Web mode:        PIL image -> base64 PNG -> driver.write_meta()
                 -> WebSocket -> browser JS -> <img> overlay on canvas
                 (no sixel encoding at all)

IPython mode:    PIL/matplotlib -> inline PNG via IPython display system
                 or sixel via img2sixel (auto-detected)
```

## Components

| Module | Purpose |
|--------|---------|
| `widget.py` | `WebImageWidget` — auto-detects terminal vs web, renders accordingly |
| `fast_widget.py` | `FastImageWidget` — sixel widget using img2sixel |
| `fast_sixel.py` | `encode_sixel()` — BMP-to-sixel pipeline via img2sixel subprocess |
| `serve.py` | `ImageServer`, `AppsServer`, `TerminalService` — one or more apps in the browser, with login |
| `apps.py` | the list of apps shared with sixel-term |
| `ipython.py` | IPython extension: custom mpl backend, `plt.ion()` support |
| `shell.py` | CLI launcher with package listing and file import/export |
| `sixel_capture.py` | `SixelCapture` — extract and validate sixel from byte streams (testing) |
| `detection.py` | Terminal capability detection (kitty, sixel, iterm2, web) |
| `conversion.py` | PIL/numpy/matplotlib/path -> PIL Image conversion utilities |

## Testing

```bash
# Unit tests
pytest tests/ --ignore=tests/test_playwright_web_image.py

# In a browser (playwright install chromium, or PLAYWRIGHT_CHANNEL=chrome for the installed Chrome)
pytest tests/test_playwright_web_image.py

# All tests
pytest tests/
```

## Security

Whoever reaches a window can type into it. For a terminal that means: run any command as you. Therefore:

- only this computer can connect unless you say otherwise, and every browser needs the login address that is printed at each start;
- WebSockets are accepted from the server's own page only, requests under its own name only; other sites cannot frame the page;
- the browser sends the name of an app, never a command; dropping a file does something only in the Python shell of this package.

### From other computers

| Situation | How | On the way |
|---|---|---|
| anywhere, also from a company network | `ssh -L 8000:localhost:8000 HOST`, then the printed address | encrypted by SSH |
| a network where you trust every device | `--network` | plain `ws:`, readable and changeable by others on it |
| only at home | `--auto`, with `[web] home = ["NAME"]` in the list (names of NetworkManager connections) | the same; elsewhere only this computer |
| network, encrypted | `--network --tls-cert FILE --tls-key FILE` | `https:` and `wss:` |
| inside a service with its own sign-in | see below | `https:` and `wss:` |

**Inside another service.** The service does the sign-in and the certificate, for example nginx with oauth2-proxy:

```nginx
location /byobu/ {
    auth_request /oauth2/auth;                              # only people who are signed in
    proxy_pass http://127.0.0.1:8000/;                      # the "/" at the end removes /byobu
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host $host;
    proxy_set_header X-Gate-Secret "CONTENT-OF-THE-FILE";   # replaces what a visitor sends
    proxy_set_header X-Gate-Role "control";                 # or "view", with --view-login
    proxy_read_timeout 1h;
}
```

```bash
(umask 077; openssl rand -hex 32 > ~/.config/sixel-term/gate-secret)
textual-image-web --byobu --public-url https://gate.example/byobu --gate-secret ~/.config/sixel-term/gate-secret
```

Add `--frame-from https://portal.example` if another page shows it in a frame. Whoever gets through the gate has a command line as you:
let the gate admit named people only. The nginx example is not tested yet; the headers and addresses it relies on are.

Known limits: other users of the same computer cannot get in without the address, but it stands in the terminal and in the system log of
the service. Cookies are shared between the ports of `localhost`, so another web server you run on this computer receives the login
cookie too. `web_server.py` (the image upload page) has no login; it listens on this computer only.

## Requirements

- Python 3.11+, Linux or macOS
- textual >= 0.40.0
- pillow >= 9.0.0, numpy
- textual-serve >= 1.0.0
- textual-image >= 0.7.0 (optional, for terminal graphics fallback)
- img2sixel (optional, for fast sixel rendering)

## License

MIT. See [LICENSE](LICENSE).

### Note on textual-image dependency

This package optionally depends on [`textual-image`](https://github.com/lnqs/textual-image)
(LGPL-3.0, by Simon Hayessen) for terminal graphics fallback. When installed,
`WebImageWidget` can instantiate textual-image's `Image` widget to render via
Kitty/Sixel/iTerm2 protocols. This is runtime library usage (linking), not
copied code — your application's license is unaffected.

All code in this repository is original MIT-licensed work. The `FastImageWidget`
and sixel pipeline use `img2sixel` (libsixel, MIT) directly and contain no code
from textual-image. If you do not install textual-image, the package works fully
via its own sixel and web overlay backends.

## Credits

Created by Rolv Erlend Bredesen.
