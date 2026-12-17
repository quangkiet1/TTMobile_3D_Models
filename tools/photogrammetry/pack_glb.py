"""Embed local texture sidecars in a GLB without altering reconstructed geometry."""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import struct
import math
from urllib.parse import unquote, urlsplit

from PIL import Image


def local_resource(uri, folder, data_types):
    if uri.startswith("data:"):
        header, separator, payload=uri.partition(',')
        if not separator or header not in {"data:"+mime+";base64" for mime in data_types}:
            raise ValueError("Unsupported embedded resource data URI")
        try:
            return base64.b64decode(payload,validate=True)
        except ValueError:
            raise ValueError("Invalid embedded resource base64") from None
    parsed=urlsplit(uri)
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("Only local relative resources are accepted; no network access")
    path=(folder/unquote(parsed.path)).resolve()
    if not path.is_relative_to(folder.resolve()):
        raise ValueError("Resource path escapes the model folder")
    return path.read_bytes()


def merge_buffers(document, embedded, folder):
    buffers=document.get("buffers",[])
    if not buffers or "uri" in buffers[0]:
        raise ValueError("Expected the primary geometry buffer in the BIN chunk")
    merged=bytearray();offsets=[]
    for index,buffer in enumerate(buffers):
        data=embedded if index==0 else local_resource(buffer.get('uri',''),folder,
            {"application/octet-stream","application/gltf-buffer"})
        length=buffer.get('byteLength',0)
        if not isinstance(length,int) or length<=0 or len(data)<length:
            raise ValueError("Truncated geometry buffer")
        merged.extend(b'\0'*(-len(merged)%4));offsets.append(len(merged));merged.extend(data[:length])
    for view in document.get('bufferViews',[]):
        index=view.get('buffer',0);start=view.get('byteOffset',0);length=view['byteLength']
        if not 0<=index<len(buffers) or start<0 or length<0 or start+length>buffers[index]['byteLength']:
            raise ValueError("Buffer view exceeds its original geometry buffer")
        view.update(buffer=0,byteOffset=offsets[index]+start)
    document['buffers']=[{'byteLength':len(merged)}]
    return merged,len(buffers)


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
    binary,buffer_count=merge_buffers(document,chunks[0x004E4942],source.parent)
    # OpenMVS can write whole-mesh bounds for each material subset. Correct only
    # the metadata, using the actual unchanged float32 POSITION values.
    positions={p['attributes']['POSITION'] for m in document.get('meshes',[])
               for p in m['primitives'] if 'POSITION' in p.get('attributes',{})}
    for index in positions:
        accessor=document['accessors'][index]
        if accessor.get('componentType')!=5126 or accessor.get('type')!='VEC3' or 'sparse' in accessor:
            raise ValueError('Expected dense float32 POSITION accessor')
        view=document['bufferViews'][accessor['bufferView']]
        count=accessor['count'];stride=view.get('byteStride',12)
        relative=accessor.get('byteOffset',0)
        if count<=0 or stride<12 or relative<0 or relative+(count-1)*stride+12>view['byteLength']:
            raise ValueError('POSITION accessor exceeds its buffer view')
        start=view.get('byteOffset',0)+relative
        minimum=[math.inf]*3;maximum=[-math.inf]*3
        for vertex in range(count):
            point=struct.unpack_from('<3f',binary,start+vertex*stride)
            if not all(math.isfinite(value) for value in point):
                raise ValueError('Non-finite POSITION value')
            minimum=[min(a,b) for a,b in zip(minimum,point)]
            maximum=[max(a,b) for a,b in zip(maximum,point)]
        accessor.update(min=minimum,max=maximum)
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
        pixels = local_resource(image['uri'],source.parent,{"image/png","image/jpeg"})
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
    document['buffers'][0]["byteLength"] = len(binary)
    document["asset"].setdefault("extras", {})["object3d_packed"] = {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "geometry_and_uv_unchanged": True,
        "source_geometry_buffers": buffer_count,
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
    return {"embedded_sidecars": embedded, "merged_geometry_buffers": buffer_count, "output_bytes": total}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    print(json.dumps(pack(args.source.resolve(), args.destination.resolve()), indent=2))
