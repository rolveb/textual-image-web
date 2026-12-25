"""Image-aware Textual web server.

Subclasses textual-serve's Server to add image overlay support.
When a Textual app sends a ``show_image`` meta message, the browser
creates an absolutely-positioned <img> element over the xterm.js canvas.

Usage::

    from textual_image_web.serve import ImageServer
    server = ImageServer("python my_app.py", host="localhost", port=8000)
    server.serve()

Or from the CLI::

    python -m textual_image_web.serve my_app.py

The protocol between widget and browser:

    Python widget  --write_meta-->  WebDriver  --M packet-->  Server
    Server  --send_str(JSON)--> Browser JS  --> create/update <img> overlay

Message format (Python -> Browser)::

    ["show_image", {
        "id": "widget-id",
        "src": "data:image/png;base64,...",
        "x": 10,          // CSS left px
        "y": 40,          // CSS top px
        "width": 320,     // CSS width px
        "height": 240,    // CSS height px
    }]

    ["hide_image", {"id": "widget-id"}]

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import asyncio
import contextlib
import fcntl
import hmac
import json
import logging
import os
import pty
import secrets
import signal
import struct
import termios
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import aiohttp_jinja2
import jinja2
from aiohttp import web

from textual_serve.server import Server
from textual_serve.app_service import AppService

log = logging.getLogger("textual-image-web")

# Path to our custom templates/static
_PKG_DIR = Path(__file__).parent
_TEMPLATES_DIR = _PKG_DIR / "templates"
_STATIC_DIR = _PKG_DIR / "static"


class TerminalService:
    """Any terminal program in the browser: the same interface as AppService, with a pseudo terminal behind it."""

    def __init__(self, command: str, *, write_bytes: Any, write_str: Any, close: Any, download_manager: Any = None, debug: bool = False):
        self.command, self.write_bytes, self.close = command, write_bytes, close
        self.fd: int | None = None
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task[None] | None = None

    async def start(self, width: int, height: int) -> None:
        self.fd, child = pty.openpty()
        os.set_blocking(self.fd, False)
        await self.set_terminal_size(width, height)
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE", "WAYLAND_DISPLAY", "DISPLAY")}
        env.update(TERM="xterm-256color", COLORTERM="truecolor")
        try:                                            # its own session, with this pseudo terminal as the controlling one
            self.process = await asyncio.create_subprocess_shell(
                self.command, stdin=child, stdout=child, stderr=child, env=env, start_new_session=True,
                preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        finally:
            os.close(child)
        await self.write_bytes(b"\x1b[0m" * 3)           # textual.js shows the page at the first message of more than 10 bytes
        self.reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        loop, ready = asyncio.get_running_loop(), asyncio.Event()
        fd = self.fd
        assert fd is not None
        loop.add_reader(fd, ready.set)
        try:
            while True:
                await ready.wait()
                ready.clear()
                try:
                    data = os.read(fd, 65536)
                except BlockingIOError:
                    continue
                except OSError:                         # Linux: the program has ended
                    break
                if not data:
                    break
                ready.set()                             # there may be more
                await self.write_bytes(data)
        except (ConnectionError, RuntimeError):
            pass                                        # the browser has gone
        finally:
            loop.remove_reader(fd)
            with contextlib.suppress(Exception):
                await self.close()

    async def send_bytes(self, data: bytes) -> bool:
        while data and self.fd is not None:
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                await asyncio.sleep(0.01)
            except OSError:
                return False
        return True

    async def set_terminal_size(self, width: int, height: int) -> None:
        if self.fd is not None:
            size = struct.pack("HHHH", max(2, min(height, 1000)), max(2, min(width, 1000)), 0, 0)
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ, size)

    async def blur(self) -> None:
        pass

    async def focus(self) -> None:
        pass

    async def stop(self) -> None:
        """The browser window is closed: hang up, as closing a terminal window does. byobu itself keeps running."""
        if self.process and self.process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.process.pid, signal.SIGHUP)
        if self.reader:
            self.reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.reader
            self.reader = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self.process:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.process.wait(), 2)


class ImageAppService(AppService):
    """AppService that intercepts image meta messages."""

    async def on_meta(self, data: bytes) -> None:
        meta_data: dict[str, object] = json.loads(data)
        meta_type = meta_data.get("type")

        if meta_type in ("show_image", "hide_image", "export_file"):
            # Forward as a string message to browser
            payload = json.dumps([meta_type, meta_data])
            await self.remote_write_str(payload)
        else:
            # Delegate to parent for standard meta types
            await super().on_meta(data)


_LOGIN_PAGE = """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Login</title><body style="font:16px sans-serif;margin:3em">
<p id="m">Logging in ...</p><script>
const secret = location.hash.slice(1); history.replaceState(null, "", "/login");
fetch("/login", { method: "POST", body: secret }).then(async r => {
  if (r.ok) location.replace("/"); else document.getElementById("m").textContent = await r.text();
});
</script></body></html>"""


class ImageServer(Server):
    """Textual web server with image overlay support.

    Extends textual-serve's Server with:
    - Custom HTML template that includes image overlay JS
    - AppService subclass that forwards image messages to browser
    - Static file serving for our JS/CSS assets

    Security (whoever gets in can type into your programs):
        - Every page and WebSocket needs a login: open ``login_url`` once per browser. The secret is new at every start. It stands
          behind the ``#``, which browsers do not send, and becomes a cookie that scripts and other sites cannot use.
        - WebSockets are accepted from this server's own pages only, requests under this server's own name only (DNS rebinding).
        - Only this computer can connect. Another ``host`` needs ``allow_network=True``, and then a reverse proxy with https in front:
          this server speaks plain http. Safer from elsewhere: ``ssh -L 8000:localhost:8000 HOST``.
    """

    def __init__(
        self,
        command: str,
        host: str = "localhost",
        port: int = 8000,
        title: str | None = None,
        public_url: str | None = None,
        allow_network: bool = False,
        max_connections: int = 32,
    ):
        if host not in ("localhost", "127.0.0.1", "::1") and not allow_network:
            raise ValueError(f"host {host!r} can be reached from the network, over plain http. Use ssh -L, or allow_network=True behind https.")
        self._secret, self._session = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self._cookie = f"textual_image_web_{port}"
        self._free = max_connections
        super().__init__(
            command,
            host=host,
            port=port,
            title=title,
            public_url=public_url,
        )

    file_import = False         # dropping files on the page: only for the Python shell of this package

    async def handle_index(self, request: web.Request) -> web.Response:
        context = await Server.handle_index.__wrapped__(self, request)       # the function below textual-serve's template decorator
        return aiohttp_jinja2.render_template("app_index.html", request, context | {"file_import": "yes" if self.file_import else "no"})

    @property
    def login_url(self) -> str:
        """Open this once in each browser."""
        return f"{self.public_url.rstrip('/')}/login#{self._secret}"

    async def on_startup(self, app: web.Application) -> None:
        self.console.print(f"Open [bold]{self.login_url}[/]  (Ctrl+C ends the server)", soft_wrap=True, highlight=False)

    @web.middleware
    async def _guard(self, request: web.Request, handler: Any) -> web.StreamResponse:
        if request.host != urlsplit(self.public_url).netloc:
            raise web.HTTPForbidden(text="Wrong host name")
        if request.path != "/login" and not hmac.compare_digest(request.cookies.get(self._cookie, "").encode(), self._session.encode()):
            raise web.HTTPUnauthorized(text="Open the address with the login that the server printed when it started.")
        return await handler(request)

    @staticmethod
    async def _headers(request: web.Request, response: web.StreamResponse) -> None:
        response.headers.setdefault("Content-Security-Policy", "frame-ancestors 'self'; object-src 'none'; base-uri 'none'")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.path.startswith(("/static/", "/image-web/")):
            response.headers.setdefault("Cache-Control", "no-store")

    async def handle_login(self, request: web.Request) -> web.Response:
        if request.method == "GET":
            return web.Response(text=_LOGIN_PAGE, content_type="text/html")
        if request.headers.get("Origin", "").rstrip("/") != self.public_url.rstrip("/"):
            raise web.HTTPForbidden(text="Origin not allowed")
        if not hmac.compare_digest(await request.read(), self._secret.encode()):
            raise web.HTTPUnauthorized(text="Wrong login: use the newest address that the server printed.")
        response = web.Response(text="ok")
        response.set_cookie(self._cookie, self._session, httponly=True, samesite="Strict", path="/",
                            secure=self.public_url.startswith("https"))
        return response

    async def _make_app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard], client_max_size=4096)
        app.on_response_prepare.append(self._headers)

        # Use OUR templates directory
        aiohttp_jinja2.setup(
            app,
            loader=jinja2.FileSystemLoader(str(_TEMPLATES_DIR)),
        )

        # Serve textual-serve's static files at /static
        # and our additional JS at /static/image-web/
        ts_static = Path(__file__).parent
        try:
            import textual_serve
            ts_static = Path(textual_serve.__file__).parent / "static"
        except Exception:
            pass

        routes = [
            web.get("/login", self.handle_login),
            web.post("/login", self.handle_login),
            web.get("/", self.handle_index, name="index"),
            web.get("/ws", self.handle_websocket, name="websocket"),
            web.get("/download/{key}", self.handle_download, name="download"),
            web.static("/static", ts_static, show_index=False, name="static"),
        ]

        # Serve our image-overlay JS as a separate route
        if _STATIC_DIR.exists():
            routes.append(
                web.static("/image-web", _STATIC_DIR, show_index=False, name="image-web"),
            )

        app.add_routes(routes)
        app.on_startup.append(self.on_startup)
        app.on_shutdown.append(self.on_shutdown)
        return app

    def service_for(self, request: web.Request) -> tuple[type, str]:
        """What runs behind this connection, and its command."""
        return ImageAppService, self.command

    async def handle_websocket(self, request: web.Request) -> web.WebSocketResponse:
        """Handle websocket with our ImageAppService.

        Validates the Origin header to prevent Cross-Site WebSocket Hijacking.
        """
        # ── Origin validation (CSWSH protection) ────────────────────
        origin = request.headers.get("Origin", "")
        if origin.rstrip("/") != self.public_url.rstrip("/"):
            log.warning(f"Rejected WebSocket from origin {origin!r}")
            raise web.HTTPForbidden(text="Origin not allowed")
        if self._free <= 0:
            raise web.HTTPServiceUnavailable(text="Too many open windows")

        service_args = self.service_for(request)        # an unknown name ends here, before the connection is accepted
        websocket = web.WebSocketResponse(heartbeat=15)
        width = _to_int(request.query.get("width", "80"), 80)
        height = _to_int(request.query.get("height", "24"), 24)

        app_service: ImageAppService | TerminalService | None = None
        self._free -= 1
        try:
            await websocket.prepare(request)
            service, command = service_args
            app_service = service(
                command,
                write_bytes=websocket.send_bytes,
                write_str=websocket.send_str,
                close=websocket.close,
                download_manager=self.download_manager,
                debug=self.debug,
            )

            await app_service.start(width, height)
            try:
                await self._process_messages(websocket, app_service)
            finally:
                await app_service.stop()

        except Exception as error:
            log.exception(error)
        finally:
            self._free += 1
            if app_service is not None:
                await app_service.stop()

        return websocket


class AppsServer(ImageServer):
    """Several apps on one page, used like windows in a terminal: a bar with their names, F3 / F4 = previous / next.

    An app starts when it is first opened and keeps running while you look at another one. Only the commands given here can be
    started; the browser sends a name, never a command. ``apps`` are Textual apps, ``terminals`` any other terminal program (byobu, btop):
    those run in a pseudo terminal, without images.
    """

    def __init__(self, apps: dict[str, str], terminals: dict[str, str] | None = None, title: str = "Apps", **kwargs: Any):
        self.apps, self.terminals = apps, terminals or {}
        self.names = list(dict.fromkeys([*self.terminals, *self.apps]))
        if not self.names:
            raise ValueError("no apps to serve")
        super().__init__("", title=title, **kwargs)

    def service_for(self, request: web.Request) -> tuple[type, str]:
        name = request.match_info.get("name", "")
        if name in self.apps:
            return ImageAppService, self.apps[name]
        if name in self.terminals:
            return TerminalService, self.terminals[name]
        raise web.HTTPNotFound(text="No such app")

    async def _make_app(self) -> web.Application:
        app = await super()._make_app()
        app.router.add_get("/app/{name}", self.handle_app, name="app")
        app.router.add_get("/ws/{name}", self.handle_websocket, name="app-websocket")   # textual.js adds "?width=..." to the address
        return app

    async def handle_index(self, request: web.Request) -> web.Response:
        if len(self.names) == 1:                    # no bar around a single window: byobu has its own, and gets F3 / F4 itself
            return await self._app_page(request, self.names[0])
        return aiohttp_jinja2.render_template("apps_index.html", request, {"title": self.title, "names": self.names})

    async def handle_app(self, request: web.Request) -> web.Response:
        name = request.match_info["name"]
        if name not in self.names:
            raise web.HTTPNotFound(text="No such app")
        return await self._app_page(request, name)

    async def _app_page(self, request: web.Request, name: str) -> web.Response:
        context = await self._app_context(request)
        context["application"] = {"name": name}
        context["app_websocket_url"] += "/" + quote(name, safe="")
        return aiohttp_jinja2.render_template("app_index.html", request, context)

    async def _app_context(self, request: web.Request) -> dict[str, Any]:
        # textual-serve wraps handle_index in a template decorator; the undecorated function returns the context
        return await Server.handle_index.__wrapped__(self, request)


def _to_int(value: str, default: int) -> int:
    try:
        return int(value)
    except ValueError:
        return default


def _run(server: ImageServer, open_browser: bool) -> None:
    if open_browser:
        import threading
        import webbrowser
        threading.Timer(1.0, webbrowser.open, [server.login_url]).start()
    server.serve()


def main(argv: list[str] | None = None) -> None:
    """CLI entry point."""
    import argparse

    from textual_image_web.apps import default_file, load_apps
    ap = argparse.ArgumentParser(prog="textual-image-web", description="Textual apps with images in the browser")
    ap.add_argument("command", nargs="*", help="one app, e.g. 'python my_app.py'; without it: all apps of the list")
    ap.add_argument("--apps", metavar="FILE", help=f"the list of apps (default {default_file()})")
    ap.add_argument("--windows", action="store_true", help="also the terminal programs of the list ([windows])")
    ap.add_argument("--byobu", action="store_true", help="the byobu or tmux session that is running; alone unless --windows or --apps is given")
    ap.add_argument("--open", action="store_true", help="open the page in your browser")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)
    if a.command and a.apps:
        ap.error("give a command or --apps, not both")
    if a.command:
        _run(ImageServer(" ".join(a.command), host=a.host, port=a.port), a.open)
        return
    terminals: dict[str, str] = {}
    if a.byobu:      # a second view of the same windows: choosing another window here does not change the one in your terminal
        terminals["byobu"] = "exec tmux new-session -t \"$(tmux list-sessions -F '#{session_attached} #S' | sort -rn | head -1 | cut -d' ' -f2-)\" \\; set-option destroy-unattached on"
    try:
        apps = {} if a.byobu and not (a.apps or a.windows) else load_apps(a.apps)
        if a.windows:
            terminals.update(load_apps(a.apps, "windows"))
    except OSError as e:
        apps = {}
        if a.apps or not terminals:
            ap.error(str(e))
    except ValueError as e:
        ap.error(str(e))
    if not apps and not terminals:
        ap.error("the list has no [apps]")
    _run(AppsServer(apps, terminals, host=a.host, port=a.port), a.open)


if __name__ == "__main__":
    main()
