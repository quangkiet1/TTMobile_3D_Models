"""Regression checks for input rejection and self-contained, geometry-preserving GLB packing."""

import argparse
import json
from pathlib import Path
import shutil
import struct
import tempfile

from PIL import Image

from support import ROOT, prepare_images, save_json
from validate_glb import validate


def rejected(action, message):
    try:
        action()
    except ValueError as error:
        if message not in str(error):
            raise AssertionError(f"Unexpected failure: {error}") from error
    else:
        raise AssertionError("Invalid data was accepted")


def binary_payload(path):
    data = path.read_bytes()
    count = struct.unpack_from("<I", data, 12)[0]
    metadata = json.loads(data[20:20 + count])
    return data[28 + count:28 + count + metadata["buffers"][0]["byteLength"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    args = parser.parse_args()
    checks = {}
    root = ROOT / "local_data" / "validation_checks"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix="fixtures_") as temp:
        folder = Path(temp)
        empty = folder / "empty"
        empty.mkdir()
        rejected(lambda: prepare_images(empty, folder / "empty_output", 640), "No supported images")
        checks["empty_images_rejected"] = True
        duplicates = folder / "duplicates"
        duplicates.mkdir()
        # Deliberately synthetic input validation fixture; never reconstructed into a model.
        Image.new("RGB", (640, 640), "gray").save(duplicates / "0.jpg")
        for number in range(1, 8):
            shutil.copyfile(duplicates / "0.jpg", duplicates / f"{number}.jpg")
        rejected(lambda: prepare_images(duplicates, folder / "duplicate_output", 640), "at least 8 distinct")
        checks["duplicate_only_images_rejected"] = True
        broken_images = folder / "broken_images"
        broken_images.mkdir()
        (broken_images / "bad.jpg").write_bytes(b"corrupt JPEG validation fixture")
        rejected(lambda: prepare_images(broken_images, folder / "broken_output", 640), "Cannot use image")
        checks["corrupt_jpeg_rejected"] = True
        validate(args.model)
        checks["actual_textured_glb_accepted"] = True
        broken_glb = folder / "truncated.glb"
        broken_glb.write_bytes(args.model.read_bytes()[:-1])
        rejected(lambda: validate(broken_glb), "header/length")
        checks["truncated_glb_rejected"] = True
        rejected(lambda: validate(args.raw), "Texture must be embedded")
        checks["external_texture_glb_rejected"] = True
        raw = binary_payload(args.raw)
        assert binary_payload(args.model)[:len(raw)] == raw, "Geometry or UV bytes changed while packing"
        checks["geometry_indices_uv_unchanged"] = True
    save_json(root / "results.json", checks)
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
