"""Milestone 1: local synthetic VIDEO + bundled sample, never evidence of a scan."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
from threading import Event, Thread
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import imageio_ffmpeg
import numpy as np
import pytest

from backend.config import MOCK_NOTICE, ROOT, Settings
from backend.main import create_app
from backend.processes import WorkerLock
from backend.store import Store
from backend.worker import Worker


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("mock_video_fixture") / "synthetic.mp4"
    writer = imageio_ffmpeg.write_frames(str(path), (320, 320), fps=6, codec="libx264",
                                         ffmpeg_log_level="error", output_params=["-threads", "1"])
    writer.send(None)
    try:
        for number in range(12):
            frame = np.full((320, 320, 3), 45 + number * 8, dtype=np.uint8)
            frame[80:240, 80:240] = [100, 200, 80]
            writer.send(frame)
    finally:
        writer.close()
    return path.read_bytes()


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "mock_data", min_free_bytes=0)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as api:
        yield api


def upload(client, raw, *, name="MOCK transport test", filename="clip.mp4", key=None):
    return client.post("/scans/video", files={"file": (filename, raw, "application/octet-stream")},
                       data={"name": name}, headers={"Idempotency-Key": str(key)} if key else {})


def test_runtime_defaults_are_video_only_mock_with_no_cloud(client, monkeypatch):
    monkeypatch.delenv("SCAN_PIPELINE_MODE", raising=False)
    monkeypatch.delenv("SCAN_DATA_DIR", raising=False)
    monkeypatch.setenv("MESHY_API_KEY", "fake-key-must-never-be-used")
    monkeypatch.setenv("MESHY_ALLOW_CREDITS", "1")
    config = Settings.from_env()
    assert config.pipeline_mode == "mock" and config.video_only and not config.meshy_enabled
    assert config.data_dir == ROOT / "local_data/video_scan_mock"
    result = client.get("/health").json()
    assert result["mock"] and result["notice"] == MOCK_NOTICE and result["pipelineMode"] == "mock"
    assert result["capabilities"] == {"idempotency": True, "requestLookup": True, "video": True,
                                      "photos": False, "meshy": False, "videoLookup": True, "viewerReview": False}
    paths = client.get("/openapi.json").json()["paths"]
    assert "/scans" not in paths and "/scans/meshy" not in paths and "/jobs" not in paths
    assert client.post("/scans").status_code == 404
    # The generic GET /scans/{uuid} route can return 405 for this POST path.
    assert client.post("/scans/meshy").status_code in {404, 405}


def test_valid_video_is_durable_labeled_and_does_not_execute_upload_name(client, settings, video):
    filename = "../../ngoài_đường_$(echo hacked).mp4"
    response = upload(client, video, filename=filename)
    assert response.status_code == 202, response.text
    body = response.json()
    assert str(UUID(body["scanId"])) == body["scanId"]
    assert body["status"] == "queued" and body["source"] == "video" and body["imageCount"] == 0
    assert body["mock"] and body["notice"] == MOCK_NOTICE and body["progress"] is None
    folder = settings.scan_dir(body["scanId"])
    assert (folder / "source.video").read_bytes() == video
    metadata = json.loads((folder / "video_metadata.json").read_text())
    assert metadata["durationSeconds"] == 2 and metadata["width"] == metadata["height"] == 320
    assert metadata["coverageVerified"] is False
    assert client.get(f"/scans/{body['scanId']}/model").status_code == 409
    for path in folder.rglob("*"):
        assert path.name.isascii() and " " not in path.name
    assert filename not in (folder / "job.log").read_text(encoding="utf8")
    assert not list((settings.data_dir / "incoming").iterdir())


def test_mock_worker_returns_actual_sample_with_headers_hash_and_no_real_pipeline(client, settings, video):
    scan_id = upload(client, video).json()["scanId"]
    def forbidden(*_):
        pytest.fail("Mock must never call photogrammetry or cloud factory")
    Worker(settings, command_factory=forbidden, meshy_client_factory=forbidden).run(once=True)
    status = client.get(f"/scans/{scan_id}").json()
    assert status["status"] == "completed", status
    assert status["mock"] and status["model"]["mock"] and status["notice"] == MOCK_NOTICE
    assert status["model"]["triangles"] > 0 and status["imageCount"] == 0
    download = client.get(f"/scans/{scan_id}/model")
    assert download.status_code == 200 and download.headers["content-type"] == "model/gltf-binary"
    assert download.headers["x-scan-result"] == "mock-sample-not-a-scan"
    assert "MOCK_" in download.headers["content-disposition"]
    assert download.content == (ROOT / "assets/models/Box.glb").read_bytes()
    assert hashlib.sha256(download.content).hexdigest() == status["model"]["sha256"]
    assert download.content[:8] == b"glTF\x02\0\0\0"
    folder = settings.scan_dir(scan_id)
    report = json.loads((folder / "work/report.json").read_text(encoding="utf8"))
    assert report["mock"] and report["videoUsedForReconstruction"] is False
    assert not (folder / "images").exists() and not (folder / "video.log").exists()
    assert "MOCK" in (folder / "pipeline.log").read_text()
    assert "completed" in (folder / "job.log").read_text(encoding="utf8")
    # Detect even same-size tampering instead of serving a damaged result.
    path = folder / "model.glb"
    path.write_bytes(b"x" + download.content[1:])
    assert client.get(f"/scans/{scan_id}/model").status_code == 410
    path.unlink()
    assert client.get(f"/scans/{scan_id}/model").status_code == 410


def test_queue_has_exactly_one_processing_and_survives_api_restart(client, settings, video):
    first = upload(client, video).json()["scanId"]
    second = upload(client, video).json()["scanId"]
    store = Store(settings)
    claimed = store.claim()
    assert claimed["id"] == first
    assert Store(settings).claim() is None
    assert client.get(f"/scans/{first}").json()["status"] == "processing"
    assert client.get(f"/scans/{second}").json()["status"] == "queued"
    with WorkerLock(settings.data_dir / "worker.lock"):
        with pytest.raises(RuntimeError, match="Another worker"):
            with WorkerLock(settings.data_dir / "worker.lock"):
                pytest.fail("Second worker acquired the same lock")
    Worker(settings).run_job(claimed)
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(f"/scans/{first}").json()["status"] == "completed"
        assert restarted.get(f"/scans/{second}").json()["status"] == "queued"
        Worker(settings).run(once=True)
        assert restarted.get(f"/scans/{second}").json()["status"] == "completed"


@pytest.mark.parametrize("raw,filename,code", [
    (b"", "empty.mp4", "INVALID_VIDEO"),
    (b"not video", "fake.mp4", "VIDEO_FORMAT"),
    (b"\0\0\0\x18ftypisom" + b"x" * 100, "corrupt.mp4", "INVALID_VIDEO"),
    (b"file:///private", "playlist.m3u8", "VIDEO_FORMAT"),
])
def test_bad_upload_does_not_create_a_job_or_leave_staging(client, settings, raw, filename, code):
    response = upload(client, raw, filename=filename)
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == code
    assert Store(settings).health()["counts"] == {}
    assert not list((settings.data_dir / "incoming").iterdir())
    assert not list((settings.data_dir / "scans").iterdir())


def test_reject_extension_even_for_decodable_video(client, video):
    assert upload(client, video, filename="image.jpg").json()["detail"]["code"] == "VIDEO_FORMAT"


def test_exactly_one_file_and_valid_job_id(client, video):
    assert client.post("/scans/video").status_code == 422
    response = client.post("/scans/video", files=[("file", ("a.mp4", video)), ("file", ("b.mp4", video))])
    assert response.status_code in {400, 422}
    assert client.get("/scans/not-a-uuid").status_code == 422
    assert client.get(f"/scans/{uuid4()}").status_code == 404


@pytest.mark.parametrize("overrides,code,status", [
    ({"max_video_bytes": 4}, "VIDEO_TOO_LARGE", 413),
    ({"max_video_seconds": 1}, "VIDEO_DURATION", 422),
    ({"video_probe_timeout": .001}, "VIDEO_PROBE_TIMEOUT", 422),
    ({"min_free_bytes": 2**60}, "LOW_DISK", 507),
])
def test_limits_are_atomic(settings, video, overrides, code, status):
    with TestClient(create_app(replace(settings, **overrides))) as client:
        result = upload(client, video)
        assert result.status_code == status, result.text
        assert result.json()["detail"]["code"] == code
    assert not list((settings.data_dir / "incoming").iterdir())
    assert Store(settings).health()["counts"] == {}


def test_queue_full_and_idempotency_preserve_original_job(settings, video):
    with TestClient(create_app(replace(settings, max_pending=1))) as client:
        key = uuid4()
        first = upload(client, video, key=key)
        assert first.status_code == 202
        retry = upload(client, video, key=key)
        assert retry.json()["scanId"] == first.json()["scanId"]
        assert client.get(f"/scans/by-request/{key}").json() == first.json()
        assert upload(client, video, key=key, name="different").status_code == 409
        full = upload(client, video)
        assert full.status_code == 503 and full.json()["detail"]["code"] == "QUEUE_FULL"
        assert full.headers["retry-after"] == "30"
    assert len(list((settings.data_dir / "scans").iterdir())) == 1
    assert not list((settings.data_dir / "incoming").iterdir())


def test_upload_validation_busy_does_not_block_health(client, video, monkeypatch):
    import backend.uploads as uploads
    original = uploads.inspect_video
    entered, release = Event(), Event()
    def wait(*args):
        entered.set()
        assert release.wait(15)
        return original(*args)
    monkeypatch.setattr(uploads, "inspect_video", wait)
    replies = []
    thread = Thread(target=lambda: replies.append(upload(client, video)))
    thread.start()
    try:
        assert entered.wait(10)
        assert client.get("/health").status_code == 200
        busy = upload(client, video)
        assert busy.status_code == 503 and busy.json()["detail"]["code"] == "UPLOAD_BUSY"
        assert busy.headers["retry-after"] == "5"
    finally:
        release.set()
        thread.join(20)
    assert not thread.is_alive() and replies[0].status_code == 202


@pytest.mark.parametrize("timeout", [False, True])
def test_mock_failure_and_timeout_never_publish_sample(client, settings, video, timeout):
    scan_id = upload(client, video).json()["scanId"]
    command = [sys.executable, "-c", "import time; time.sleep(30)" if timeout else "raise SystemExit(7)"]
    Worker(replace(settings, pipeline_timeout=.05 if timeout else 10),
           mock_command_factory=lambda *_: command).run(once=True)
    result = client.get(f"/scans/{scan_id}").json()
    assert result["status"] == "failed" and result["model"] is None
    assert result["error"]["code"] == ("PIPELINE_TIMEOUT" if timeout else "MOCK_PIPELINE_FAILED")
    assert result["mock"] and client.get(f"/scans/{scan_id}/model").status_code == 409
    assert (settings.scan_dir(scan_id) / "source.video").read_bytes() == video


def test_interrupted_job_is_failed_with_source_preserved(client, settings, video):
    scan_id = upload(client, video).json()["scanId"]
    assert Store(settings).claim()["id"] == scan_id
    folder = settings.scan_dir(scan_id)
    (folder / "model.glb.tmp").write_bytes(b"partial")
    Worker(settings).run(once=True)
    result = client.get(f"/scans/{scan_id}").json()
    assert result["status"] == "failed" and result["error"]["code"] == "WORKER_INTERRUPTED"
    assert not (folder / "model.glb.tmp").exists()
    assert (folder / "source.video").read_bytes() == video


def test_worker_mode_cannot_turn_a_mock_job_into_real_reconstruction(client, settings, video):
    scan_id = upload(client, video).json()["scanId"]
    Worker(replace(settings, pipeline_mode="real")).run(once=True)
    result = client.get(f"/scans/{scan_id}").json()
    assert result["status"] == "failed" and result["error"]["code"] == "PIPELINE_MODE_MISMATCH"
    assert result["mock"] and result["model"] is None


def test_missing_decoder_is_a_server_error_not_a_bad_video(client, settings, video, tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGEIO_FFMPEG_EXE", str(tmp_path / "missing_ffmpeg.exe"))
    result = upload(client, video)
    assert result.status_code == 503, result.text
    assert result.json()["detail"]["code"] == "VIDEO_PROBE_UNAVAILABLE"
    assert Store(settings).health()["counts"] == {}
    assert not list((settings.data_dir / "incoming").iterdir())
