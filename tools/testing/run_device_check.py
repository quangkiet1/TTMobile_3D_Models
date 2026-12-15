"""Back up app documents before a device check, and always keep the app installed."""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "com.example.object_3d_scanner"


def address(value):
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.path not in ("", "/") or parsed.query or parsed.fragment or parsed.username or not re.fullmatch(r"[a-zA-Z0-9:/.\-\[\]]+", value):
        raise argparse.ArgumentTypeError("Use only the API origin, without credentials, query or route")
    return value.rstrip("/")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", required=True)
    parser.add_argument("--lan-url", type=address)
    parser.add_argument("--usb-url", type=address)
    parser.add_argument("--resume-request-id")
    parser.add_argument("--backup-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_.:-]+", args.device):
        parser.error("Invalid device ID")
    if not args.backup_only and not (args.lan_url and args.usb_url):
        parser.error("Both --lan-url and --usb-url are required for a device check")
    if args.resume_request_id and not re.fullmatch(r"[a-f0-9-]{36}", args.resume_request_id):
        parser.error("Invalid request UUID")
    adb = shutil.which("adb")
    if not adb:
        import os
        sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
        if sdk:
            adb = str(Path(sdk) / "platform-tools/adb.exe")
    if not adb or not Path(adb).is_file():
        parser.error("Set ANDROID_HOME or add Android SDK platform-tools to PATH")
    prefix = [adb, "-s", args.device]
    backup = ROOT / "local_data/device_backups" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") / "app_flutter.tar"
    backup.parent.mkdir(parents=True)
    with backup.open("wb") as output:
        subprocess.run([*prefix, "exec-out", "run-as", PACKAGE, "tar", "-cf", "-", "app_flutter"], stdout=output, check=True)
    with tarfile.open(backup) as archive:
        members = archive.getnames()
        if not members or any(not name.startswith("app_flutter") or ".." in Path(name).parts for name in members):
            raise RuntimeError("Invalid app backup; device check has not been started")
    print(f"Verified local backup: {backup} ({backup.stat().st_size} bytes)", flush=True)
    if args.backup_only:
        return
    sources = sorted((ROOT / "local_data/photos/demo_sceaux").glob("*.JPG"))
    if len(sources) != 11:
        raise RuntimeError("Fetch the 11 original public Sceaux JPG photos first")
    subprocess.run([*prefix, "shell", "run-as", PACKAGE, "mkdir", "-p", "app_flutter/stage6_checks/photos"], check=True)
    for index, source in enumerate(sources, 1):
        temporary = f"/data/local/tmp/object3d_stage6_{index:02d}.jpg"
        target = f"app_flutter/stage6_checks/photos/photo_stage6_{index:02d}.jpg"
        subprocess.run([*prefix, "push", str(source), temporary], check=True)
        subprocess.run([*prefix, "shell", "run-as", PACKAGE, "cp", temporary, target], check=True)
        remote = subprocess.check_output([*prefix, "shell", "run-as", PACKAGE, "sha256sum", target], text=True).split()[0]
        with source.open("rb") as stream:
            assert remote == hashlib.file_digest(stream, "sha256").hexdigest()
    port = urlsplit(args.usb_url).port
    if not port:
        parser.error("USB URL must contain an explicit port")
    subprocess.run([*prefix, "reverse", f"tcp:{port}", f"tcp:{port}"], check=True)
    flutter = shutil.which("flutter")
    if not flutter:
        parser.error("Flutter must be on PATH")
    command = [flutter, "test", "integration_test/scan_device_test.dart", "-d", args.device, "--no-uninstall",
               f"--dart-define=LAN_BACKEND_URL={args.lan_url}", f"--dart-define=USB_BACKEND_URL={args.usb_url}"]
    if args.resume_request_id:
        command.append(f"--dart-define=DEVICE_RESUME_REQUEST_ID={args.resume_request_id}")
    subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
