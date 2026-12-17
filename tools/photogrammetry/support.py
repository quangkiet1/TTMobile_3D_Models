"""Local input preparation and measured subprocess execution for CPU experiments."""

import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
import time

from PIL import Image, ImageOps, TiffImagePlugin
import psutil


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def clone_database(source, destination):
    if destination.exists():
        raise FileExistsError("Refusing to overwrite an existing database")
    with sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True) as original:
        with sqlite3.connect(destination) as copied:
            original.backup(copied)


def camera_metadata(image):
    """Keep calibration hints only; never copy GPS, timestamps or maker notes."""
    original = image.getexif()
    try:
        pointer = original.get(34665)
        lens = pointer if isinstance(pointer, dict) else original.get_ifd(34665) if pointer else {}
    except (KeyError, TypeError, ValueError, OSError, AttributeError):
        lens = {}
    if not isinstance(lens, dict): lens = {}
    safe = Image.Exif()
    metadata = {}
    for tag, key in ((271, 'make'), (272, 'model')):
        value = original.get(tag)
        if isinstance(value, str):
            value = value.split('\0', 1)[0].strip()[:128]
            if value:
                safe[tag] = value
                metadata[key] = value
    safe_lens = {}
    for tag, key in ((37386, 'focal_length_mm'), (41989, 'focal_length_35mm')):
        value = lens.get(tag, original.get(tag))
        try:
            number = float(value)
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            continue
        if not math.isfinite(number) or not 0 < number <= 2000:
            continue
        if tag == 41989:
            if not number.is_integer(): continue
            safe_lens[tag] = int(number)
        else:
            safe_lens[tag] = TiffImagePlugin.IFDRational(number)
        metadata[key] = number
    if safe_lens: safe[34665] = safe_lens
    if not metadata: return b'', {}
    # Pixels are EXIF-transposed below; do not apply the original rotation twice.
    safe[274] = 1
    return safe.tobytes(), metadata


def prepare_images(source, output, max_side):
    if not source.is_dir():
        raise ValueError(f"Image folder does not exist: {source}")
    files = sorted(p for p in source.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        raise ValueError("No supported images. Use original JPG/PNG images; convert HEIC first.")
    if len(files) > 150:
        raise ValueError("Start with at most 150 photos for this CPU experiment.")
    output.mkdir(parents=True, exist_ok=False)
    manifest, seen, dimensions, camera_signatures = [], set(), set(), set()
    for number, original in enumerate(files):
        fingerprint = sha256(original)
        if fingerprint in seen:
            manifest.append({"file": original.name, "sha256": fingerprint, "skipped": "exact duplicate"})
            continue
        seen.add(fingerprint)
        try:
            with Image.open(original) as image:
                image.load()
                original_size = image.size
                safe_exif, calibration = camera_metadata(image)
                image = ImageOps.exif_transpose(image).convert("RGB")
                if min(image.size) < 320:
                    raise ValueError("Image is too small (short side must be at least 320 pixels).")
                image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
                target = output / f"{number:04d}.jpg"
                image.save(target, quality=95, subsampling=0, exif=safe_exif)
                dimensions.add(image.size)
                camera_signatures.add(tuple(sorted(calibration.items())))
                manifest.append({
                    "file": original.name, "sha256": fingerprint,
                    "original_size": original_size, "prepared": target.name,
                    "prepared_size": image.size, "prepared_sha256": sha256(target),
                    "camera_metadata": calibration,
                })
        except (OSError, ValueError) as error:
            raise ValueError(f"Cannot use image {original.name}: {error}") from error
    count = sum("prepared" in entry for entry in manifest)
    if count < 8:
        raise ValueError(f"Need at least 8 distinct photos for this experiment; found {count}.")
    result = {
        "source": str(source), "image_count": count, "max_side": max_side,
        "all_same_camera_metadata": len(camera_signatures) == 1,
        "all_same_dimensions": len(dimensions) == 1,
        "images": manifest,
        "note": "Resized copies only. Originals are never modified. No precomputed geometry imported.",
    }
    save_json(output.parent / "inputs.json", result)
    return result


class ResourceLimitError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def execute(name, command, folder, environment, report, timeout=7200, *, limits=None):
    from backend.processes import NativeJob, kill_recorded, process_snapshot
    log = folder / f"{name}.log"
    entry = {"name": name, "command": [str(arg) for arg in command], "log": log.name}
    report["steps"].append(entry)
    save_json(folder / "report.json", report)
    if limits and psutil.virtual_memory().available < limits.minimum_available_mib * 2**20:
        entry.update(skipped=True, error_code="RECONSTRUCTION_LOW_MEMORY")
        save_json(folder / "report.json", report)
        raise ResourceLimitError("RECONSTRUCTION_LOW_MEMORY", f"Not enough RAM before {name}; require {limits.minimum_available_mib} MiB available. Close unused applications and retry in a new job.")
    print(f"[{name}] starting (log: {log.name})", flush=True)
    start = time.monotonic()
    peak_rss, cpu_times = 0, {}
    previous_native_logs = set(folder.glob("*-*.log"))
    with log.open("w", encoding="utf-8") as output:
        process = None
        job = NativeJob()
        try:
            process = subprocess.Popen(
                [str(arg) for arg in command], cwd=folder, env=environment,
                stdout=output, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                start_new_session=os.name != "nt",
            )
            job.attach(process.pid)
            observer = psutil.Process(process.pid)
            while process.poll() is None:
                rss = 0
                try:
                    descendants = [observer, *observer.children(recursive=True)]
                except psutil.Error:
                    descendants = []
                for child in descendants:
                    try:
                        rss += child.memory_info().rss
                        times = child.cpu_times()
                        cpu_times[(child.pid, child.create_time())] = times.user + times.system
                    except psutil.Error:
                        pass
                peak_rss = max(peak_rss, rss)
                if limits and rss > limits.memory_mib * 2**20:
                    raise ResourceLimitError("RECONSTRUCTION_MEMORY_LIMIT", f"{name} exceeded {limits.memory_mib} MiB RSS budget. Reduce image resolution or close unused applications.")
                if time.monotonic() - start > timeout:
                    raise TimeoutError(f"{name} exceeded {timeout} seconds")
                time.sleep(0.25)
        except BaseException as error:
            if process is not None and process.poll() is None:
                kill_recorded(process_snapshot(process.pid))
                process.wait(timeout=10)
            entry["interrupted"] = True
            entry["error_code"] = getattr(error, "code", "RECONSTRUCTION_TIMEOUT" if isinstance(error, TimeoutError) else "NATIVE_INTERRUPTED")
            raise
        finally:
            job.close()
            entry.update({
                "seconds": round(time.monotonic() - start, 3),
                "exit_code": process.poll() if process is not None else None,
                "sampled_peak_tree_rss_MiB": round(peak_rss / 2**20, 2),
                "sampled_cpu_seconds": round(sum(cpu_times.values()), 3),
                "sampling_interval_seconds": 0.25,
            })
            save_json(folder / "report.json", report)
    native_logs = set(folder.glob("*-*.log")) - previous_native_logs
    with log.open("a", encoding="utf-8") as output:
        for native_log in sorted(native_logs):
            output.write(native_log.read_text(encoding="utf-8", errors="replace"))
    entry["native_logs"] = [path.name for path in sorted(native_logs)]
    save_json(folder / "report.json", report)
    print(f"[{name}] exit {process.returncode}; {entry['seconds']}s; sampled RSS {entry['sampled_peak_tree_rss_MiB']} MiB", flush=True)
    if process.returncode:
        tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-18:])
        raise RuntimeError(f"{name} failed; see {log}\n{tail}")
