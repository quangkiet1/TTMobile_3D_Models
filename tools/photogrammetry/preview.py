"""Serve a GLB preview on loopback only; this is a development tool, not the Flutter viewer."""

import argparse
from functools import partial
import hashlib
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil

from support import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--label", default="Kiểm tra mô hình dựng từ ảnh")
    parser.add_argument("--estimated-surface", action="store_true", help="Display an explicit estimated-surface warning")
    args = parser.parse_args()
    model = args.model.resolve()
    if not model.is_file() or model.suffix.lower() != ".glb":
        parser.error("Expected an existing .glb result")
    module = ROOT / ".tools" / "preview" / "model-viewer-4.4.0.min.js"
    if not module.is_file():
        parser.error("Missing model-viewer preview asset. See docs/giai-doan-2.md for its download command.")
    if hashlib.sha256(module.read_bytes()).hexdigest() != "18b2e711035aa4705ee281530a55dc2338ff05eed3d70ae16d54105282a75ed5":
        parser.error("model-viewer asset SHA-256 differs from the version tested in this project")
    shutil.copyfile(module, model.parent / ".preview-model-viewer.js")
    page = """<!doctype html>
<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kiểm tra đầu ra 3D</title>
<style>body{margin:0;font:16px system-ui;background:#e9eff3;color:#17252b}header{padding:16px 24px;background:white}h1{font-size:20px;margin:0 0 8px}p{margin:5px 0}model-viewer{display:block;width:100%;height:80vh}#status{font-size:14px}</style>
<script type="module" src=".preview-model-viewer.js"></script>
<header><h1>LABEL</h1><p>Kéo để xoay, cuộn để zoom. Chỉ xem các bề mặt thực sự được chụp.</p><p id="status">Đang tải mô hình…</p></header>
<model-viewer id="viewer" src="MODEL" camera-controls interaction-prompt="none" camera-orbit="0deg 90deg auto" alt="Mô hình mới dựng từ bộ ảnh thử"></model-viewer>
<script>
const viewer=document.querySelector('#viewer'), status=document.querySelector('#status');
viewer.addEventListener('load',()=>{status.textContent='Đã tải mô hình và texture';document.body.dataset.modelLoaded='true';});
viewer.addEventListener('error',event=>{status.textContent='Không tải được mô hình: '+event.detail.type;document.body.dataset.modelLoaded='false';});
</script></html>"""
    if args.estimated_surface:
        page=page.replace('Chỉ xem các bề mặt thực sự được chụp.',
            'Có bề mặt ước lượng từ hình bóng; phần khuất chưa được đo. Không có tỉ lệ chính xác để in 3D.')
    page = page.replace("LABEL", escape(args.label)).replace("MODEL", escape(model.name, quote=True))
    (model.parent / "preview.html").write_text(page, encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(SimpleHTTPRequestHandler, directory=str(model.parent)))
    print(f"Local preview: http://127.0.0.1:{args.port}/preview.html", flush=True)
    print("Only this result folder is served on loopback. Ctrl+C stops preview; reconstruction is not rerun.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
