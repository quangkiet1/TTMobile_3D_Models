"""Embed local texture sidecars in a GLB without altering reconstructed geometry."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
from urllib.parse import unquote, urlsplit

from PIL import Image


def pack(source, destination):
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite existing result: {destination}")
    raw = source.read_bytes()
    if len(raw) < 20:
        raise ValueError("Input GLB is truncated")
    magic, version, length = struct.unpack_from("<4sII", raw)
    if magic != b"glTF" or version != 2 or length != len(raw):
        raise ValueError("Invalid input GLB header")
    chunks, offset = {}, 12
    while offset < len(raw):
        count, kind = struct.unpack_from("<II", raw, offset)
        offset += 8
        if kind in chunks or offset + count > len(raw):
            raise ValueError("Invalid input GLB chunk")
        chunks[kind] = raw[offset:offset + count]
        offset += count
    if set(chunks) != {0x4E4F534A, 0x004E4942}:
        raise ValueError("Expected JSON + BIN chunks only")
    document = json.loads(chunks[0x4E4F534A])
    buffers = document.get("buffers", [])
    if len(buffers) != 1 or "uri" in buffers[0]:
        raise ValueError("Expected a single embedded geometry buffer")
    binary = bytearray(chunks[0x004E4942][:buffers[0]["byteLength"]])
    # These optional targets remove Khronos optimization hints without changing data.
    for mesh in document.get("meshes", []):
        for primitive in mesh["primitives"]:
            for index in primitive["attributes"].values():
                document["bufferViews"][document["accessors"][index]["bufferView"]]["target"] = 34962
            if "indices" in primitive:
                document["bufferViews"][document["accessors"][primitive["indices"]]["bufferView"]]["target"] = 34963
    embedded = 0
    for image in document.get("images", []):
        if "uri" not in image:
            continue
        uri = urlsplit(image["uri"])
        if uri.scheme or uri.netloc or uri.query or uri.fragment:
            raise ValueError("Only local relative image sidecars are accepted; no network access")
        texture_path = (source.parent / unquote(uri.path)).resolve()
        if not texture_path.is_relative_to(source.parent.resolve()):
            raise ValueError("Texture path escapes the model folder")
        pixels = texture_path.read_bytes()
        with Image.open(io.BytesIO(pixels)) as bitmap:
            mime = {"PNG": "image/png", "JPEG": "image/jpeg"}.get(bitmap.format)
            bitmap.verify()
        if mime is None:
            raise ValueError("glTF base-color textures must be PNG or JPEG for this pipeline")
        binary.extend(b"\0" * (-len(binary) % 4))
        view = {"buffer": 0, "byteOffset": len(binary), "byteLength": len(pixels)}
        views = document.setdefault("bufferViews", [])
        image["bufferView"] = len(views)
        image["mimeType"] = mime
        del image["uri"]
        views.append(view)
        binary.extend(pixels)
        embedded += 1
    buffers[0]["byteLength"] = len(binary)
    document["asset"].setdefault("extras", {})["object3d_packed"] = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "geometry_and_uv_unchanged": True,
    }
    binary.extend(b"\0" * (-len(binary) % 4))
    metadata = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    metadata += b" " * (-len(metadata) % 4)
    total = 12 + 8 + len(metadata) + 8 + len(binary)
    with destination.open("xb") as output:
        output.write(struct.pack("<4sII", b"glTF", 2, total))
        output.write(struct.pack("<II", len(metadata), 0x4E4F534A))
        output.write(metadata)
        output.write(struct.pack("<II", len(binary), 0x004E4942))
        output.write(binary)
    return {"embedded_sidecars": embedded, "output_bytes": total}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(pack(args.source.resolve(), args.destination.resolve()), indent=2))
