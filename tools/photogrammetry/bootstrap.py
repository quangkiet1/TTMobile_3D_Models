"""Install pinned portable Windows CPU tools inside the project, not system PATH."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("toolchain.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["colmap", "openmvs"])
    args = parser.parse_args()
    for name, spec in json.loads(MANIFEST.read_text(encoding="utf-8")).items():
        if args.only and name != args.only:
            continue
        destination = ROOT / ".tools" / f"{name}-{spec['version']}"
        archive = ROOT / ".tools" / "downloads" / spec["url"].rsplit("/", 1)[-1]
        archive.parent.mkdir(parents=True, exist_ok=True)
        if not archive.exists():
            print(f"Downloading {name} {spec['version']} (CPU)...", flush=True)
            partial = archive.with_suffix(".partial")
            subprocess.run([
                "curl.exe", "--fail", "--location", "--silent", "--show-error",
                "--connect-timeout", "20", "--max-time", "900",
                "--speed-time", "45", "--speed-limit", "1024",
                "--retry", "2", "--output", str(partial), spec["url"] + "?download=1",
            ], check=True)
            partial.replace(archive)
        with archive.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != spec["sha256"]:
            raise RuntimeError(f"SHA-256 mismatch: {archive}; do not execute this archive")
        if not (destination / ".verified-sha256").exists():
            destination.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(archive) as bundle:
                for member in bundle.infolist():
                    target = (destination / member.filename).resolve()
                    if not target.is_relative_to(destination.resolve()):
                        raise RuntimeError(f"Unsafe archive path: {member.filename}")
                bundle.extractall(destination)
            (destination / ".verified-sha256").write_text(actual, encoding="ascii")
        print(f"Verified SHA-256, ready: {destination}", flush=True)


if __name__ == "__main__":
    main()
