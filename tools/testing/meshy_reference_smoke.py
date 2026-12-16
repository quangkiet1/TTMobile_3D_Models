"""Exercise API → worker → GLB download with a public control and mocked Meshy HTTPS."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.tests.test_meshy import ASSET, AUTH, Provider, Reply, create, task
from backend.worker import Worker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Existing public control GLB")
    parser.add_argument("--images", type=Path, nargs="+", required=True, help="Public control photos in explicit order")
    parser.add_argument("--output", type=Path, required=True, help="New folder under local_data")
    args = parser.parse_args()
    if not 1 <= len(args.images) <= 4:
        parser.error("Use one to four public photos")
    args.output.resolve().relative_to(Path("local_data").resolve())
    args.output.mkdir(parents=True, exist_ok=False)
    public_glb = args.model.read_bytes()
    files = [("files", (path.name, path.read_bytes(), "image/jpeg")) for path in args.images]
    upstream = Provider(
        Reply(task("PENDING"), **{"Retry-After": "1"}),
        Reply(task("SUCCEEDED", progress=100, output={"model_urls": {"glb": ASSET}})),
        Reply(public_glb, **{"Content-Length": str(len(public_glb))}),
    )
    with TemporaryDirectory(prefix="object3d_meshy_mock_") as root:
        settings = Settings(data_dir=Path(root), min_free_bytes=0, meshy_key=AUTH, meshy_allow_credits=True)
        with TestClient(create_app(settings)) as api:
            response = create(api, files)
            response.raise_for_status()
            scan_id = response.json()["scanId"]
            Worker(settings, meshy_client_factory=upstream.client).run(once=True)
            result = api.get(f"/scans/{scan_id}").json()
            if result["status"] != "completed":
                raise RuntimeError(result["error"])
            local = api.get(result["model"]["url"])
            local.raise_for_status()
            assert local.content == public_glb
            (args.output / "mock-public-control.glb").write_bytes(local.content)
            digest = hashlib.sha256(local.content).hexdigest()
            assert digest == result["model"]["sha256"]
            evidence = {
                "mockProvider": True, "isPublicControl": True, "paidRequests": 0,
                "inputFilesInOrder": [path.name for path in args.images],
                "outputBytes": len(local.content), "sha256": digest,
                "triangles": result["model"]["triangles"], "httpStatus": local.status_code,
                "matchesOriginalControl": True,
            }
            (args.output / "result.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
            print(json.dumps(evidence))


if __name__ == "__main__":
    main()
