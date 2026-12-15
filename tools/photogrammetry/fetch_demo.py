"""Download photographs only; never download a precomputed reconstruction."""

import hashlib
import json
from pathlib import Path
import urllib.request


ROOT = Path(__file__).resolve().parents[2]
REPO = "openMVG/ImageDataset_SceauxCastle"
API = f"https://api.github.com/repos/{REPO}"
DEMO_COMMIT = "fde7f5faba555e3c54700477c304488613346a19"


def read_url(url):
    request = urllib.request.Request(url, headers={"User-Agent": "object-3d-scanner-stage2"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def main():
    folder = ROOT / "local_data" / "photos" / "demo_sceaux"
    folder.mkdir(parents=True, exist_ok=True)
    provenance = folder / "source.json"
    if provenance.exists():
        commit = json.loads(provenance.read_text(encoding="utf-8"))["commit"]
        if commit != DEMO_COMMIT:
            raise ValueError("Demo folder contains another source revision; use a separate folder")
    else:
        commit = DEMO_COMMIT
    files = json.loads(read_url(API + f"/contents/images?ref={commit}"))
    source = {
        "purpose": "PUBLIC PHOTO TEST DATA; NOT A USER SCAN",
        "repository": f"https://github.com/{REPO}",
        "photographer": "Pierre MOULON, Copyright 2012 (see original Readme.txt)",
        "commit": commit,
        "downloaded_precomputed_models_or_camera_poses": False,
        "images": [],
    }
    for item in files:
        if item["type"] != "file" or Path(item["name"]).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        target = folder / Path(item["name"]).name
        data = target.read_bytes() if target.exists() else read_url(item["download_url"])
        git_hash = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if git_hash != item["sha"]:
            raise RuntimeError(f"Git blob hash mismatch: {target.name}")
        target.write_bytes(data)
        source["images"].append({"file": target.name, "sha256": hashlib.sha256(data).hexdigest()})
        print(f"Photo verified: {target.name}", flush=True)
    (folder / "original-readme.txt").write_bytes(
        read_url(f"https://raw.githubusercontent.com/{REPO}/{commit}/Readme.txt")
    )
    provenance.write_text(json.dumps(source, indent=2), encoding="utf-8")
    print(f"Ready: {len(source['images'])} original photos in {folder}", flush=True)


if __name__ == "__main__":
    main()
