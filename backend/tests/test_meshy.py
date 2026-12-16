import base64
from dataclasses import replace
from io import BytesIO
import json
import struct
from urllib.error import HTTPError, URLError
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
import pytest

from backend.config import Settings
from backend.main import create_app
from backend.meshy import API_ROOT, MeshyClient
from backend.worker import Worker


TASK = "mock-task-uuid"
ASSET = "https://assets.meshy.ai/test/mock.glb?signature=private-test-value"
AUTH = "test-token-never-transmitted"


def image(color):
    stream = BytesIO()
    Image.new("RGB", (400, 360), color).save(stream, format="PNG")
    return stream.getvalue()


def uploads(count):
    return [("files", (f"{i}.png", image((i * 40, 25, 35)), "image/png")) for i in range(count)]


def model_fixture():
    """A textured triangle for transport tests only."""
    vertices = struct.pack("<15f", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1)
    binary = vertices + image("green")
    doc = {
        "asset": {"version": "2.0"},
        "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
        "textures": [{"source": 0}],
        "images": [{"bufferView": 2, "mimeType": "image/png"}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]},
            {"bufferView": 1, "componentType": 5126, "count": 3, "type": "VEC2"},
        ],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36, "target": 34962},
            {"buffer": 0, "byteOffset": 36, "byteLength": 24, "target": 34962},
            {"buffer": 0, "byteOffset": 60, "byteLength": len(binary) - 60},
        ],
    }
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary)) +
            struct.pack("<I4s", len(text), b"JSON") + text +
            struct.pack("<I4s", len(binary), b"BIN\0") + binary)


class Reply(BytesIO):
    def __init__(self, value, **headers):
        super().__init__(json.dumps(value).encode() if isinstance(value, dict) else value)
        self.headers = headers


def task(status, progress=0, output=None):
    return {"id": TASK, "status": status, "progress": progress, "output": output}


class Provider:
    def __init__(self, *steps):
        self.steps = iter(steps)
        self.requests = []

    def __call__(self, request, *, timeout):
        assert 0 < timeout <= 8
        self.requests.append(request)
        response = next(self.steps)
        if isinstance(response, Exception):
            raise response
        return response

    def client(self, key):
        return MeshyClient(key, opener=self)


@pytest.fixture
def settings(tmp_path):
    # Historical cloud-client tests use fake HTTP only, outside the video-only runtime.
    return Settings(data_dir=tmp_path / "data", min_free_bytes=0, meshy_key=AUTH, meshy_allow_credits=True,
                    pipeline_mode="real", video_only=False)


def create(client, files, key=None):
    return client.post("/scans/meshy", files=files, headers={"Idempotency-Key": str(key or uuid4())})


@pytest.mark.parametrize("count,accepted", [(0, False), (1, True), (4, True), (5, False), (8, False)])
def test_ai_route_photo_limits(settings, count, accepted):
    with TestClient(create_app(settings)) as client:
        response = create(client, uploads(count))
        assert (response.status_code == 202) == accepted
        if accepted:
            assert response.json()["imageCount"] == count
            assert response.json()["source"] == "meshy"


@pytest.mark.parametrize("config", [{"meshy_key": ""}, {"meshy_allow_credits": False}])
def test_paid_provider_disabled_without_key_and_opt_in(settings, config):
    with TestClient(create_app(replace(settings, **config))) as client:
        assert not client.get("/health").json()["capabilities"]["meshy"]
        assert create(client, uploads(1)).json()["detail"]["code"] == "MESHY_DISABLED"
        assert client.get("/health").json()["counts"] == {}


@pytest.mark.parametrize("duplicate", [True, False])
def test_reject_duplicate_or_invalid_content(settings, duplicate):
    files = uploads(1)
    files += files if duplicate else [("files", ("broken.png", b"broken", "image/png"))]
    with TestClient(create_app(settings)) as client:
        assert create(client, files).status_code == 422
    assert not list((settings.data_dir / "incoming").iterdir())


def test_ai_limits_each_file(settings):
    with TestClient(create_app(replace(settings, max_file_bytes=100))) as client:
        assert create(client, uploads(1)).status_code == 413


def test_order_progress_and_local_download(settings):
    glb = model_fixture()
    with TestClient(create_app(settings)) as client:
        key = uuid4()
        files = uploads(4)[::-1]
        scan_id = create(client, files, key).json()["scanId"]
        assert create(client, files, key).json()["scanId"] == scan_id
        assert create(client, files[::-1], key).status_code == 409
        assert client.get(f"/scans/{scan_id}/model").status_code == 409
        provider = Provider(
            Reply(task("PENDING"), **{"Retry-After": "1"}),
            Reply(task("IN_PROGRESS", 46), **{"Retry-After": "1"}),
            Reply(task("SUCCEEDED", 100, {"model_urls": {"glb": ASSET}})),
            Reply(glb, **{"Content-Length": str(len(glb))}),
        )
        def observe(request, *, timeout):
            if len(provider.requests) == 2:
                live = client.get(f"/scans/{scan_id}").json()
                assert live["status"] == "processing" and live["progress"] == 46
                assert worker.store.get(scan_id)["meshy_task_id"] == TASK
            return provider(request, timeout=timeout)

        worker = Worker(settings, meshy_client_factory=lambda key: MeshyClient(key, opener=observe))
        worker.run(once=True)
        result = client.get(f"/scans/by-request/{key}").json()
        assert result["status"] == "completed" and result["progress"] == 100
        assert ASSET not in json.dumps(result) and AUTH not in json.dumps(result)
        posted, polled, _, downloaded = provider.requests
        assert posted.full_url == f"{API_ROOT}/multi-image-to-3d"
        assert polled.full_url == f"{API_ROOT}/tasks/{TASK}"
        assert posted.get_header("Authorization") == f"Bearer {AUTH}"
        payload = json.loads(posted.data)
        assert payload["target_formats"] == ["glb"] and len(payload["image_urls"]) == 4
        colors = []
        for uri in payload["image_urls"]:
            prefix, data = uri.split(",", 1)
            assert prefix == "data:image/jpeg;base64"
            with Image.open(BytesIO(base64.b64decode(data))) as photo:
                colors.append(photo.getpixel((0, 0))[0])
                assert not photo.getexif()
        assert all(abs(actual - expected) <= 3 for actual, expected in zip(colors, [120, 80, 40, 0], strict=True))
        assert downloaded.full_url == ASSET and "Authorization" not in downloaded.headers
        response = client.get(result["model"]["url"])
        assert response.headers["content-type"] == "model/gltf-binary" and response.content == glb


@pytest.mark.parametrize("steps,code", [
    ([Reply(task("FAILED"))], "MESHY_FAILED"),
    ([Reply(task("CANCELED"))], "MESHY_CANCELED"),
    ([Reply(task("SUCCEEDED", output={}))], "MESHY_MISSING_GLB"),
    ([Reply(task("SUCCEEDED", output={"model_urls": {"glb": "https://example.org/a.glb"}}))], "MESHY_OUTPUT_URL"),
    ([Reply(task("SUCCEEDED", output={"model_urls": {"glb": ASSET}})), Reply(b"x" * 100)], "MESHY_INVALID_GLB"),
    ([Reply(task("SUCCEEDED", output={"model_urls": {"glb": ASSET}})),
      Reply(b"x" * 100, **{"Content-Length": "101"})], "MESHY_DOWNLOAD_INCOMPLETE"),
    ([HTTPError(API_ROOT, 401, AUTH, {}, BytesIO())], "MESHY_AUTH"),
    ([HTTPError(API_ROOT, 402, AUTH, {}, BytesIO())], "MESHY_CREDITS"),
    ([URLError(AUTH)], "MESHY_SUBMIT_UNKNOWN"),
])
def test_error_states_do_not_publish(settings, steps, code, caplog):
    with TestClient(create_app(settings)) as client:
        scan_id = create(client, uploads(1)).json()["scanId"]
        provider = Provider(*steps)
        Worker(settings, meshy_client_factory=provider.client).run(once=True)
        result = client.get(f"/scans/{scan_id}").json()
        assert result["status"] == "failed" and result["error"]["code"] == code
        assert AUTH not in json.dumps(result) and AUTH not in caplog.text and ASSET not in caplog.text
        assert len(provider.requests) == len(steps)
        assert client.get(f"/scans/{scan_id}/model").status_code == 409
        assert not list(settings.scan_dir(scan_id).glob("model.glb*"))


def test_timeout_after_create_keeps_task_id(settings):
    with TestClient(create_app(settings)) as client:
        scan_id = create(client, uploads(1)).json()["scanId"]
        provider = Provider(Reply(task("PENDING")))
        worker = Worker(replace(settings, meshy_timeout=0.4), meshy_client_factory=provider.client)
        worker.run(once=True)
        assert worker.store.get(scan_id)["meshy_task_id"] == TASK
        assert client.get(f"/scans/{scan_id}").json()["error"]["code"] == "MESHY_TIMEOUT"
        assert len(provider.requests) == 1


@pytest.mark.parametrize("known", [True, False])
def test_restart_never_creates_second_provider_task(settings, known):
    with TestClient(create_app(settings)) as client:
        scan_id = create(client, uploads(1)).json()["scanId"]
        provider = Provider(Reply(task("CANCELED"))) if known else Provider()
        worker = Worker(settings, meshy_client_factory=provider.client)
        worker.store.claim()
        worker.store.meshy_progress(scan_id, "meshy_submitting", task_id=TASK if known else None)
        worker.run(once=True)
        result = client.get(f"/scans/{scan_id}").json()
        assert result["error"]["code"] == ("MESHY_CANCELED" if known else "MESHY_SUBMIT_UNKNOWN")
        assert all(request.get_method() == "GET" for request in provider.requests)
