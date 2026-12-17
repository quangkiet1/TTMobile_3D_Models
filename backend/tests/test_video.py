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
    assert any(not p["selected"] for p in report["candidates"])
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


def test_default_frame_budget_report_command_no_upscale_and_no_reconstruction(tmp_path, clips):
    folder = prepare(tmp_path / "scan", clips["moving"])
    report = extract(folder, max_side=1600)
    assert 30 <= report["selectedCount"] <= 40
    assert report["frameDimensions"] == [640, 480]  # never upscale a small source
    assert report["outputKind"] == "selected_frames" and report["stage"] == "frames_ready"
    assert report["reconstructionStatus"] == "not_run"
    assert report["cameraRegistrationVerified"] is report["fullOrbitVerified"] is False
    assert report["peakTreeRssMiB"] <= 1024
    saved = json.loads((folder / "ffmpeg_command.json").read_text())
    assert saved["argv"] == report["ffmpegCommand"] and saved["shell"] is False
    command = saved["argv"]
    assert "-protocol_whitelist" in command and "file,pipe" in command
    assert command[command.index("-threads") + 1] == "2"
    assert command[command.index("-frames:v") + 1] == "241"
    assert report["ffmpegExitCode"] == 0 and (folder / "ffmpeg.log").is_file()
    times = [p["sampleTimeSeconds"] for p in report["selected"]]
    assert times == sorted(set(times))
    assert times[-1] - times[0] >= report["metadata"]["durationSeconds"] * .6
    assert len({p["timeBin"] for p in report["candidates"] if p["selected"]}) == report["selectedCount"]
    assert not (folder / "images_tmp").exists() and not list(folder.rglob("*.glb"))
    before = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
    with pytest.raises(VideoError) as error:
        extract(folder)
    assert error.value.code == "VIDEO_OUTPUT_EXISTS"
    assert before == {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


@pytest.mark.parametrize("kwargs", [{"maximum": 81}, {"max_side": 1602}, {"maximum": 20, "minimum": 30}])
def test_selector_rejects_hard_caps_before_decoding(tmp_path, clips, kwargs):
    folder = prepare(tmp_path / "scan", clips["moving"])
    with pytest.raises((VideoError, ValueError)):
        extract(folder, **kwargs)
    assert not (folder / "video_candidates").exists()
    assert not (folder / "images").exists()


@pytest.mark.parametrize("kind,code", [("short", "VIDEO_TOO_SHORT"), ("blurred", "VIDEO_QUALITY"), ("invalid", "INVALID_VIDEO")])
def test_bad_clip_has_terminal_report_and_keeps_original(tmp_path, kind, code):
    path = tmp_path / "clip.mp4"
    if kind == "invalid":
        path.write_bytes(b"not a video")
    else:
        writer = imageio_ffmpeg.write_frames(str(path), (640, 480), fps=6, codec="libx264",
            ffmpeg_log_level="error", output_params=["-threads", "2"])
        writer.send(None)
        try:
            for _ in range(12 if kind == "short" else 42):
                writer.send(np.full((480, 640, 3), 100, np.uint8))
        finally:
            writer.close()
    folder = prepare(tmp_path / "scan", path)
    manifest_before = (folder / "inputs.json").read_bytes()
    with pytest.raises(VideoError) as error:
        extract(folder)
    assert error.value.code == code
    report = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "failed" and report["error"]["code"] == code
    assert report["selectedCount"] == 0 and report["reconstructionStatus"] == "not_run"
    assert not (folder / "images").exists()
    assert (folder / "source.video").read_bytes() == path.read_bytes()
    assert (folder / "inputs.json").read_bytes() == manifest_before
    if kind == "blurred":
        assert report["rejectionReasons"]["blurred"] > 0


def test_timeout_kills_decoder_and_retains_safe_report(tmp_path, clips, monkeypatch):
    import backend.video as video
    import subprocess
    import psutil
    folder = prepare(tmp_path / "scan", clips["moving"])
    monkeypatch.setattr(video, "inspect_video", lambda *_: {"durationSeconds": 10})
    popen = subprocess.Popen
    spawned = []
    def slow_decoder(*_, **kwargs):
        process = popen([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)
        spawned.append(process)
        return process
    monkeypatch.setattr(video.subprocess, "Popen", slow_decoder)
    with pytest.raises(VideoError) as error:
        extract(folder, settings=Settings(video_timeout=.5))
    assert error.value.code == "VIDEO_TIMEOUT"
    assert spawned and all(not psutil.pid_exists(p.pid) for p in spawned)
    report = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
    assert report["error"]["code"] == "VIDEO_TIMEOUT"
    assert not (folder / "images").exists()


def test_memory_guard_stops_before_native_work(tmp_path, clips, monkeypatch):
    import backend.video as video
    from types import SimpleNamespace
    class LargeProcess:
        def children(self, **_):
            return []
        def memory_info(self):
            return SimpleNamespace(rss=129 * 1024**2)
    monkeypatch.setattr(video.psutil, "Process", LargeProcess)
    folder = prepare(tmp_path / "scan", clips["moving"])
    with pytest.raises(VideoError) as error:
        extract(folder, settings=Settings(video_memory_mib=128))
    assert error.value.code == "VIDEO_MEMORY_LIMIT"
    report = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
    assert report["peakTreeRssMiB"] == 129
    assert not (folder / "video_candidates").exists()


def test_temporal_graph_bypasses_greedy_dead_end_and_reports_overlap(monkeypatch):
    import backend.video as video
    # b is sharper than c in the same bin but cannot connect to any later view.
    frames = [{"file": name, "sampleTimeSeconds": t, "sharpness": sharp, "keypoints": 100,
               "meanBrightness": 100, "clippedFraction": 0} for name, t, sharp in
              [("a", 0, 20), ("b", .5, 100), ("c", .7, 20), ("d", 1., 20), ("e", 1.5, 20)]]
    def matches(a, b):
        ok = (a["file"], b["file"]) in {("a", "b"), ("a", "c"), ("c", "d"), ("d", "e")}
        return {"inliers": 20 if ok else 0, "motionPixels": 10, "spread": .2}
    monkeypatch.setattr(video, "correspondence", matches)
    selected, _ = video.choose(frames, 2, maximum=4, minimum=4)
    assert [p["file"] for p in selected] == ["a", "c", "d", "e"]
    assert any(not edge["accepted"] for p in frames for edge in p.get("incomingMatches", []))


def test_repeat_of_an_older_view_is_removed_before_counting(monkeypatch):
    import backend.video as video
    frames = [{"file": str(i), "sampleTimeSeconds": i * .5, "sharpness": 20,
               "keypoints": 100, "meanBrightness": 100, "clippedFraction": 0,
               "_thumbnail": np.full((64, 64), value, np.uint8)} for i, value in enumerate([20, 100, 20, 100])]
    monkeypatch.setattr(video, "correspondence", lambda *_: {"inliers": 20, "motionPixels": 10, "spread": .2})
    with pytest.raises(VideoError) as error:
        video.choose(frames, 2, maximum=4, minimum=4)
    assert error.value.code == "VIDEO_INSUFFICIENT_VIEWS"
    assert frames[2]["reason"] == frames[3]["reason"] == "near_duplicate_frame"
    assert frames[2]["duplicateOf"] == "0" and frames[3]["duplicateOf"] == "1"


def test_frame_configuration_is_snapshotted_per_job(tmp_path):
    from uuid import uuid4
    settings = Settings(data_dir=tmp_path, max_video_frames=50, min_video_frames=35, video_sample_fps=5)
    store = Store(settings)
    scan_id = str(uuid4())
    store.enqueue(scan_id, "fixture", 0, source="video")
    config = json.loads(store.get(scan_id)["configuration"])
    assert config["video"]["max_video_frames"] == 50
    assert config["video"]["min_video_frames"] == 35
    assert config["video"]["video_sample_fps"] == 5


def test_missing_overlap_never_produces_final_images(monkeypatch):
    import backend.video as video
    frames = [{"file": str(i), "sampleTimeSeconds": i, "sharpness": 20,
               "keypoints": 100, "meanBrightness": 100, "clippedFraction": 0} for i in range(5)]
    monkeypatch.setattr(video, "correspondence", lambda *_: {"inliers": 4, "motionPixels": 10, "spread": .2})
    with pytest.raises(VideoError) as error:
        video.choose(frames, 5, maximum=5, minimum=4)
    assert error.value.code == "VIDEO_INSUFFICIENT_VIEWS"
    assert sum(p["selected"] for p in frames) == 1
    assert frames[-1]["reason"] == "insufficient_correspondence"


def test_decoder_error_exit_is_terminal(tmp_path, clips, monkeypatch):
    import backend.video as video
    import subprocess
    folder = prepare(tmp_path / "scan", clips["moving"])
    monkeypatch.setattr(video, "inspect_video", lambda *_: {"durationSeconds": 10})
    popen = subprocess.Popen
    monkeypatch.setattr(video.subprocess, "Popen", lambda *_, **kw: popen(
        [sys.executable, "-c", "raise SystemExit(7)"], **kw))
    with pytest.raises(VideoError) as error:
        extract(folder)
    assert error.value.code == "INVALID_VIDEO"
    report = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "failed" and report["ffmpegExitCode"] == 7
    assert not (folder / "images").exists()


def test_env_video_limits_are_loaded_in_one_place(monkeypatch):
    values = {"SCAN_MAX_VIDEO_FRAMES": "80", "SCAN_MIN_VIDEO_FRAMES": "35", "SCAN_VIDEO_SAMPLE_FPS": "6",
              "SCAN_MIN_VIDEO_SECONDS": "7", "SCAN_VIDEO_TIMEOUT_SECONDS": "90", "SCAN_VIDEO_MEMORY_MIB": "768",
              "SCAN_MAX_SIDE": "1600", "SCAN_THREADS": "2"}
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = Settings.from_env()
    assert settings.max_video_frames == 80 and settings.min_video_frames == 35
    assert settings.video_sample_fps == 6 and settings.min_video_seconds == 7
    assert settings.video_timeout == 90 and settings.video_memory_mib == 768
    assert settings.max_side == 1600 and settings.threads == 2
    monkeypatch.setenv("SCAN_MAX_VIDEO_FRAMES", "81")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_quality_timeline_defers_correspondence_to_native_sfm(monkeypatch):
    import backend.video as video
    frames=[{'file':str(i),'sampleTimeSeconds':i,'sharpness':20,'keypoints':100,
             'meanBrightness':100,'clippedFraction':0} for i in range(6)]
    monkeypatch.setattr(video,'correspondence',lambda *_:{'inliers':0,'spread':0,'motionPixels':0})
    with pytest.raises(VideoError):video.choose(frames,6,maximum=6,minimum=4)
    frames[0]['previousFrameMatch']={'inliers':999}
    selected,_=video.choose_timeline(frames,6,maximum=6,minimum=4)
    assert len(selected)==6 and [f['sampleTimeSeconds'] for f in selected]==list(range(6))
    assert all('previousFrameMatch' not in f and 'incomingMatches' not in f for f in selected)


def test_quality_timeline_codec_report_is_explicit_and_static_is_rejected(tmp_path,clips):
    settings=Settings(video_selection='quality_timeline',max_side=640)
    folder=prepare(tmp_path/'moving_timeline',clips['moving'])
    report=extract(folder,settings=settings)
    assert report['selectionMode']=='quality_timeline' and report['selectedCount']==40
    assert report['cameraRegistrationVerified'] is False
    assert 'Native SfM registration is mandatory' in report['warning']
    static=prepare(tmp_path/'static_timeline',clips['static'])
    with pytest.raises(VideoError) as error:extract(static,settings=settings)
    assert error.value.code=='VIDEO_INSUFFICIENT_VIEWS' and not (static/'images').exists()


def test_report_writer_retries_transient_windows_reader_lock(tmp_path,monkeypatch):
    import backend.video as video
    from pathlib import Path
    path=tmp_path/'video_report.json';path.write_text('{"status":"processing"}')
    replace=Path.replace;attempts=[]
    def locked(self,target):
        attempts.append(1)
        if len(attempts)<3:
            assert json.loads(path.read_text())['status']=='processing'
            raise PermissionError('simulated Windows reader sharing lock')
        return replace(self,target)
    monkeypatch.setattr(Path,'replace',locked)
    monkeypatch.setattr(video.time,'sleep',lambda _:None)
    video.save(path,{'status':'failed','error':{'code':'VIDEO_INSUFFICIENT_VIEWS'}})
    assert len(attempts)==3 and json.loads(path.read_text())['error']['code']=='VIDEO_INSUFFICIENT_VIEWS'


def test_report_writer_does_not_loop_forever_or_destroy_last_report(tmp_path,monkeypatch):
    import backend.video as video
    from pathlib import Path
    path=tmp_path/'video_report.json';path.write_text('{"status":"processing"}')
    def denied(*_):raise PermissionError('permanent storage failure')
    monkeypatch.setattr(Path,'replace',denied);monkeypatch.setattr(video.time,'sleep',lambda _:None)
    with pytest.raises(PermissionError):video.save(path,{'status':'failed'})
    assert json.loads(path.read_text())['status']=='processing'


def test_worker_reports_report_storage_error_instead_of_invalid_video(tmp_path,clips,monkeypatch):
    import subprocess
    from pathlib import Path
    import backend.worker as worker_module
    settings=Settings(data_dir=tmp_path/'data',min_free_bytes=0,pipeline_mode='real')
    with TestClient(create_app(settings)) as client:
        scan_id=client.post('/scans/video',files={'file':('clip.mp4',clips['moving'].read_bytes(),'video/mp4')}).json()['scanId']
        popen=subprocess.Popen
        def storage_failure(command,**kwargs):
            if 'backend.video' in command:
                folder=Path(command[command.index('--folder')+1])
                (folder/'video_report.json').write_text('{"status":"processing"}')
                command=[sys.executable,'-c','raise SystemExit(74)']
            return popen(command,**kwargs)
        monkeypatch.setattr(worker_module.subprocess,'Popen',storage_failure)
        Worker(settings).run(once=True)
        result=client.get(f'/scans/{scan_id}').json()
        assert result['status']=='failed' and result['error']['code']=='VIDEO_STORAGE_ERROR'
        assert result['model'] is None and not (settings.scan_dir(scan_id)/'pipeline.log').exists()
        assert (settings.scan_dir(scan_id)/'source.video').read_bytes()==clips['moving'].read_bytes()
