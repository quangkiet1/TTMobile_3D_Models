"""Exercise a running API/worker without replacing user images or supplying any mesh."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import time
from uuid import uuid4

import httpx2 as httpx


def wait(client, scan_id):
    started = time.monotonic()
    timeline = []
    while time.monotonic()-started < 180:
        response = client.get(f"/scans/{scan_id}")
        response.raise_for_status()
        row = response.json()
        state = {k:row[k] for k in ("status", "stage", "source", "imageCount")}
        if not timeline or state != timeline[-1]:
            timeline.append(state)
        if row["status"] in ("completed", "failed"):
            return row, timeline
        time.sleep(.5)
    raise TimeoutError("Worker did not finish the diagnostic input")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--static-video", required=True, type=Path,
                        help="Clearly synthetic stationary codec fixture; must be rejected, never reconstructed")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    results = {}
    with httpx.Client(base_url=args.base_url, timeout=90) as client:
        health = client.get("/health").json()
        assert health["workerOnline"] and health["limits"]["maxPhotos"] == 9 and health["capabilities"]["video"]
        results["health"] = health
        paths = sorted(args.images.glob("*.jpg"))
        assert len(paths) == 8
        with ExitStack() as stack:
            files = [("files", (p.name, stack.enter_context(p.open("rb")), "image/jpeg")) for p in paths]
            response = client.post("/scans", files=files, data={"name": "Chẩn đoán đúng 8 ảnh người dùng — chưa đạt"},
                                   headers={"Idempotency-Key": str(uuid4())})
        assert response.status_code == 202, response.text
        row, timeline = wait(client, response.json()["scanId"])
        assert row["status"] == "failed" and row["error"]["code"] == "INSUFFICIENT_OVERLAP", row
        assert client.get(f"/scans/{row['scanId']}/model").status_code == 409
        results["user_8_photos"] = {"result": row, "timeline": timeline, "model_download_status": 409}
        with args.static_video.open("rb") as stream:
            response = client.post("/scans/video", files={"file": ("synthetic_static_codec_fixture.mp4", stream, "video/mp4")},
                                   data={"name": "Test codec đứng yên — phải từ chối"})
        assert response.status_code == 202, response.text
        row, timeline = wait(client, response.json()["scanId"])
        assert row["status"] == "failed" and row["error"]["code"] == "VIDEO_INSUFFICIENT_VIEWS", row
        assert row["source"] == "video" and row["model"] is None
        assert client.get(f"/scans/{row['scanId']}/model").status_code == 409
        results["synthetic_static_video_negative_control"] = {"result": row, "timeline": timeline, "model_download_status": 409}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": True, "report": str(args.output), "user_scan": results['user_8_photos']['result']['scanId'],
                      "video_negative_scan": row['scanId']}, indent=2))


if __name__ == "__main__":
    main()
