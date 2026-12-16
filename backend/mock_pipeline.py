"""MOCK transport fixture only. Never reconstructs geometry from the video."""
import argparse
import json
from pathlib import Path
import shutil
import time

from .config import MOCK_NOTICE, ROOT
from tools.photogrammetry.validate_glb import validate


def run(folder):
    folder.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    report = {"status": "processing", "pipeline": "MOCK", "mock": True, "notice": MOCK_NOTICE,
              "videoUsedForReconstruction": False, "steps": [{"name": "mock_copy_sample"}]}
    destination = folder / "report.json"
    try:
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        target = folder / "model.glb"
        shutil.copyfile(ROOT / "assets/models/Box.glb", target)
        report["steps"].append({"name": "mock_validate_sample"})
        model = validate(target, require_embedded=True, require_texture=False)
        model.pop("file", None)
        model.update({"mock": True, "notice": MOCK_NOTICE,
                      "sample": "Cesium Box, copyright 2017 Cesium, CC BY 4.0"})
        report.update({"status": "completed", "model": model})
        print("MOCK: copied bundled Cesium Box; video was NOT used for reconstruction.", flush=True)
    except Exception:
        report.update({"status": "failed", "error": "MOCK sample could not be copied or validated"})
        raise
    finally:
        report["total_seconds"] = round(time.monotonic() - started, 3)
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    run(parser.parse_args().folder)
