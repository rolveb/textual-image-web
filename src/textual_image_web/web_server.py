"""Embeddable FastAPI-based image viewer server.

This module provides a FastAPI sub-application that can be:
- Run standalone
- Mounted into other FastAPI apps (Gradio, Ray Serve, NiceGUI)
- Used for drag-and-drop or binary uploads to preview images

License: MIT (compatible with textual-web which is MIT)
"""

from __future__ import annotations

import io
from typing import Optional

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
import uvicorn

from .conversion import pil_to_base64, resize_for_display

MAX_UPLOAD = 50 * 1024 * 1024


def create_image_viewer_app(title: str = "Textual Image Web Viewer", allow_cors: bool = False) -> FastAPI:
    """Create a FastAPI sub-application for image viewing.

    Returns a FastAPI app with:
    - GET /          -> Drag/drop upload page
    - POST /upload   -> Multipart file upload
    - POST /upload/binary -> Raw binary upload (octet-stream)
    - GET /current   -> Latest uploaded image (as data URI)
    - GET /health    -> Health probe
    """
    app = FastAPI(title=title)

    if allow_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=False,  # No credentials with wildcard origin
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )

    app.state.current_image: Optional[Image.Image] = None
    app.state.current_image_data_uri: Optional[str] = None

    @app.get("/", response_class=HTMLResponse)
    async def root() -> str:
        return _html()

    @app.post("/upload")
    async def upload_image(file: UploadFile = File(...)):
        try:
            data = await file.read(MAX_UPLOAD + 1)
            if len(data) > MAX_UPLOAD:
                raise ValueError("file is larger than 50 MB")
            img = Image.open(io.BytesIO(data))
            img = resize_for_display(img, 1200, 800)
            data_uri = pil_to_base64(img)
            app.state.current_image = img
            app.state.current_image_data_uri = data_uri
            return JSONResponse({
                "status": "ok",
                "width": img.width,
                "height": img.height,
                "format": img.format or "PNG",
                "data_uri": data_uri,
            })
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Invalid image: {e}")

    @app.post("/upload/binary")
    async def upload_binary(file: bytes = File(...)):
        try:
            if len(file) > MAX_UPLOAD:
                raise ValueError("file is larger than 50 MB")
            img = Image.open(io.BytesIO(file))
            img = resize_for_display(img, 1200, 800)
            data_uri = pil_to_base64(img)
            app.state.current_image = img
            app.state.current_image_data_uri = data_uri
            return JSONResponse({
                "status": "ok",
                "width": img.width,
                "height": img.height,
                "format": img.format or "PNG",
                "data_uri": data_uri,
            })
        except Exception as e:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"Invalid image: {e}")

    @app.get("/current")
    async def current():
        if app.state.current_image_data_uri:
            return JSONResponse({
                "status": "ok",
                "data_uri": app.state.current_image_data_uri,
                "width": app.state.current_image.width,  # type: ignore[union-attr]
                "height": app.state.current_image.height,  # type: ignore[union-attr]
            })
        raise HTTPException(status_code=404, detail="No image uploaded")

    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "textual-image-web"}

    return app


def serve_standalone(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run as a standalone server."""
    uvicorn.run(create_image_viewer_app(), host=host, port=port)


def _html() -> str:
    return """
<!DOCTYPE html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Textual Image Web Viewer</title>
  <style>
    body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Ubuntu,Cantarell,Noto Sans,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;display:grid;place-items:center;height:100vh}
    .card{background:#0b1220;border:1px solid #1f2937;border-radius:12px;max-width:960px;width:92vw;padding:24px;box-shadow:0 20px 60px rgba(0,0,0,.4)}
    h1{margin:0 0 4px;font-size:22px}
    .sub{color:#94a3b8;margin:0 0 20px}
    #drop{border:2px dashed #334155;border-radius:10px;padding:40px;text-align:center;cursor:pointer;background:#0a0f1c}
    #drop.drag{border-color:#60a5fa;background:#0a1426}
    #status{margin-top:12px;display:none}
    #status.ok{color:#22c55e;display:block}#status.err{color:#ef4444;display:block}
    #preview{margin-top:16px;display:none}
    #preview img{max-width:100%;border-radius:8px;border:1px solid #1f2937}
  </style>
</head>
<body>
  <div class=\"card\">
    <h1>🖼️ Textual Image Web Viewer</h1>
    <p class=\"sub\">Drag & drop an image or click to select</p>
    <div id=\"drop\">
      <p>📤 Drop image here or click</p>
      <input id=\"file\" type=\"file\" accept=\"image/*\" style=\"display:none\" />
    </div>
    <div id=\"status\"></div>
    <div id=\"preview\"><img id=\"img\" /><div id=\"meta\"></div></div>
  </div>
<script>
const d=document,drop=d.getElementById('drop'),file=d.getElementById('file'),status=d.getElementById('status'),prev=d.getElementById('preview'),img=d.getElementById('img'),meta=d.getElementById('meta');
const stop=e=>{e.preventDefault();e.stopPropagation();};
['dragenter','dragover','dragleave','drop'].forEach(n=>{drop.addEventListener(n,stop,false);document.body.addEventListener(n,stop,false)});
['dragenter','dragover'].forEach(n=>drop.addEventListener(n,()=>drop.classList.add('drag')));
['dragleave','drop'].forEach(n=>drop.addEventListener(n,()=>drop.classList.remove('drag')));
function setStatus(ok,msg){status.className=ok?'ok':'err';status.textContent=msg;}
async function upload(blob){
  try{
    setStatus(true,'⏳ Uploading...');
    const fd=new FormData(); fd.append('file',blob);
    const r=await fetch('/upload',{method:'POST',body:fd});
    const j=await r.json();
    if(!r.ok) throw new Error(j.detail||'upload failed');
    img.src=j.data_uri; prev.style.display='block';
    meta.textContent=`${j.width}×${j.height}px • ${j.format}`;
    setStatus(true,'✅ Uploaded');
  }catch(err){setStatus(false,'❌ '+err.message)}
}
file.addEventListener('change',e=>{if(e.target.files.length) upload(e.target.files[0])});
drop.addEventListener('click',()=>file.click());
drop.addEventListener('drop',e=>{const f=e.dataTransfer.files; if(f.length) upload(f[0])});
</script>
</body>
</html>
"""
