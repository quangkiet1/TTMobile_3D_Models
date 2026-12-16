"""Run an isolated Meshy mock through USB, then restore the original installed APK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tarfile
from threading import Thread
import time
from uuid import uuid4

from PIL import Image, ImageOps
import uvicorn

from backend.config import Settings
from backend.main import create_app
from backend.tests.test_meshy import ASSET, AUTH, Provider, Reply, task
from backend.worker import Worker
from tools.testing.stage1_device_check import PACKAGE, digest, installed_apk_sha256

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", type=Path, required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--flutter-sdk", type=Path, required=True)
    parser.add_argument("--restore-apk", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--images", type=Path, nargs=4, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.relative_to(ROOT / "local_data")
    output.mkdir(parents=True, exist_ok=False)
    prefix = [str(args.adb.resolve()), "-s", args.device]

    def adb(*parts, timeout=25):
        return subprocess.check_output([*prefix, *parts], timeout=timeout)

    before_apk = installed_apk_sha256(prefix)
    if digest(args.restore_apk) != before_apk:
        raise RuntimeError("The restore APK must exactly match the device's installed APK")
    backup = output / "app_flutter-before.tar"
    with backup.open("wb") as stream:
        subprocess.run([*prefix, "exec-out", "run-as", PACKAGE, "tar", "-cf", "-", "app_flutter"],
                       stdout=stream, timeout=80, check=True)
    with tarfile.open(backup) as archive:
        preserved = {
            member.name: hashlib.file_digest(archive.extractfile(member), "sha256").hexdigest()
            for member in archive
            if member.isfile() and member.name.startswith(("app_flutter/photo_draft/", "app_flutter/scan_transfer/history/"))
        }
    if not any(name.startswith("app_flutter/photo_draft/photos/") for name in preserved):
        raise RuntimeError("Existing device photos were not found in the backup")

    token = uuid4().hex[:12]
    remote = f"app_flutter/cmp177_meshy_mock_{token}"
    fixture = output / "fixture"
    fixture.mkdir()
    photo_hashes = {}
    for index, path in enumerate(args.images, 1):
        name = f"photo_mock_{index:02d}.jpg"
        with Image.open(path) as image:
            ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (640, 480)).save(fixture / name, quality=90)
        photo_hashes[name] = digest(fixture / name)
    control = args.model.read_bytes()
    expected = hashlib.sha256(control).hexdigest()
    (fixture / "fixture.json").write_text(json.dumps({"sha256": expected}), encoding="utf-8")
    provider = Provider(
        Reply(task("PENDING"), **{"Retry-After": "2"}),
        Reply(task("IN_PROGRESS", progress=58), **{"Retry-After": "2"}),
        Reply(task("SUCCEEDED", progress=100, output={"model_urls": {"glb": ASSET}})),
        Reply(control, **{"Content-Length": str(len(control))}),
    )
    settings = Settings(data_dir=output / "mock-backend", min_free_bytes=0,
                        meshy_key=AUTH, meshy_allow_credits=True)
    worker = Worker(settings, meshy_client_factory=provider.client)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(settings), log_level="warning", access_log=False))
    api_thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    worker_thread = Thread(target=worker.run, daemon=True)
    reverse_created = False
    install_attempted = False
    staged = False
    result = None
    state = {}
    temporary_names = []
    try:
        socket_name = f"tcp:{port}"
        if socket_name in adb("reverse", "--list").decode().split():
            raise RuntimeError("Test USB port already mapped")
        adb("reverse", socket_name, socket_name)
        reverse_created = True
        adb("shell", "run-as", PACKAGE, "mkdir", "-p", f"{remote}/photos")
        staged = True
        for path in fixture.iterdir():
            temporary = f"/data/local/tmp/meshymock_{token}_{path.name}"
            temporary_names.append(temporary)
            adb("push", str(path), temporary)
            target = f"{remote}/{path.name}" if path.suffix == ".json" else f"{remote}/photos/{path.name}"
            adb("shell", "run-as", PACKAGE, "cp", temporary, target)

        # Building never installs. ADB's install-r has no uninstall fallback.
        dart = args.flutter_sdk / "bin/cache/dart-sdk/bin/dart.exe"
        snapshot = args.flutter_sdk / "bin/cache/flutter_tools.snapshot"
        env = {**os.environ, "FLUTTER_WINDOWS": "false", "FLUTTER_LINUX": "false"}
        apk = ROOT / "build/app/outputs/flutter-apk/app-debug.apk"
        artifact_backup = output / "workspace-apk-before.apk"
        if apk.is_file():
            shutil.copyfile(apk, artifact_backup)
        try:
            with (output / "build.log").open("wb") as log:
                subprocess.run([str(dart), str(snapshot), "build", "apk", "--debug", "--no-pub",
                                "--target-platform", "android-arm64", "--target", "tools/testing/meshy_android_probe.dart",
                                f"--dart-define=MESHY_TEST_USB_PORT={port}", f"--dart-define=MESHY_TEST_RUN={token}"],
                               cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=480, check=True)
            test_apk = output / "app-mock-probe.apk"
            shutil.copyfile(apk, test_apk)
        finally:
            if artifact_backup.is_file():
                shutil.copyfile(artifact_backup, apk)

        api_thread.start()
        worker_thread.start()
        deadline = time.monotonic() + 20
        while not (server.started and worker.store.health()["workerOnline"]):
            if time.monotonic() > deadline:
                raise TimeoutError("Isolated mock API or worker failed startup")
            time.sleep(0.2)
        install_attempted = True
        adb("install", "-r", str(test_apk), timeout=150)
        adb("shell", "am", "start", "-W", "-n", f"{PACKAGE}/.MainActivity")
        deadline = time.monotonic() + 125
        while time.monotonic() < deadline:
            response = subprocess.run([*prefix, "exec-out", "run-as", PACKAGE, "cat", f"{remote}/result.json"],
                                      capture_output=True, timeout=12)
            if response.returncode == 0 and response.stdout.strip():
                try:
                    result = json.loads(response.stdout)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    # adb exec-out can succeed even when remote cat has no file yet.
                    pass
                else:
                    break
            time.sleep(1)
        if result is None or not result.get("passed"):
            raise RuntimeError(f"Device mock did not pass: {result}")
        scan = worker.store.get(result["scanId"])
        manifest = json.loads((settings.scan_dir(scan["id"]) / "inputs.json").read_text(encoding="utf-8"))
        assert [photo["sha256"] for photo in manifest["images"]] == [photo_hashes[name] for name in result["selectedOrder"]]
        assert scan["status"] == "completed" and scan["model"] and result["modelSha256"] == expected
        assert len(provider.requests) == 4
        state = {**result, "apiOrderMatchesDevice": True, "paidRequests": 0}
    finally:
        worker.stop.set()
        server.should_exit = True
        if worker_thread.ident is not None:
            worker_thread.join(timeout=10)
        if api_thread.ident is not None:
            api_thread.join(timeout=10)
        listener.close()
        if install_attempted:
            adb("install", "-r", str(args.restore_apk), timeout=150)
        state["apkRestored"] = installed_apk_sha256(prefix) == before_apk
        if staged and re.fullmatch(r"app_flutter/cmp177_meshy_mock_[a-f0-9]{12}", remote):
            adb("shell", "run-as", PACKAGE, "rm", "-r", remote)
        if temporary_names:
            adb("shell", "rm", "-f", *temporary_names)
        if reverse_created:
            adb("reverse", "--remove", f"tcp:{port}")
        files = adb("shell", "run-as", PACKAGE, "sha256sum", *preserved).decode().splitlines()
        actual = {line.split(maxsplit=1)[1].strip(): line.split()[0] for line in files}
        state["preservedDeviceFiles"] = len(preserved)
        state["deviceFilesUnchanged"] = actual == preserved
        if result:
            state["deviceProbe"] = result
        (output / "result.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
        if not state["apkRestored"] or not state["deviceFilesUnchanged"]:
            raise RuntimeError("Device integrity verification failed")
    print(json.dumps(state), flush=True)


if __name__ == "__main__":
    main()
