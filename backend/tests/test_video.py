"""Codec/selection fixtures are synthetic 2D motion, never evidence of a reconstructed object."""
from dataclasses import replace
import hashlib
import json
import sys

import imageio_ffmpeg
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.store import Store
from backend.video import VideoError, extract
from backend.worker import Worker


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    root = tmp_path_factory.mktemp("codec_fixtures")
    rng = np.random.default_rng(123)
    texture = rng.integers(20, 230, (480, 1200, 3), dtype=np.uint8)
    import cv2
    texture = cv2.GaussianBlur(texture, (3, 3), 0)
    for x in range(30, 1150, 75):
        cv2.putText(texture, str(x), (x, 200), cv2.FONT_HERSHEY_SIMPLEX, 1., (240, 10, 20), 2)
    paths = {}
    for moving in (False, True):
        path = root / ("moving.mp4" if moving else "static.mp4")
        writer = imageio_ffmpeg.write_frames(str(path), (640, 480), fps=12, codec="libx264",
            quality=8, ffmpeg_log_level="error", output_params=["-threads", "2"])
        writer.send(None)
        try:
            for number in range(120):
                offset = number*3 if moving else 0
                writer.send(np.ascontiguousarray(texture[:, offset:offset+640]))
        finally:
            writer.close()
        paths["moving" if moving else "static"] = path
    return paths


def prepare(folder, clip):
    folder.mkdir()
    raw = clip.read_bytes()
    (folder / "source.video").write_bytes(raw)
    manifest = {"source": "video", "video": {"sha256": hashlib.sha256(raw).hexdigest()}, "images": []}
    (folder / "inputs.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def test_actual_codec_selects_more_than_nine_frames_with_provenance(tmp_path, clips):
    folder = prepare(tmp_path / "scan", clips["moving"])
    report = extract(folder, maximum=20, minimum=12, max_side=640)
    assert report["status"] == "completed"
    assert 12 <= report["selectedCount"] <= 20
    assert len(list((folder / "images").glob("*.jpg"))) == report["selectedCount"]
    manifest = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
    assert manifest["source"] == "video"
    for selected in manifest["images"]:
        path = folder / "images" / selected["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == selected["sha256"]
        assert selected["sampleTimeSeconds"] >= 0
    assert any(p["reason"] == "lower_quality_in_time_bin" for p in report["candidates"])
    assert (folder / "source.video").read_bytes() == clips["moving"].read_bytes()
    assert not list(folder.glob("*.glb"))


def test_static_clip_cannot_become_many_distinct_views(tmp_path, clips):
    folder = prepare(tmp_path / "scan", clips["static"])
    with pytest.raises(VideoError, match="Chỉ chọn được") as error:
        extract(folder, max_side=640)
    assert error.value.code == "VIDEO_INSUFFICIENT_VIEWS"
    assert not (folder / "images").exists()


def test_duration_and_modified_source_are_rejected(tmp_path, clips):
    folder = prepare(tmp_path / "scan", clips["moving"])
    with pytest.raises(VideoError) as error:
        extract(folder, max_seconds=1, max_side=640)
    assert error.value.code == "VIDEO_LIMITS"
    folder = prepare(tmp_path / "modified", clips["moving"])
    (folder / "source.video").write_bytes(b"changed")
    with pytest.raises(VideoError) as error:
        extract(folder, max_side=640)
    assert error.value.code == "VIDEO_CHANGED"


def test_video_api_idempotency_separate_source_and_atomic_limits(tmp_path, clips):
    settings = Settings(data_dir=tmp_path / "data", min_free_bytes=0, pipeline_mode="real")
    with TestClient(create_app(settings)) as client:
        key = "9424597e-2319-4f81-a784-a99e3039c8f9"
        def upload(name="test"):
            return client.post("/scans/video", files={"file": ("../../wrong.mp4", clips["moving"].read_bytes(), "video/mp4")},
                               data={"name": name}, headers={"Idempotency-Key": key})
        first, second = upload(), upload()
        assert first.status_code == second.status_code == 202
        assert first.json()["scanId"] == second.json()["scanId"]
        assert first.json()["source"] == "video" and first.json()["imageCount"] == 0
        assert upload("changed").status_code == 409
        assert len(list((settings.data_dir / "scans").iterdir())) == 1
        assert not list((settings.data_dir / "incoming").iterdir())
        assert client.get(f"/scans/by-request/{key}").json() == first.json()
    with TestClient(create_app(replace(settings, max_video_bytes=4))) as client:
        response = client.post("/scans/video", files={"file": ("big.mp4", b"too big", "video/mp4")})
        assert response.status_code == 413
        assert not list((settings.data_dir / "incoming").iterdir())


@pytest.mark.parametrize("kind", ["invalid", "static"])
def test_worker_rejects_bad_video_before_calling_sfm(tmp_path, clips, kind):
    settings = Settings(data_dir=tmp_path / "data", min_free_bytes=0, pipeline_mode="real")
    with TestClient(create_app(settings)) as client:
        raw = b"invalid codec" if kind == "invalid" else clips["static"].read_bytes()
        response = client.post("/scans/video", files={"file": ("one.mp4", raw, "video/mp4")})
        if kind == "invalid":
            assert response.status_code == 422
            assert not list((settings.data_dir / "scans").iterdir())
            return
        scan_id = response.json()["scanId"]
        def forbidden(*_):
            raise AssertionError("SfM must not run for an unusable video")
        Worker(settings, command_factory=forbidden).run(once=True)
        result = client.get(f"/scans/{scan_id}").json()
        assert result["status"] == "failed" and result["model"] is None
        assert result["error"]["code"] == ("INVALID_VIDEO" if kind == "invalid" else "VIDEO_INSUFFICIENT_VIEWS")
        assert client.get(f"/scans/{scan_id}/model").status_code == 409
        assert not (settings.scan_dir(scan_id) / "pipeline.log").exists()


def test_worker_records_frame_count_then_reports_real_sfm_failure(tmp_path, clips):
    settings = Settings(data_dir=tmp_path / "data", min_free_bytes=0, pipeline_mode="real")
    with TestClient(create_app(settings)) as client:
        scan_id = client.post("/scans/video", files={"file": ("one.mp4", clips["moving"].read_bytes(), "video/mp4")} ).json()["scanId"]
        Worker(settings, command_factory=lambda *_: [sys.executable, "-c", "raise SystemExit(7)"]).run(once=True)
        result = client.get(f"/scans/{scan_id}").json()
        assert result["source"] == "video" and 30 <= result["imageCount"] <= 40
        assert result["status"] == "failed" and result["error"]["code"] == "PIPELINE_FAILED"
        assert result["model"] is None
        assert Store(settings).get(scan_id)["source"] == "video"


def test_video_timeout_is_terminal_and_keeps_original(tmp_path, clips):
    settings = Settings(data_dir=tmp_path / "data", min_free_bytes=0, video_timeout=.01, pipeline_mode="real")
    with TestClient(create_app(settings)) as client:
        scan_id = client.post("/scans/video", files={"file": ("one.mp4", clips["moving"].read_bytes(), "video/mp4")}).json()["scanId"]
        Worker(settings).run(once=True)
        result = client.get(f"/scans/{scan_id}").json()
        assert result["status"] == "failed" and result["error"]["code"] == "PIPELINE_TIMEOUT"
        assert (settings.scan_dir(scan_id) / "source.video").read_bytes() == clips["moving"].read_bytes()
