"""FastAPI routes for direct-to-storage uploads (presigned URLs, bridge UI)."""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel

from utils.download_signing import verify_storage_key
from utils.path_safety import safe_join_root
from utils.storage import LocalStorage, get_storage, guess_content_type
from utils.upload_service import get_upload_service

router = APIRouter(tags=["uploads"])

_LOCAL_ROOT = os.getenv("STORAGE_LOCAL_ROOT", ".")
_MAX_DIRECT_BODY = int(os.getenv("UPLOAD_MAX_DIRECT_BYTES", str(250 * 1024 * 1024)))


class CompleteBody(BaseModel):
    token: str
    parts: list[dict] | None = None


# Session creation is internal-only (Flet via utils/upload_service).
# Public POST /uploads/session removed — prevented unauthenticated org/user spoofing.


@router.get("/uploads/session/{session_id}")
def get_upload_session(session_id: int, token: str):
    data = get_upload_service().get_session(session_id, token=token)
    if not data:
        raise HTTPException(status_code=404, detail="Session not found")
    return data


@router.post("/uploads/session/{session_id}/complete")
def complete_upload(session_id: int, body: CompleteBody):
    try:
        return get_upload_service().mark_uploaded(
            session_id, token=body.token, multipart_parts=body.parts
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/uploads/direct/{token}")
async def direct_local_upload(token: str, request: Request):
    storage = get_storage()
    if not isinstance(storage, LocalStorage):
        raise HTTPException(status_code=404, detail="Direct upload token invalid")
    meta = storage.resolve_direct_upload_token(token)
    if not meta:
        raise HTTPException(status_code=404, detail="Upload token expired or invalid")
    dest = meta.get("path")
    max_bytes = int(meta.get("max_bytes") or 0) or _MAX_DIRECT_BODY
    if not dest:
        raise HTTPException(status_code=404, detail="Upload token invalid")

    total = 0
    chunks: list[bytes] = []
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            storage.finish_direct_upload_token(token)
            raise HTTPException(status_code=413, detail="Upload exceeds allowed size.")
        chunks.append(chunk)
    body = b"".join(chunks)
    if not body:
        raise HTTPException(status_code=400, detail="Empty body")

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as fh:
        fh.write(body)
    storage.finish_direct_upload_token(token)
    return {"ok": True, "bytes": len(body)}


@router.get("/uploads/file/{storage_key:path}")
def serve_local_file(storage_key: str, sig: str = "", exp: int = 0):
    if not verify_storage_key(storage_key, sig, exp):
        raise HTTPException(status_code=403, detail="Invalid or expired download link")
    try:
        path = safe_join_root(_LOCAL_ROOT, storage_key)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid path") from exc
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Not found")
    with open(path, "rb") as fh:
        data = fh.read()
    media = guess_content_type(os.path.basename(storage_key))
    return Response(content=data, media_type=media)


@router.get("/uploads/bridge/{token}", response_class=HTMLResponse)
def upload_bridge(token: str):
    """Browser page: pick file → PUT to presigned URL → complete session."""
    session = get_upload_service().get_session_by_token(token)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    upload = session.get("upload") or {}
    mode = upload.get("mode", "single")
    session_id = session["id"]
    file_name = session["file_name"]
    upload_json = json.dumps(upload)
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Upload — {file_name}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; max-width: 32rem; margin: 3rem auto; padding: 0 1rem; color: #0f172a; }}
    h1 {{ font-size: 1.25rem; }}
    .bar {{ height: 8px; background: #e2e8f0; border-radius: 4px; overflow: hidden; margin: 1rem 0; }}
    .bar > div {{ height: 100%; width: 0%; background: #2c3e9a; transition: width .2s; }}
    .ok {{ color: #059669; }} .err {{ color: #dc2626; }}
    button {{ background: #2c3e9a; color: #fff; border: none; padding: .6rem 1rem; border-radius: 8px; cursor: pointer; }}
    button:disabled {{ opacity: .5; cursor: not-allowed; }}
  </style>
</head>
<body>
  <h1>Upload file</h1>
  <p id="name">{file_name}</p>
  <input type="file" id="file"/>
  <div class="bar"><div id="prog"></div></div>
  <p id="status">Select a file to upload directly to storage.</p>
  <button id="go" disabled>Upload</button>
  <script>
    const SESSION = {session_id};
    const TOKEN = {token!r};
    const MODE = {mode!r};
    const UPLOAD = {upload_json};
    const fileInput = document.getElementById('file');
    const go = document.getElementById('go');
    const status = document.getElementById('status');
    const prog = document.getElementById('prog');
    let selected = null;
    fileInput.addEventListener('change', () => {{
      selected = fileInput.files[0];
      go.disabled = !selected;
      status.textContent = selected ? ('Ready: ' + selected.name) : 'Select a file.';
    }});
    go.addEventListener('click', async () => {{
      if (!selected) return;
      go.disabled = true;
      status.textContent = 'Uploading…';
      try {{
        if (MODE === 'multipart') {{
          const partSize = UPLOAD.part_size;
          const parts = [];
          let partNum = 1;
          for (let offset = 0; offset < selected.size; offset += partSize) {{
            const chunk = selected.slice(offset, offset + partSize);
            const part = UPLOAD.parts[partNum - 1];
            const res = await fetch(part.url, {{ method: 'PUT', body: chunk }});
            if (!res.ok) throw new Error('Part ' + partNum + ' failed');
            const etag = res.headers.get('ETag') || res.headers.get('etag') || ('"' + partNum + '"');
            parts.push({{ part_number: partNum, etag: etag.replace(/"/g, '') }});
            prog.style.width = Math.min(100, Math.round((offset + chunk.size) / selected.size * 100)) + '%';
            partNum++;
          }}
          const done = await fetch('/api/v1/uploads/session/' + SESSION + '/complete', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ token: TOKEN, parts: parts }}),
          }});
          if (!done.ok) throw new Error(await done.text());
        }} else {{
          const headers = Object.assign({{}}, UPLOAD.headers || {{}});
          if (!headers['Content-Type'] && selected.type) headers['Content-Type'] = selected.type;
          const res = await fetch(UPLOAD.url, {{ method: UPLOAD.method || 'PUT', body: selected, headers }});
          if (!res.ok) throw new Error('Upload failed (' + res.status + ')');
          prog.style.width = '100%';
          const done = await fetch('/api/v1/uploads/session/' + SESSION + '/complete', {{
            method: 'POST',
            headers: {{ 'Content-Type': 'application/json' }},
            body: JSON.stringify({{ token: TOKEN }}),
          }});
          if (!done.ok) throw new Error(await done.text());
        }}
        status.innerHTML = '<span class="ok">Upload complete. You can close this window and submit the form.</span>';
        try {{ localStorage.setItem('chawa_upload_' + TOKEN, JSON.stringify({{ session_id: SESSION, file_name: selected.name, ok: true }})); }} catch (e) {{}}
      }} catch (err) {{
        status.innerHTML = '<span class="err">' + (err.message || err) + '</span>';
        go.disabled = false;
      }}
    }});
  </script>
</body>
</html>"""
    return HTMLResponse(html)
