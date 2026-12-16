"""Meshy v2 transport and worker job. Never log provider payloads or signed URLs."""
import base64
from datetime import datetime, timezone
import http.client
import io
import json
import logging
import os
import re
import shutil
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from PIL import Image, ImageOps

from tools.photogrammetry.validate_glb import validate

from .config import MESHY_MAX_MODEL_BYTES, MESHY_MAX_PHOTOS

API_ROOT = "https://api.meshy.ai/openapi/v2"
TASK_ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")
LOGGER = logging.getLogger(__name__)


class MeshyError(Exception):
    def __init__(self, code, message, *, transient=False):
        super().__init__(message)
        self.code = code
        self.transient = transient


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def timeout_error():
    return MeshyError("MESHY_TIMEOUT", "Hết thời gian chờ Meshy. Tác vụ từ xa có thể vẫn chạy. Hãy kiểm tra Meshy trước khi tạo phiên mới.")


def check_deadline(deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise timeout_error()
    return remaining


class MeshyClient:
    def __init__(self, key, *, opener=None):
        self.key = key
        self.open = opener or build_opener(NoRedirect()).open

    def _request(self, url, deadline, *, payload=None, authenticated=True):
        headers = {"Accept": "application/json" if authenticated else "model/gltf-binary"}
        if authenticated:
            headers["Authorization"] = f"Bearer {self.key}"
        if payload is not None:
            headers["Content-Type"] = "application/json"
        data = json.dumps(payload, separators=(",", ":")).encode() if payload is not None else None
        try:
            return self.open(Request(url, data=data, headers=headers),
                             timeout=min(8, check_deadline(deadline)))
        except HTTPError as error:
            status = error.code
            error.close()
            if not authenticated:
                raise MeshyError("MESHY_DOWNLOAD_HTTP", f"Không tải được GLB từ Meshy (HTTP {status}).") from None
            messages = {
                400: ("MESHY_INPUT", "Meshy từ chối tham số hoặc ảnh. Hãy kiểm tra lại ảnh và cấu hình."),
                401: ("MESHY_AUTH", "Meshy từ chối API key. Kiểm tra cấu hình backend."),
                402: ("MESHY_CREDITS", "Meshy báo thiếu credits hoặc gói API chưa phù hợp."),
                403: ("MESHY_ACCESS", "Tài khoản chưa có quyền thực hiện tác vụ Meshy."),
                429: ("MESHY_RATE_LIMIT", "Meshy đang giới hạn yêu cầu. Hãy kiểm tra tài khoản và thử sau."),
            }
            code, message = messages.get(status, ("MESHY_API_HTTP", f"Meshy trả lỗi HTTP {status}."))
            if payload is not None and (status >= 500 or status == 408):
                raise submission_unknown() from None
            raise MeshyError(code, message, transient=status in (408, 429) or status >= 500) from None
        except (URLError, OSError, http.client.HTTPException):
            if payload is not None:
                raise submission_unknown() from None
            raise MeshyError("MESHY_NETWORK", "Không kết nối được tới Meshy.", transient=True) from None

    def task(self, deadline, *, task_id=None, image_urls=None):
        creating = task_id is None
        if (creating and not 1 <= len(image_urls or []) <= MESHY_MAX_PHOTOS) or (
            not creating and not TASK_ID.fullmatch(task_id)
        ):
            raise ValueError("Invalid Meshy image count or task identifier")
        url = f"{API_ROOT}/multi-image-to-3d" if creating else f"{API_ROOT}/tasks/{task_id}"
        payload = None
        if creating:
            payload = {
                "image_urls": image_urls,
                "ai_model": "meshy-7.5",
                "geometry_resolution": "standard",
                "should_texture": True,
                "texture_model": "meshy-7",
                "texture_resolution": "2k",
                "target_formats": ["glb"],
                "should_remesh": True,
                "topology": "triangle",
                "target_polycount": 30_000,
            }
        try:
            with self._request(url, deadline, payload=payload) as response:
                body = bytearray()
                while chunk := response.read1(128 * 1024):
                    check_deadline(deadline)
                    body.extend(chunk)
                    if len(body) > 12 * 1024**2:
                        raise ValueError("Oversized Meshy task response")
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise ValueError("Invalid Meshy task response")
                try:
                    wait = max(1, min(60, int(response.headers.get("Retry-After", 5))))
                except (TypeError, ValueError):
                    wait = 5
        except (ValueError, OSError, http.client.HTTPException):
            if creating:
                raise submission_unknown() from None
            raise MeshyError("MESHY_RESPONSE", "Không đọc được phản hồi tác vụ Meshy.", transient=True) from None
        returned_id = data.get("id")
        if not isinstance(returned_id, str) or not TASK_ID.fullmatch(returned_id):
            if creating:
                raise submission_unknown()
            raise MeshyError("MESHY_RESPONSE", "Meshy trả về mã tác vụ không hợp lệ.")
        if not creating and returned_id != task_id:
            raise MeshyError("MESHY_RESPONSE", "Mã tác vụ Meshy không khớp phiên.")
        return data, wait

    def download(self, url, target, deadline, tick):
        try:
            address = urlsplit(url)
            allowed = (address.scheme == "https" and address.hostname == "assets.meshy.ai"
                       and address.port in (None, 443) and not address.username and not address.password)
        except (ValueError, TypeError):
            allowed = False
        if not allowed:
            raise MeshyError("MESHY_OUTPUT_URL", "Meshy không trả về URL tải GLB hợp lệ.")
        try:
            with self._request(url, deadline, authenticated=False) as response, target.open("xb") as output:
                length = response.headers.get("Content-Length")
                expected = int(length) if length is not None else None
                if expected is not None and not 20 <= expected <= MESHY_MAX_MODEL_BYTES:
                    raise MeshyError("MESHY_MODEL_SIZE", "GLB vượt giới hạn 250 MiB hoặc quá nhỏ.")
                size = 0
                while chunk := response.read1(256 * 1024):
                    tick()
                    size += len(chunk)
                    if size > MESHY_MAX_MODEL_BYTES:
                        raise MeshyError("MESHY_MODEL_SIZE", "GLB vượt giới hạn 250 MiB.")
                    output.write(chunk)
                if size < 20 or (expected is not None and size != expected):
                    raise MeshyError("MESHY_DOWNLOAD_INCOMPLETE", "Tải GLB chưa đủ dữ liệu.")
        except (ValueError, OSError, http.client.HTTPException):
            raise MeshyError("MESHY_DOWNLOAD", "Tải hoặc lưu GLB từ Meshy bị gián đoạn.") from None


def submission_unknown():
    return MeshyError("MESHY_SUBMIT_UNKNOWN", "Chưa xác nhận Meshy đã nhận tác vụ. Kiểm tra lịch sử Meshy trước khi tạo phiên mới để tránh trừ credits hai lần.")


def ordered_data_uris(folder):
    # Sorted server-assigned names preserve multipart order, starting with the front view.
    files = sorted((folder / "images").iterdir())
    if not 1 <= len(files) <= MESHY_MAX_PHOTOS:
        raise ValueError("Invalid number of stored Meshy inputs")
    for path in files:
        with Image.open(path) as source:
            source.draft("RGB", (1280, 1280))
            image = ImageOps.exif_transpose(source)
            image.thumbnail((1280, 1280))
            if image.has_transparency_data:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = image.convert("RGB")
            buffer = io.BytesIO()
            # Encoding a fresh JPEG applies orientation and strips EXIF/GPS.
            image.save(buffer, "JPEG", quality=88)
            yield "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def output_url(data):
    output = data.get("output")
    urls = output.get("model_urls") if isinstance(output, dict) else None
    glb = urls.get("glb") if isinstance(urls, dict) else None
    if not isinstance(glb, str) or not glb:
        raise MeshyError("MESHY_MISSING_GLB", "Meshy báo hoàn tất nhưng không trả về GLB.")
    return glb


def run_meshy(settings, store, row, stop, client_factory):
    scan_id = row["id"]
    folder = settings.scan_dir(scan_id)
    temporary = folder / "model.glb.tmp"
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(row["started_at"])).total_seconds()
    deadline = time.monotonic() + settings.meshy_timeout - max(0, age)
    last_heartbeat = float("-inf")

    def tick():
        nonlocal last_heartbeat
        check_deadline(deadline)
        if stop.is_set():
            raise MeshyError("MESHY_INTERRUPTED", "Worker dừng giữa chừng. Hãy khởi động lại để tiếp tục tác vụ Meshy.")
        now = time.monotonic()
        if now - last_heartbeat >= 1:
            store.heartbeat(os.getpid())
            last_heartbeat = now

    def pause(seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            tick()
            stop.wait(max(0, min(1, until - time.monotonic(), check_deadline(deadline))))
        tick()

    task_id = row["meshy_task_id"]
    try:
        temporary.unlink(missing_ok=True)
        if not settings.meshy_enabled:
            raise MeshyError("MESHY_DISABLED", "Máy chủ chưa bật Meshy hoặc chưa cho phép dùng credits.")
        tick()
        client = client_factory(settings.meshy_key)
        if not task_id:
            images = list(ordered_data_uris(folder))
            tick()
            store.meshy_progress(scan_id, "meshy_submitting")
            data, delay = client.task(deadline, image_urls=images)
            task_id = data["id"]
            store.meshy_progress(scan_id, "meshy_generating", task_id=task_id)
            del images
        else:
            data, delay = {}, 0

        progress = row.get("progress") or 0
        while True:
            tick()
            status = data.get("status")
            if status == "SUCCEEDED":
                break
            if status == "FAILED":
                raise MeshyError("MESHY_FAILED", "Meshy không dựng được mô hình. Hãy kiểm tra ảnh cùng vật thể, đủ sáng và chủ thể rõ.")
            if status == "CANCELED":
                raise MeshyError("MESHY_CANCELED", "Tác vụ Meshy đã bị hủy.")
            if data and status not in ("PENDING", "IN_PROGRESS"):
                raise MeshyError("MESHY_RESPONSE", "Meshy trả trạng thái tác vụ chưa được hỗ trợ.")
            value = data.get("progress")
            if type(value) is int:
                progress = max(progress, min(99, value))
            store.meshy_progress(scan_id, "meshy_queued" if status == "PENDING" else "meshy_generating", progress)
            pause(delay)
            try:
                data, delay = client.task(deadline, task_id=task_id)
            except MeshyError as error:
                if not error.transient:
                    raise
                store.meshy_progress(scan_id, "meshy_reconnecting", progress)
                pause(5)
                data, delay = {}, 0

        store.meshy_progress(scan_id, "meshy_downloading", 99)
        if shutil.disk_usage(folder).free < settings.min_free_bytes + MESHY_MAX_MODEL_BYTES:
            raise MeshyError("MESHY_STORAGE", "Máy chủ không đủ dung lượng để lưu GLB.")
        client.download(output_url(data), temporary, deadline, tick)
        store.meshy_progress(scan_id, "validating_model", 99)
        try:
            model = validate(temporary, require_embedded=True)
        except (ValueError, TypeError, LookupError, OSError, OverflowError, AttributeError):
            raise MeshyError("MESHY_INVALID_GLB", "Tệp Meshy tải về không phải GLB có lưới và texture nhúng hợp lệ.") from None
        tick()
        temporary.replace(folder / "model.glb")
        model.pop("file", None)
        store.meshy_progress(scan_id, "validating_model", 100)
        store.finish(scan_id, model=model)
    except MeshyError as error:
        if error.code == "MESHY_INTERRUPTED" and task_id:
            store.requeue_meshy(scan_id)
        else:
            store.finish(scan_id, code=error.code, message=str(error))
        LOGGER.warning("Meshy job %s: %s", scan_id, error.code)
    except (OSError, ValueError, KeyError):
        store.finish(scan_id, code="MESHY_LOCAL_ERROR", message="Không đọc được ảnh AI hoặc không lưu được kết quả trên máy chủ.")
        LOGGER.warning("Meshy job %s: local input or storage error", scan_id)
    finally:
        temporary.unlink(missing_ok=True)
