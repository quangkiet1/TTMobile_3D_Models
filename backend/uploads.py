import hashlib
import json
from pathlib import PureWindowsPath
import shutil
import warnings

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from .store import QueueFull, RequestConflict
from .filesystem import rename_new
from .config import MESHY_MAX_FILE_BYTES, MESHY_MAX_PHOTOS
from .joblog import event
from .video_probe import ProbeError, inspect_video


def reject(message, status=422):
    raise HTTPException(status, detail={"code": "INVALID_IMAGES", "message": message})


def clean_owned_folder(path, settings):
    """Only remove the UUID folder allocated by this upload handler."""
    from uuid import UUID
    UUID(path.name)
    parent = path.resolve().parent
    allowed = {(settings.data_dir / name).resolve() for name in ("incoming", "scans")}
    if parent not in allowed or path.is_symlink():
        raise RuntimeError("Refusing cleanup outside the allocated upload folder")
    if path.exists():
        shutil.rmtree(path)


def accept_uploads(files, name, scan_id, settings, store, request_id=None, *, source="photos"):
    ai = source == "meshy"
    minimum, maximum = (1, MESHY_MAX_PHOTOS) if ai else (settings.min_photos, settings.max_photos)
    file_limit = min(MESHY_MAX_FILE_BYTES, settings.max_file_bytes) if ai else settings.max_file_bytes
    batch_limit = min(maximum * file_limit, settings.max_batch_bytes) if ai else settings.max_batch_bytes
    if not minimum <= len(files) <= maximum:
        reject(f"Cần {minimum}–{maximum} ảnh JPG/PNG khác nhau.")
    if shutil.disk_usage(settings.data_dir).free < settings.min_free_bytes + batch_limit:
        raise HTTPException(507, detail={"code": "LOW_DISK", "message": "Không đủ dung lượng trống để nhận bộ ảnh; cần dự phòng ít nhất 2 GiB."})
    staging = settings.data_dir / "incoming" / scan_id
    final = settings.scan_dir(scan_id)
    staging.mkdir(exist_ok=False)
    (staging / "images").mkdir()
    destination = staging
    manifest, seen, total = [], set(), 0
    try:
        for number, upload in enumerate(files, 1):
            temporary = staging / "images" / f"{number:04d}.upload"
            digest = hashlib.sha256()
            size = 0
            with temporary.open("xb") as output:
                while chunk := upload.file.read(1024**2):
                    size += len(chunk)
                    total += len(chunk)
                    if size > file_limit or total > batch_limit:
                        reject("Ảnh AI tối đa 20 MB mỗi tệp." if ai else "Mỗi ảnh tối đa 50 MiB, tổng ảnh tối đa 500 MiB.", 413)
                    digest.update(chunk)
                    output.write(chunk)
            if size == 0:
                reject(f"Ảnh {number} rỗng.")
            fingerprint = digest.hexdigest()
            if fingerprint in seen:
                reject(f"Ảnh {number} trùng hoàn toàn với một ảnh trong bộ; hãy bỏ ảnh trùng.")
            seen.add(fingerprint)
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with Image.open(temporary) as image:
                        width, height = image.size
                        kind = image.format
                        if kind not in ("JPEG", "PNG"):
                            reject(f"Ảnh {number}: chỉ hỗ trợ JPG/PNG.")
                        if min(width, height) < 320 or width * height > settings.max_pixels:
                            reject(f"Ảnh {number}: cạnh ngắn cần ≥320 px, tối đa {settings.max_pixels // 1_000_000} megapixel.")
                        image.verify()
                    with Image.open(temporary) as image:
                        image.draft("RGB", (512, 512))
                        image.load()
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
                reject(f"Ảnh {number} không đọc được hoặc đã hỏng.")
            target = temporary.with_suffix(".jpg" if kind == "JPEG" else ".png")
            rename_new(temporary, target)
            original = PureWindowsPath(upload.filename or "image").name
            original = "".join(c for c in original if c.isprintable())[:180]
            manifest.append({"file": target.name, "originalName": original, "sha256": fingerprint,
                             "width": width, "height": height, "bytes": size})
        (staging / "inputs.json").write_text(json.dumps({"scanId": scan_id, "images": manifest}, ensure_ascii=False, indent=2), encoding="utf-8")
        rename_new(staging, final)
        destination = final
        try:
            fields = [name, [p["sha256"] for p in manifest]]
            if ai:
                fields.insert(0, source)
            fingerprint = hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()
            accepted_id = store.enqueue(scan_id, name, len(manifest), request_id, fingerprint, source=source)
        except QueueFull:
            raise HTTPException(503, detail={"code": "QUEUE_FULL", "message": "Hàng đợi đã đầy. Hãy chờ tác vụ trước hoàn tất rồi thử lại."}, headers={"Retry-After": "30"}) from None
        except RequestConflict:
            raise HTTPException(409, detail={"code": "REQUEST_CONFLICT", "message": "Mã yêu cầu này đã dùng cho bộ ảnh khác. Hãy tạo phiên mới."}) from None
        if accepted_id != scan_id:
            clean_owned_folder(destination, settings)
        return accepted_id
    except BaseException:
        clean_owned_folder(destination, settings)
        raise


def accept_video(upload, name, scan_id, settings, store, request_id=None):
    """Persist one clip and validate it before enqueue; reconstruction stays in worker."""
    extension = PureWindowsPath(upload.filename or "").suffix.lower()
    if extension not in {".mp4", ".mov", ".m4v", ".webm", ".mkv"}:
        raise HTTPException(422, detail={"code": "VIDEO_FORMAT", "message": "Chỉ nhận một video MP4, MOV, M4V, WebM hoặc MKV."})
    if shutil.disk_usage(settings.data_dir).free < settings.min_free_bytes + settings.max_video_bytes:
        raise HTTPException(507, detail={"code": "LOW_DISK", "message": "Không đủ dung lượng nhận video."})
    staging = settings.data_dir / "incoming" / scan_id
    staging.mkdir(exist_ok=False)
    destination = staging
    try:
        digest, size = hashlib.sha256(), 0
        with (staging / "source.video").open("xb") as output:
            while chunk := upload.file.read(1024**2):
                size += len(chunk)
                if size > settings.max_video_bytes:
                    raise HTTPException(413, detail={"code": "VIDEO_TOO_LARGE", "message": f"Video tối đa {settings.max_video_bytes / 1024**2:g} MiB."})
                digest.update(chunk)
                output.write(chunk)
        if not size:
            raise HTTPException(422, detail={"code": "INVALID_VIDEO", "message": "Video rỗng."})
        source = staging / "source.video"
        with source.open("rb") as stream:
            header = stream.read(16)
        iso = len(header) >= 12 and header[4:8] == b"ftyp"
        ebml = header.startswith(b"\x1a\x45\xdf\xa3")
        if not (iso or ebml):
            raise HTTPException(422, detail={"code": "VIDEO_FORMAT", "message": "Nội dung tệp không phải video MP4/MOV/WebM/MKV được hỗ trợ."})
        try:
            metadata = inspect_video(source, settings)
        except ProbeError as error:
            raise HTTPException(error.status, detail={"code": error.code, "message": str(error)}) from None
        metadata["container"] = "iso_bmff" if iso else "ebml"
        (staging / "video_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        event(staging, "upload_validated", pipelineMode=settings.pipeline_mode, bytes=size,
              durationSeconds=metadata["durationSeconds"], width=metadata["width"], height=metadata["height"])
        fingerprint = digest.hexdigest()
        manifest = {"scanId": scan_id, "source": "video", "video": {"file": "source.video", "bytes": size,
                    "sha256": fingerprint, **metadata}, "images": []}
        (staging / "inputs.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        final = settings.scan_dir(scan_id)
        rename_new(staging, final)
        destination = final
        request_hash = hashlib.sha256(json.dumps(["video", name, fingerprint], ensure_ascii=False).encode()).hexdigest()
        try:
            accepted_id = store.enqueue(scan_id, name, 0, request_id, request_hash, source="video")
        except QueueFull:
            raise HTTPException(503, detail={"code": "QUEUE_FULL", "message": "Hàng đợi đã đầy, thử lại sau."}, headers={"Retry-After": "30"}) from None
        except RequestConflict:
            raise HTTPException(409, detail={"code": "REQUEST_CONFLICT", "message": "Mã yêu cầu đã dùng cho dữ liệu khác."}) from None
        if accepted_id != scan_id:
            clean_owned_folder(destination, settings)
        return accepted_id
    except BaseException:
        clean_owned_folder(destination, settings)
        raise
