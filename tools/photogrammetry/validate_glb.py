"""Check an uncompressed GLB has real triangles, UVs and embedded base-color textures."""

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import struct

from PIL import Image


def validate(path, *, require_embedded=False, require_texture=True):
    data = path.read_bytes()
    if len(data) < 20:
        raise ValueError("GLB file is empty or truncated")
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise ValueError("Invalid GLB 2.0 header/length")
    chunks, offset = {}, 12
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("Truncated GLB chunk header")
        size, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        if size % 4 or offset + size > len(data) or kind in chunks:
            raise ValueError("Invalid GLB chunk length or duplicate chunk")
        chunks[kind] = memoryview(data)[offset:offset + size]
        offset += size
    if 0x4E4F534A not in chunks or 0x004E4942 not in chunks:
        raise ValueError("GLB must contain JSON and BIN chunks")
    if require_embedded and list(chunks)[:2] != [0x4E4F534A, 0x004E4942]:
        raise ValueError("GLB chunks are out of order")
    document = json.loads(bytes(chunks[0x4E4F534A]))
    if require_embedded:
        if document.get("asset", {}).get("version") != "2.0":
            raise ValueError("Expected a glTF 2.0 document")
        if any("uri" in image for image in document.get("images", [])):
            raise ValueError("External image resources are not supported")
    binary = chunks[0x004E4942]
    buffers = document.get("buffers", [])
    if len(buffers) != 1 or "uri" in buffers[0] or not 0 < buffers[0]["byteLength"] <= len(binary):
        raise ValueError("GLB must contain one embedded binary buffer")

    def buffer_view(index):
        view = document["bufferViews"][index]
        start, count = view.get("byteOffset", 0), view["byteLength"]
        if view.get("buffer", 0) != 0 or start < 0 or count < 0 or start + count > buffers[0]["byteLength"]:
            raise ValueError("Buffer view exceeds binary buffer")
        return binary[start:start + count], view

    def accessor(index, expected_type, component):
        item = document["accessors"][index]
        if item["type"] != expected_type or item["componentType"] not in component or "sparse" in item:
            raise ValueError("Unsupported mesh accessor (compressed/sparse data not handled)")
        raw, view = buffer_view(item["bufferView"])
        fmt = component[item["componentType"]]
        size = struct.calcsize("<" + fmt)
        stride = view.get("byteStride", size)
        count, start = item["count"], item.get("byteOffset", 0)
        if count <= 0 or stride < size or start < 0 or start + (count - 1) * stride + size > len(raw):
            raise ValueError("Accessor is empty or exceeds its buffer view")
        return item, (struct.unpack_from("<" + fmt, raw, start + i * stride) for i in range(count))

    active = document.get("scene", 0)
    pending = list(document["scenes"][active]["nodes"])
    visited, used_meshes = set(), set()
    while pending:
        index = pending.pop()
        if index in visited:
            continue
        visited.add(index)
        node = document["nodes"][index]
        pending.extend(node.get("children", []))
        if "mesh" in node:
            used_meshes.add(node["mesh"])
    vertex_count, triangles, textured = 0, 0, 0
    minimum, maximum = [math.inf] * 3, [-math.inf] * 3
    image_info = {}
    for mesh_id in used_meshes:
        for primitive in document["meshes"][mesh_id]["primitives"]:
            if primitive.get("mode", 4) != 4:
                continue
            attributes = primitive["attributes"]
            positions, points = accessor(attributes["POSITION"], "VEC3", {5126: "fff"})
            count = positions["count"]
            vertex_count += count
            for point in points:
                if not all(math.isfinite(value) for value in point):
                    raise ValueError("Non-finite mesh position")
                for axis, value in enumerate(point):
                    minimum[axis] = min(minimum[axis], value)
                    maximum[axis] = max(maximum[axis], value)
            if "indices" in primitive:
                indices, values = accessor(primitive["indices"], "SCALAR", {5121: "B", 5123: "H", 5125: "I"})
                if any(value[0] >= count for value in values):
                    raise ValueError("Triangle index references a missing vertex")
                index_count = indices["count"]
            else:
                index_count = count
            if index_count % 3:
                raise ValueError("Triangle index count is not divisible by three")
            triangles += index_count // 3
            material = document.get("materials", [])[primitive["material"]] if "material" in primitive else {}
            texture = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            if not texture:
                continue
            uv_name = f"TEXCOORD_{texture.get('texCoord', 0)}"
            uv, coordinates = accessor(attributes[uv_name], "VEC2", {5126: "ff"})
            if uv["count"] != count or not all(math.isfinite(v) for xy in coordinates for v in xy):
                raise ValueError("Missing or invalid texture coordinates")
            image_id = document["textures"][texture["index"]]["source"]
            image = document["images"][image_id]
            if "uri" in image or "bufferView" not in image:
                raise ValueError("Texture must be embedded in this GLB")
            image_bytes, _ = buffer_view(image["bufferView"])
            with Image.open(io.BytesIO(image_bytes)) as bitmap:
                image_info[image_id] = {"dimensions": bitmap.size, "format": bitmap.format}
                bitmap.verify()
            textured += 1
    extent = [maximum[i] - minimum[i] for i in range(3)]
    if not triangles or (require_texture and not textured) or sum(v > 1e-8 for v in extent) < 2:
        raise ValueError("No usable textured triangle surface in the active GLB scene")
    return {
        "file": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        "vertices": vertex_count, "triangles": triangles, "textured_primitives": textured,
        "embedded_textures": image_info, "mesh_local_bounds": [minimum, maximum],
        "note": "Structural check only; visual quality and coverage require inspection.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.model), indent=2))
