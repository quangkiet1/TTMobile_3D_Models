from contextlib import asynccontextmanager
import json
import hashlib
import logging
import re
import sqlite3
from threading import Lock
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .config import MESHY_MAX_FILE_BYTES, MESHY_MAX_PHOTOS, MOCK_NOTICE, Settings
from .diagnostics import saved_reconstruction_failure
from .store import RequestConflict, Store
from .uploads import accept_uploads, accept_video

logger = logging.getLogger(__name__)


class ScanError(BaseModel):
    code: str
    message: str


class ViewerReview(BaseModel):
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    loaded: bool = Field(strict=True)
    accepted: bool = Field(strict=True)
    renderer: Literal["android-model-viewer"]


class ScanView(BaseModel):
    scanId: str
    name: str
    status: Literal["queued", "processing", "completed", "failed"]
    imageCount: int
    source: Literal["photos", "video", "meshy"] = "photos"
    createdAt: str
    startedAt: str | None
    finishedAt: str | None
    stage: str | None
    progress: int | None = None
    error: ScanError | None
    model: dict | None
    pipelineMode: Literal["mock", "real"]
    mock: bool
    notice: str | None
    inputVideoSha256: str | None = None


def view(row, folder=None):
    model = json.loads(row["model"]) if row["model"] else None
    error = json.loads(row["error"]) if row["error"] else None
    if row["status"] == "failed" and folder is not None and error and error.get("code") in {"PIPELINE_FAILED", "INSUFFICIENT_OVERLAP"}:
        error = saved_reconstruction_failure(folder) or error
    if model:
        model["url"] = f"/scans/{row['id']}/model"
    mode = json.loads(row["configuration"]).get("pipeline_mode", "real")
    video_hash = None
    if folder is not None and row.get('source') == 'video':
        try:
            candidate = json.loads((folder/'inputs.json').read_text(encoding='utf-8')).get('video',{}).get('sha256')
            if isinstance(candidate,str) and re.fullmatch('[a-f0-9]{64}',candidate):video_hash=candidate
        except (OSError, ValueError, AttributeError):
            pass
    return ScanView(scanId=row["id"], name=row["name"], status=row["status"], imageCount=row["image_count"], source=row.get("source", "photos"),
                    createdAt=row["created_at"], startedAt=row["started_at"], finishedAt=row["finished_at"],
                    stage=row["stage"], progress=row.get("progress"), error=error, model=model,
                    pipelineMode=mode, mock=mode == "mock", notice=MOCK_NOTICE if mode == "mock" else None,
                    inputVideoSha256=video_hash)


def create_app(settings=None):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(settings)
        yield

    app = FastAPI(title="Object 3D Scanner API", version="0.7.0", lifespan=lifespan,
                  max_body_size=(settings.max_video_bytes if settings.video_only else settings.max_batch_bytes) + 2 * 1024**2,
                  form_limits={"max_files": 1 if settings.video_only else settings.max_photos + 1,
                               "max_fields": 1, "max_part_size": 1024})
    app.state.settings = settings
    upload_lock = Lock()

    @app.exception_handler(sqlite3.Error)
    async def database_error(request: Request, error: sqlite3.Error):
        logger.error("Queue database unavailable: %s", error)
        return JSONResponse(status_code=503, content={"detail": {"code": "QUEUE_UNAVAILABLE", "message": "Không truy cập được hàng đợi. Kiểm tra dung lượng, quyền ghi và log máy chủ rồi thử lại."}}, headers={"Retry-After": "5"})

    def get(scan_id):
        row = app.state.store.get(scan_id)
        if not row:
            raise HTTPException(404, detail={"code": "SCAN_NOT_FOUND", "message": "Không tìm thấy phiên dựng 3D."})
        return row

    @app.get("/health")
    def health():
        data_id = hashlib.sha256(str(settings.data_dir).casefold().encode()).hexdigest()[:16]
        return {"status": "ok", "service": "object_3d_scanner", "dataId": data_id,
                "pipelineMode": settings.pipeline_mode, "mock": settings.pipeline_mode == "mock",
                "notice": MOCK_NOTICE if settings.pipeline_mode == "mock" else None,
                **app.state.store.health(), "capabilities": {"idempotency": True, "requestLookup": True, "video": True,
                                                              "videoLookup": True, "viewerReview": settings.pipeline_mode=='real' and settings.video_only,
                                                              "photos": not settings.video_only, "meshy": settings.meshy_enabled},
                "limits": {"minPhotos": settings.min_photos, "maxPhotos": settings.max_photos,
                           "maxFileBytes": settings.max_file_bytes, "maxBatchBytes": settings.max_batch_bytes,
                           "maxPixels": settings.max_pixels, "maxPending": settings.max_pending,
                           "maxMeshyPhotos": MESHY_MAX_PHOTOS, "maxMeshyFileBytes": MESHY_MAX_FILE_BYTES,
                           "maxVideoBytes": settings.max_video_bytes, "maxVideoSeconds": settings.max_video_seconds,
                           "maxVideoFrames": settings.max_video_frames}}

    def queue_photos(files, name, idempotency_key, *, source):
        if not upload_lock.acquire(blocking=False):
            raise HTTPException(503, detail={"code": "UPLOAD_BUSY", "message": "Đang kiểm tra bộ ảnh khác. Hãy thử lại sau."}, headers={"Retry-After": "5"})
        try:
            scan_id = str(uuid4())
            scan_id = accept_uploads(files, name, scan_id, settings, app.state.store,
                                     str(idempotency_key) if idempotency_key else None, source=source)
            logger.info("Scan queued id=%s photos=%s", scan_id, len(files))
            return view(get(scan_id), settings.scan_dir(scan_id))
        except OSError:
            logger.exception("Could not persist upload")
            raise HTTPException(507, detail={"code": "STORAGE_ERROR", "message": "Không lưu được bộ ảnh. Kiểm tra dung lượng và quyền ghi thư mục dữ liệu."}) from None
        finally:
            upload_lock.release()
            for upload in files:
                upload.file.close()

    def create_scan(files: Annotated[list[UploadFile], File(description="8–9 manual JPG/PNG photos")],
                    name: Annotated[str, Form(min_length=1, max_length=80)] = "Vật thể",
                    idempotency_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None):
        return queue_photos(files, name, idempotency_key, source="photos")

    def create_meshy(files: Annotated[list[UploadFile], File(min_length=1, max_length=MESHY_MAX_PHOTOS,
                                                            description="1–4 JPG/PNG photos, front view first")],
                     idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
                     name: Annotated[str, Form(min_length=1, max_length=80)] = "Vật thể"):
        if not settings.meshy_enabled:
            raise HTTPException(503, detail={"code": "MESHY_DISABLED",
                                            "message": "Máy chủ chưa bật Meshy. Cần cấu hình API key và cho phép sử dụng credits."})
        return queue_photos(files, name, idempotency_key, source="meshy")

    # Legacy routes remain available only to explicit historical test profiles.
    # Production entry points use video_only=True and never register them.
    if not settings.video_only:
        app.post("/scans", status_code=202, response_model=ScanView)(create_scan)
        app.post("/scans/meshy", status_code=202, response_model=ScanView,
                 max_body_size=MESHY_MAX_PHOTOS * MESHY_MAX_FILE_BYTES + 1024**2,
                 form_limits={"max_files": MESHY_MAX_PHOTOS, "max_fields": 1, "max_part_size": 1024})(create_meshy)

    @app.post("/scans/video", status_code=202, response_model=ScanView,
              max_body_size=settings.max_video_bytes + 2 * 1024**2)
    def create_video(file: Annotated[list[UploadFile], File(min_length=1, max_length=1, description="Exactly one video, at most 60 seconds and 250 MiB")],
                     name: Annotated[str, Form(min_length=1, max_length=80)] = "Vật thể",
                     idempotency_key: Annotated[UUID | None, Header(alias="Idempotency-Key")] = None):
        if not upload_lock.acquire(blocking=False):
            raise HTTPException(503, detail={"code": "UPLOAD_BUSY", "message": "Đang nhận dữ liệu khác, thử lại sau."}, headers={"Retry-After": "5"})
        try:
            scan_id = accept_video(file[0], name, str(uuid4()), settings, app.state.store,
                                   str(idempotency_key) if idempotency_key else None)
            return view(get(scan_id), settings.scan_dir(scan_id))
        except OSError:
            logger.exception("Could not persist video")
            raise HTTPException(507, detail={"code": "STORAGE_ERROR", "message": "Không lưu được video; kiểm tra dung lượng máy chủ."}) from None
        finally:
            upload_lock.release()
            for upload in file:
                upload.file.close()

    @app.get("/scans/by-request/{request_id}", response_model=ScanView)
    def get_by_request(request_id: UUID):
        row = app.state.store.by_request(str(request_id))
        if not row:
            raise HTTPException(404, detail={"code": "REQUEST_NOT_FOUND", "message": "Chưa tìm thấy tác vụ của mã yêu cầu này."})
        return view(row, settings.scan_dir(row["id"]))

    @app.get("/scans/by-video/{video_hash}", response_model=ScanView)
    def by_video(video_hash: str):
        if not re.fullmatch('[a-f0-9]{64}',video_hash):
            raise HTTPException(422,detail={"code":"INVALID_VIDEO_HASH","message":"Mã video không hợp lệ."})
        for row in app.state.store.recent_videos():
            result=view(row,settings.scan_dir(row['id']))
            if result.pipelineMode==settings.pipeline_mode and result.inputVideoSha256==video_hash:
                return result
        raise HTTPException(404,detail={"code":"SCAN_NOT_FOUND","message":"Chưa có phiên cho video này trong 100 phiên gần nhất trên PC."})

    @app.get("/scans/{scan_id}", response_model=ScanView)
    def get_scan(scan_id: UUID):
        return view(get(str(scan_id)), settings.scan_dir(scan_id))

    @app.get("/scans/{scan_id}/model", response_class=FileResponse, responses={200: {"content": {"model/gltf-binary": {}}},
                                                409: {"description": "Scan not completed"}, 410: {"description": "Model missing"}})
    def model(scan_id: UUID):
        row = get(str(scan_id))
        preview = row["status"] == "processing" and row["stage"] == "awaiting_viewer" and bool(row["model"])
        if row["status"] != "completed" and not preview:
            raise HTTPException(409, detail={"code": "MODEL_NOT_READY", "message": "Phiên chưa hoàn tất thành công.", "status": row["status"]})
        path = settings.scan_dir(scan_id) / "model.glb"
        if not path.is_file():
            raise HTTPException(410, detail={"code": "MODEL_MISSING", "message": "File mô hình không còn trên máy chủ. Hãy tạo phiên mới."})
        metadata = json.loads(row["model"])
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if path.stat().st_size != metadata["bytes"] or digest != metadata["sha256"]:
            raise HTTPException(410, detail={"code": "MODEL_DAMAGED", "message": "Tệp mô hình đã thay đổi hoặc bị hỏng; cần tạo phiên mới."})
        mock = json.loads(row["configuration"]).get("pipeline_mode", "real") == "mock"
        return FileResponse(path, media_type="model/gltf-binary", filename=f"{'MOCK_' if mock else ''}{scan_id}.glb",
                            headers={"ETag": f'"{metadata["sha256"]}"', "Cache-Control": "private, no-cache",
                                     "X-Scan-Pipeline": "mock" if mock else "real",
                                     "X-Scan-Result": "mock-sample-not-a-scan" if mock else "candidate-awaiting-viewer" if preview else "reconstruction"})

    @app.post("/scans/{scan_id}/viewer-review", response_model=ScanView)
    def viewer_review(scan_id: UUID, review: ViewerReview):
        row = get(str(scan_id))
        if settings.pipeline_mode != "real" or not settings.video_only or row["source"] != "video":
            raise HTTPException(409, detail={"code": "REVIEW_NOT_APPLICABLE", "message": "Xác nhận viewer chỉ áp dụng cho kết quả video dựng thật."})
        path = settings.scan_dir(scan_id) / "model.glb"
        if review.loaded:
            metadata = json.loads(row["model"]) if row["model"] else None
            if not metadata or not path.is_file():
                raise HTTPException(409, detail={"code": "MODEL_NOT_READY", "message": "Chưa có GLB chờ xác nhận."})
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != review.sha256 or path.stat().st_size != metadata["bytes"]:
                raise HTTPException(409, detail={"code": "MODEL_DAMAGED", "message": "Hash hoặc dung lượng GLB không khớp kết quả chờ xác nhận."})
        try:
            app.state.store.review_model(str(scan_id), review.sha256, review.loaded, review.accepted)
        except RequestConflict:
            raise HTTPException(409, detail={"code": "REVIEW_CONFLICT", "message": "Job không chờ xác nhận hoặc hash mô hình không khớp."}) from None
        return view(get(str(scan_id)), settings.scan_dir(scan_id))

    return app


app = create_app()
