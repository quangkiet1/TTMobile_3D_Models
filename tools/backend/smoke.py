"""Exercise a running local API with real photos and a fresh CPU reconstruction.

Start the API first; leave its queue empty and its worker stopped. This check
starts one worker for the submitted public-photo job, then another for a known
featureless-image failure. Never supplies a prebuilt model to the backend.
"""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import httpx2 as httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.photogrammetry.validate_glb import validate


def submit(client, paths, name):
    with ExitStack() as stack:
        files = [("files", (path.name, stack.enter_context(path.open("rb")), "application/octet-stream")) for path in paths]
        started = time.monotonic()
        response = client.post("/scans", files=files, data={"name": name})
        seconds = time.monotonic() - started
    assert response.status_code == 202, response.text
    result = response.json()
    assert result["status"] == "queued", result
    assert client.get(f"/scans/{result['scanId']}/model").status_code == 409
    return result, seconds


def run_worker_and_poll(client, scan_id, log):
    started = time.monotonic()
    timeline = []
    with log.open("wb") as output:
        worker = subprocess.Popen([sys.executable, "-u", "-m", "backend.worker", "--once"], cwd=ROOT,
                                  stdout=output, stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)
        try:
            while True:
                request_start = time.monotonic()
                response = client.get(f"/scans/{scan_id}")
                response.raise_for_status()
                body = response.json()
                current = (body["status"], body["stage"])
                latency = time.monotonic() - request_start
                if not timeline or current != (timeline[-1]["status"], timeline[-1]["stage"]):
                    entry = {"seconds": round(time.monotonic() - started, 3), "status": current[0], "stage": current[1], "poll_seconds": round(latency, 4)}
                    timeline.append(entry)
                    print(entry, flush=True)
                health = client.get("/health")
                assert health.status_code == 200
                if body["status"] in ("completed", "failed"):
                    worker.wait(timeout=15)
                    assert worker.returncode == 0, f"Worker exited {worker.returncode}; see {log}"
                    return body, timeline
                if worker.poll() is not None:
                    raise RuntimeError(f"Worker exited before completing the job; see {log}")
                if time.monotonic() - started > 1200:
                    raise TimeoutError("Smoke check exceeded 20 minutes")
                time.sleep(1)
        finally:
            if worker.poll() is None:
                worker.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM)
                try:
                    worker.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    worker.kill()
                    worker.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    paths = sorted(path for path in args.images.resolve().iterdir() if path.suffix.lower() in (".jpg", ".jpeg", ".png"))
    assert 8 <= len(paths) <= 9, "Manual input is capped at nine. Use the documented nine-photo control folder."
    output = ROOT / "local_data/backend_smoke" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output.mkdir(parents=True)
    hashes = []
    for path in paths:
        with path.open("rb") as stream:
            hashes.append({"name": path.name, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()})
    report = {"startedAt": datetime.now(timezone.utc).isoformat(), "baseUrl": args.base_url,
              "inputCount": len(paths), "inputs": hashes}
    with httpx.Client(base_url=args.base_url, timeout=90, trust_env=False) as client:
        health = client.get("/health").json()
        assert not health["workerOnline"] and not any(health["counts"].get(s, 0) for s in ("queued", "processing")), "Use an empty queue with worker stopped for this isolated check"
        job, elapsed = submit(client, paths, "Public Sceaux Castle — backend smoke")
        report.update({"scanId": job["scanId"], "acceptedStatus": 202, "acceptedSeconds": round(elapsed, 3)})
        (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        completed, timeline = run_worker_and_poll(client, job["scanId"], output / "success-worker.log")
        report["successTimeline"] = timeline
        report["success"] = completed
        assert completed["status"] == "completed", completed
        downloaded = output / "downloaded.glb"
        with client.stream("GET", completed["model"]["url"]) as response:
            response.raise_for_status()
            assert response.headers["content-type"].startswith("model/gltf-binary")
            with downloaded.open("wb") as stream:
                for chunk in response.iter_bytes():
                    stream.write(chunk)
        model = validate(downloaded)
        assert model["sha256"] == completed["model"]["sha256"]
        partial = client.get(completed["model"]["url"], headers={"Range": "bytes=0-63"})
        assert partial.status_code == 206 and len(partial.content) == 64
        report["downloadValidation"] = model
        report["rangeDownload"] = 206
        missing = client.get("/scans/00000000-0000-0000-0000-000000000000")
        assert missing.status_code == 404
        report["unknownScan"] = 404
        # Generated featureless images are only a negative fixture, never success evidence.
        failures = output / "featureless_negative_fixture"
        failures.mkdir()
        for index in range(8):
            Image.new("RGB", (640, 480), (index * 25, 50, 80)).save(failures / f"{index}.png")
        failed_job, _ = submit(client, sorted(failures.glob("*.png")), "Negative test: no visual features")
        failed, failed_timeline = run_worker_and_poll(client, failed_job["scanId"], output / "failure-worker.log")
        assert failed["status"] == "failed" and failed["error"]
        assert client.get(f"/scans/{failed_job['scanId']}/model").status_code == 409
        report["negativeFixture"] = {"scan": failed, "timeline": failed_timeline, "note": "Generated flat images test failure reporting only"}
        report["finishedAt"] = datetime.now(timezone.utc).isoformat()
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"VERIFIED — report: {output / 'report.json'}", flush=True)


if __name__ == "__main__":
    main()
