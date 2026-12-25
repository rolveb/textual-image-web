"""The shared list of apps, and the page with several apps."""
import asyncio
import contextlib
import os
import sys

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from textual_image_web.apps import load_apps
from textual_image_web.serve import AppsServer


def write(tmp_path, text):
    f = tmp_path / "apps.toml"
    f.write_text(text)
    return f


def test_list_keeps_order_and_tables(tmp_path):
    f = write(tmp_path, '[windows]\nfiles = "yazi"\n[apps]\nz = "python z.py"\na = "python a.py"\n')
    assert list(load_apps(f)) == ["z", "a"]
    assert load_apps(f, "windows") == {"files": "yazi"}


def test_command_must_be_text(tmp_path):
    with pytest.raises(ValueError, match="wind"):
        load_apps(write(tmp_path, "[apps]\nwind = 3\n"))


def test_no_apps():
    with pytest.raises(ValueError):
        AppsServer({})


@contextlib.asynccontextmanager
async def running(server, login=True):
    ts = TestServer(await server._make_app())
    await ts.start_server()
    server.public_url = f"http://127.0.0.1:{ts.port}"
    async with TestClient(ts, cookie_jar=aiohttp.CookieJar(unsafe=True)) as c:
        c.origin = {"Origin": server.public_url}
        if login:
            assert (await c.post("/login", data=server._secret, headers=c.origin)).status == 200
        yield c


async def until(ws, text):
    seen = b""
    while text not in seen:
        m = await ws.receive(timeout=10)
        assert isinstance(m.data, bytes), (m, seen)
        seen += m.data
    return seen


@pytest.mark.asyncio
async def test_pages_and_unknown_names():
    async with running(AppsServer({"one app": "echo 1", "<b>": "echo 2"})) as c:
        menu = await (await c.get("/")).text()
        assert "one app" in menu and "<b>" not in menu               # names are escaped
        page = await (await c.get("/app/one%20app")).text()
        assert "/ws/one%20app" in page and 'data-file-import="no"' in page
        assert "<b></div>" not in await (await c.get("/app/%3Cb%3E")).text()
        assert (await c.get("/app/other")).status == 404
        assert (await c.get("/ws/other", headers=c.origin)).status == 404      # no command from the browser


@pytest.mark.asyncio
async def test_a_single_window_has_no_bar():
    async with running(AppsServer({}, {"byobu": "echo 1"})) as c:
        page = await (await c.get("/")).text()
        assert "/ws/byobu" in page and "tablist" not in page and "<iframe" not in page


@pytest.mark.asyncio
async def test_websocket_starts_the_named_app(tmp_path):
    app = tmp_path / "a.py"
    app.write_text("from textual.app import App\nfrom textual.widgets import Label\nclass A(App):\n    def compose(self): yield Label('hello from two')\nA().run()\n")
    async with running(AppsServer({"one": "false", "two": f"{sys.executable} {app}"})) as c:
        async with c.ws_connect("/ws/two?width=80&height=24", headers=c.origin) as ws:
            await until(ws, b"hello from two")


@pytest.mark.asyncio
async def test_any_terminal_program():
    async with running(AppsServer({}, {"sh": "stty size; read x; echo got-$x; test -t 0 && echo tty"})) as c:
        async with c.ws_connect("/ws/sh?width=91&height=23", headers=c.origin) as ws:
            await until(ws, b"23 91")
            await ws.send_json(["stdin", "abc\r"])
            assert b"got-abc" in await until(ws, b"tty")


@pytest.mark.asyncio
async def test_program_ends_with_its_window(tmp_path):
    f = tmp_path / "pid"
    async with running(AppsServer({}, {"s": f"echo $$ > {f}; echo up; sleep 60"})) as c:
        async with c.ws_connect("/ws/s", headers=c.origin) as ws:
            await until(ws, b"up")
        for _ in range(50):
            try:
                os.kill(int(f.read_text()), 0)
            except ProcessLookupError:
                return
            await asyncio.sleep(0.1)
        pytest.fail("the program is still running")


# --- attacks -------------------------------------------------------------------------------------------------------------------

UPGRADE = {"Connection": "Upgrade", "Upgrade": "websocket", "Sec-WebSocket-Version": "13", "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ=="}


@pytest.mark.asyncio
async def test_nothing_without_login():
    async with running(AppsServer({"a": "echo 1"}, {"sh": "echo no"}), login=False) as c:
        for path in ("/", "/app/a", "/ws", "/ws/sh", "/download/x", "/static/js/textual.js"):
            assert (await c.get(path, headers=UPGRADE | c.origin)).status == 401, path
        r = await c.get("/login")
        assert r.status == 200 and "secret" in await r.text()


@pytest.mark.asyncio
async def test_login_needs_the_secret_and_this_site():
    server = AppsServer({"a": "echo 1"})
    async with running(server, login=False) as c:
        assert (await c.post("/login", data="guess", headers=c.origin)).status == 401
        assert (await c.post("/login", data="", headers=c.origin)).status == 401
        assert (await c.post("/login", data=server._secret, headers={"Origin": "http://evil.example"})).status == 403
        assert (await c.post("/login", data=server._secret)).status == 403
        assert (await c.get("/")).status == 401
        r = await c.post("/login", data=server._secret, headers=c.origin)
        cookie = r.headers["Set-Cookie"]
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and server._secret not in cookie


@pytest.mark.asyncio
@pytest.mark.parametrize("origin", ["http://evil.example", "null", "", "http://127.0.0.1:1"])
async def test_other_sites_cannot_open_a_terminal(origin):
    async with running(AppsServer({}, {"sh": "echo no"})) as c:
        assert (await c.get("/ws/sh", headers=UPGRADE | ({"Origin": origin} if origin else {}))).status == 403


@pytest.mark.asyncio
async def test_dns_rebinding_and_frames():
    async with running(AppsServer({"a": "echo 1"})) as c:
        assert (await c.get("/", headers={"Host": "evil.example"})).status == 403
        r = await c.get("/")
        assert "frame-ancestors 'self'" in r.headers["Content-Security-Policy"] and r.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_static_files_only():
    async with running(AppsServer({"a": "echo 1"})) as c:
        for path in ("/static/", "/static/..%2f..%2fserver.py", "/image-web/%2e%2e/serve.py", "/image-web/..%2fserve.py"):
            assert (await c.get(path)).status in (403, 404), path


@pytest.mark.asyncio
async def test_number_of_windows_is_limited():
    async with running(AppsServer({}, {"s": "echo up; sleep 60"}, max_connections=1)) as c:
        async with c.ws_connect("/ws/s", headers=c.origin) as ws:
            await until(ws, b"up")
            assert (await c.get("/ws/s", headers=UPGRADE | c.origin)).status == 503


def test_network_needs_a_decision():
    with pytest.raises(ValueError, match="network"):
        AppsServer({"a": "x"}, host="0.0.0.0")


GATE = "g" * 40


@pytest.mark.asyncio
async def test_behind_a_gate_with_https_and_a_path():
    server = AppsServer({}, {"byobu": "echo up; sleep 9"}, public_url="https://gate.example/tools/byobu/", gate_secret=GATE, frame_from="https://gate.example")
    async with TestClient(TestServer(await server._make_app())) as c:
        gate = {"Host": "gate.example", "X-Gate-Secret": GATE}
        r = await c.get("/", headers=gate)
        page = await r.text()
        assert r.status == 200 and "wss://gate.example/tools/byobu/ws/byobu" in page and "https://gate.example/tools/byobu/static/" in page
        assert "frame-ancestors 'self' https://gate.example;" in r.headers["Content-Security-Policy"]
        assert (await c.get("/", headers={"Host": "gate.example"})).status == 401                                     # around the gate
        assert (await c.get("/", headers=gate | {"X-Gate-Secret": "g" * 39})).status == 401
        assert (await c.get("/ws/byobu", headers=UPGRADE | gate | {"Origin": "https://other.example"})).status == 403  # another site
        assert (await c.get("/ws/byobu", headers=UPGRADE | gate)).status == 403
        async with c.ws_connect("/ws/byobu", headers=gate | {"Origin": "https://gate.example"}) as ws:
            await until(ws, b"up")
        r = await c.post("/login", data=server._secret, headers={"Host": "gate.example", "Origin": "https://gate.example"})
        assert r.status == 200 and "Secure" in r.headers["Set-Cookie"] and "Path=/tools/byobu" in r.headers["Set-Cookie"]


@pytest.mark.asyncio
async def test_the_gate_header_means_nothing_without_a_gate():
    async with running(AppsServer({"a": "echo 1"}), login=False) as c:
        for value in ("", "None", "x"):
            assert (await c.get("/", headers={"X-Gate-Secret": value})).status == 401


def test_options_are_checked(tmp_path, capsys):
    from textual_image_web.serve import main
    f = tmp_path / "secret"
    f.write_text(GATE)
    f.chmod(0o644)
    for args, text in ((["--gate-secret", str(f)], "chmod 600"), (["--tls-cert", "x"], "belong together"), (["--public-url", "https://a b"], "must look like"),
                       (["--frame-from", "https://x; script-src *"], "frame_from")):
        with pytest.raises(SystemExit):
            main(["echo", *args])
        assert text in capsys.readouterr().err


@pytest.mark.asyncio
async def test_look_only():
    server = AppsServer({"a": "echo secret"}, {"sh": "read x; echo typed-$x"}, view={"sh": "echo picture; read x; echo typed-$x"})
    async with running(server, login=False) as c:
        assert (await c.post("/login", data=server._view_secret, headers=c.origin)).status == 200
        page = await (await c.get("/")).text()
        assert "/ws/sh" in page and "tablist" not in page
        assert (await c.get("/ws/a", headers=UPGRADE | c.origin)).status == 403
        async with c.ws_connect("/ws/sh", headers=c.origin) as ws:
            await until(ws, b"picture")
            await ws.send_json(["stdin", "abc\r"])
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(until(ws, b"typed"), 1)


@pytest.mark.asyncio
async def test_look_only_must_be_wanted():
    server = AppsServer({}, {"sh": "echo no"}, gate_secret=GATE)
    async with running(server, login=False) as c:
        assert (await c.post("/login", data=server._view_secret, headers=c.origin)).status == 401
        assert (await c.get("/", headers={"X-Gate-Secret": GATE, "X-Gate-Role": "view"})).status == 403


def test_home_network(tmp_path, monkeypatch):
    from textual_image_web import serve
    tool = tmp_path / "nmcli"
    tool.write_text("#!/bin/sh\necho my-home; echo docker0\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    assert serve._at_home(str(write(tmp_path, '[web]\nhome = ["my-home"]\n')))
    assert not serve._at_home(str(write(tmp_path, '[web]\nhome = ["my"]\n')))
    assert not serve._at_home(str(write(tmp_path, '[web]\nhome = "my-home"\n')))
    assert not serve._at_home(str(write(tmp_path, "")))
