from dataclasses import replace
from io import BytesIO
import sys
import sqlite3
import json
from threading import Thread
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
import psutil
import pytest

from backend.config import Settings
from backend.main import create_app
from backend.processes import WorkerLock
from backend.store import Store
from backend.worker import Worker


def image_bytes(index=0, *, size=(640, 480), kind="PNG"):
    stream = BytesIO()
    Image.new("RGB", size, (index * 23 % 255, index * 31 % 255, 127)).save(stream, format=kind)
    return stream.getvalue()


def photos(count=8):
    return [("files", (f"{index}.png", image_bytes(index), "image/png")) for index in range(count)]


@pytest.fixture
def settings(tmp_path):
    # Explicit legacy profile: these regressions exercise the historical photo API.
    return Settings(data_dir=tmp_path / "data", min_free_bytes=0, pipeline_mode="real", video_only=False)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


def test_real_upload_is_durable_uses_owned_names_and_preserves_original_bytes(client, settings):
    files = photos()
    files[0] = ("files", ("../../outside.png", image_bytes(), "application/octet-stream"))
    result = client.post("/scans", files=files, data={"name": "Bộ ảnh thử"})
    assert result.status_code == 202, result.text
    body = result.json()
    assert body["status"] == "queued" and body["imageCount"] == 8
    assert body["model"] is None and body["error"] is None
    folder = settings.scan_dir(body["scanId"])
    assert (folder / "images/0001.png").read_bytes() == image_bytes()
    assert not (settings.data_dir / "outside.png").exists()
    assert client.get(f"/scans/{body['scanId']}/model").status_code == 409
    with TestClient(create_app(settings)) as restarted:
        assert restarted.get(f"/scans/{body['scanId']}").json() == body
        assert restarted.get("/health").json()["workerOnline"] is False


@pytest.mark.parametrize("bad", [b"", b"not an image", b"\xff\xd8\xffbroken", image_bytes(size=(100, 100)), image_bytes(kind="GIF")])
def test_invalid_batch_is_rejected_atomically(client, settings, bad):
    files = photos()
    files[-1] = ("files", ("invalid.jpg", bad, "image/jpeg"))
    result = client.post("/scans", files=files)
    assert result.status_code == 422, result.text
    assert not list((settings.data_dir / "scans").iterdir())
    assert not list((settings.data_dir / "incoming").iterdir())
    assert Store(settings).health()["counts"] == {}


@pytest.mark.parametrize("count", [0, 1, 7, 10])
def test_photo_count_limits(client, count):
    result = client.post("/scans", files=photos(count))
    assert result.status_code == 422


def test_large_multipart_is_stopped_by_parser(client):
    assert client.post("/scans", files=photos(151)).status_code == 400


def test_ninth_photo_allowed_tenth_rejected_even_if_source_claims_video(client):
    assert client.post("/scans", files=photos(9)).status_code == 202
    response = client.post("/scans", files=photos(10), data={"source": "video"})
    assert response.status_code in (400, 422)
    assert client.get("/health").json()["limits"]["maxPhotos"] == 9


def test_duplicate_rejected_and_queue_capacity_returns_retry_after(client, settings):
    duplicate = photos()
    duplicate[-1] = duplicate[0]
    assert client.post("/scans", files=duplicate).status_code == 422
    for _ in range(settings.max_pending):
        assert client.post("/scans", files=photos()).status_code == 202
    result = client.post("/scans", files=photos())
    assert result.status_code == 503 and result.headers["retry-after"] == "30"
    assert len(list((settings.data_dir / "scans").iterdir())) == settings.max_pending
    assert not list((settings.data_dir / "incoming").iterdir())


@pytest.mark.parametrize("limit", ["max_file_bytes", "max_batch_bytes"])
def test_byte_limits(settings, limit):
    limited = replace(settings, **{limit: 100})
    with TestClient(create_app(limited)) as client:
        assert client.post("/scans", files=photos()).status_code == 413


def test_chunked_multipart_is_limited_before_publishing(settings):
    limited = replace(settings, max_batch_bytes=100)
    boundary = "backend-test"
    chunks = [f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="large.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode(),
              b"x" * (3 * 1024**2), f"\r\n--{boundary}--\r\n".encode()]
    with TestClient(create_app(limited)) as client:
        response = client.post("/scans", content=iter(chunks), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        assert response.status_code == 413, response.text
        assert not list((settings.data_dir / "scans").iterdir())


def test_low_disk_is_507(settings):
    with TestClient(create_app(replace(settings, min_free_bytes=2**70))) as client:
        assert client.post("/scans", files=photos()).status_code == 507


def test_database_failure_is_actionable_and_cleans_allocated_upload(client, settings, monkeypatch):
    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("test fixture: database full")
    monkeypatch.setattr(Store, "enqueue", unavailable)
    response = client.post("/scans", files=photos())
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "QUEUE_UNAVAILABLE"
    assert not list((settings.data_dir / "scans").iterdir())


def test_idempotency_recovers_accepted_request_without_duplicate_job(client, settings):
    key = str(uuid4())
    headers = {"Idempotency-Key": key}
    assert client.get(f"/scans/by-request/{key}").status_code == 404
    first = client.post("/scans", files=photos(), headers=headers)
    second = client.post("/scans", files=photos(), headers=headers)
    assert first.status_code == second.status_code == 202
    assert first.json()["scanId"] == second.json()["scanId"]
    assert client.get(f"/scans/by-request/{key}").json() == first.json()
    assert len(list((settings.data_dir / "scans").iterdir())) == 1
    conflict = client.post("/scans", files=photos(), data={"name": "Changed"}, headers=headers)
    assert conflict.status_code == 409
    assert len(list((settings.data_dir / "scans").iterdir())) == 1


def test_unknown_and_malformed_identifiers(client):
    assert client.get(f"/scans/{uuid4()}").status_code == 404
    assert client.get("/scans/not-a-uuid").status_code == 422
    assert client.get("/scans/%2E%2E/model").status_code in (404, 422)


def test_claim_is_atomic_and_only_one_processing(settings):
    store = Store(settings)
    for _ in range(3):
        store.enqueue(str(uuid4()), "test", 8)
    results = []
    threads = [Thread(target=lambda: results.append(Store(settings).claim())) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sum(item is not None for item in results) == 1
    assert store.health()["counts"] == {"queued": 2, "processing": 1}


def test_worker_lock_and_interrupted_recovery_preserve_queued_data(client, settings):
    scan_id = client.post("/scans", files=photos()).json()["scanId"]
    worker = Worker(settings)
    row = worker.store.claim()
    assert row["id"] == scan_id
    # A recycled PID with a different creation time must never be killed.
    worker.store.progress(scan_id, "test", [{"pid": psutil.Process().pid, "created": 0}])
    with WorkerLock(settings.data_dir / "worker.lock"):
        with pytest.raises(RuntimeError, match="Another worker"):
            with WorkerLock(settings.data_dir / "worker.lock"):
                pass
    worker.recover()
    result = client.get(f"/scans/{scan_id}").json()
    assert result["status"] == "failed" and result["error"]["code"] == "WORKER_INTERRUPTED"
    assert len(list((settings.scan_dir(scan_id) / "images").iterdir())) == 8


@pytest.mark.parametrize("mode,code", [("failure", "PIPELINE_FAILED"), ("invalid_model", "INVALID_MODEL"), ("timeout", "PIPELINE_TIMEOUT")])
def test_actual_child_process_failures_are_persisted(client, settings, mode, code):
    scan_id = client.post("/scans", files=photos()).json()["scanId"]
    if mode == "failure":
        script = "raise SystemExit(7)"
    elif mode == "timeout":
        script = "import time; time.sleep(60)"
    else:
        folder = settings.scan_dir(scan_id) / "work"
        script = f"from pathlib import Path; p=Path({str(folder)!r}); p.mkdir(); (p/'report.json').write_text('{{\"status\":\"completed\"}}'); (p/'model.glb').write_bytes(b'invalid')"
    worker = Worker(replace(settings, pipeline_timeout=0.6), command_factory=lambda *_: [sys.executable, "-c", script])
    worker.run(once=True)
    result = client.get(f"/scans/{scan_id}").json()
    assert result["status"] == "failed", result
    assert result["error"]["code"] == code
    assert result["finishedAt"] and result["model"] is None
    assert client.get(f"/scans/{scan_id}/model").status_code == 409


@pytest.mark.parametrize('reason,code', [
    ('No good initial image pair found. Failed to create any sparse model', 'INSUFFICIENT_OVERLAP'),
    ('Only 3/8 cameras registered; require 7.', 'INSUFFICIENT_OVERLAP'),
    ('01_features failed: native executable crashed', 'PIPELINE_FAILED'),
])
def test_reconstruction_diagnosis_preserves_failure_without_publishing_model(client, settings, reason, code):
    scan_id = client.post('/scans', files=photos()).json()['scanId']
    report_path = settings.scan_dir(scan_id) / 'work/report.json'
    document = json.dumps({'status': 'failed', 'error': reason})
    script = (f'from pathlib import Path; p=Path({str(report_path)!r}); '
              f'p.parent.mkdir(); p.write_text({document!r}, encoding="utf-8"); raise SystemExit(1)')
    worker = Worker(settings, command_factory=lambda *_: [sys.executable, '-c', script])
    worker.run(once=True)
    result = client.get(f'/scans/{scan_id}').json()
    assert result['status'] == 'failed'
    assert result['error']['code'] == code
    assert result['model'] is None
    assert client.get(f'/scans/{scan_id}/model').status_code == 409
    assert len(list((settings.scan_dir(scan_id) / 'images').iterdir())) == 8


def test_legacy_sparse_failure_is_explained_on_read_without_rewriting_database(client, settings):
    request_id = str(uuid4())
    scan_id = client.post('/scans', files=photos(), headers={'Idempotency-Key': request_id}).json()['scanId']
    store = Store(settings)
    store.claim()
    store.finish(scan_id, code='PIPELINE_FAILED', message='Old generic message')
    original = store.get(scan_id)
    report = settings.scan_dir(scan_id) / 'work/report.json'
    report.parent.mkdir()
    report.write_text(json.dumps({'error': 'No good initial image pair found'}))
    for url in (f'/scans/{scan_id}', f'/scans/by-request/{request_id}'):
        result = client.get(url).json()
        assert result['error']['code'] == 'INSUFFICIENT_OVERLAP'
        assert result['model'] is None
    assert store.get(scan_id) == original
    report.write_text('corrupt report')
    assert client.get(f'/scans/{scan_id}').json()['error']['message'] == 'Old generic message'


def test_timeout_kills_native_descendants(client, settings):
    scan_id = client.post("/scans", files=photos()).json()["scanId"]
    pid_file = settings.scan_dir(scan_id) / "child.pid"
    script = ("import subprocess,sys,time; from pathlib import Path; "
              "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
              f"Path({str(pid_file)!r}).write_text(str(child.pid)); time.sleep(60)")
    worker = Worker(replace(settings, pipeline_timeout=1.5), command_factory=lambda *_: [sys.executable, "-c", script])
    worker.run(once=True)
    assert pid_file.exists()
    pid = int(pid_file.read_text())
    assert not psutil.pid_exists(pid)
    assert client.get(f"/scans/{scan_id}").json()["error"]["code"] == "PIPELINE_TIMEOUT"


def test_completed_missing_or_changed_model_returns_410(client, settings):
    scan_id = client.post("/scans", files=photos()).json()["scanId"]
    store = Store(settings)
    store.claim()
    store.finish(scan_id, model={"bytes": 10, "sha256": "test"})
    assert client.get(f"/scans/{scan_id}/model").status_code == 410
    (settings.scan_dir(scan_id) / "model.glb").write_bytes(b"changed")
    assert client.get(f"/scans/{scan_id}/model").status_code == 410
