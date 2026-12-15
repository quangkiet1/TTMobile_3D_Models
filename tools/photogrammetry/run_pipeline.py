"""Reconstruct a NEW textured GLB from photos using the pinned Windows CPU tools."""

import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import time

import psutil

from probe import find_binary, tool_environment
from support import ROOT, execute, prepare_images, save_json
from validate_glb import validate


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--name", default=datetime.now().strftime("scan_%Y%m%d_%H%M%S_%f"))
    parser.add_argument("--output-dir", type=Path, help="New output directory; must not already exist")
    parser.add_argument("--max-side", type=int, default=1280)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--dense-level", type=int, choices=[0, 1, 2], default=1)
    parser.add_argument("--dense-method", choices=["patchmatch", "sgm"], default="patchmatch")
    parser.add_argument("--min-registered-ratio", type=float, default=0.8)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.name):
        parser.error("--name must contain only letters, digits, underscores and hyphens (max 80)")
    if not 640 <= args.max_side <= 2560 or not 1 <= args.threads <= 8:
        parser.error("Use --max-side 640..2560 and --threads 1..8 on this CPU setup")
    if not 0.5 <= args.min_registered_ratio <= 1:
        parser.error("--min-registered-ratio must be between 0.5 and 1")
    args.images = args.images.resolve()
    return args


def colmap_options(executable, command, environment, folder):
    result = subprocess.run(
        [str(executable), command, "--help"], cwd=folder, env=environment,
        capture_output=True, timeout=90,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    text = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    (folder / f"help_{command}.txt").write_text(text, encoding="utf-8")
    if "--" not in text:
        raise RuntimeError(f"Cannot read COLMAP {command} options (exit {result.returncode})")
    return text


def select_flag(help_text, *names):
    for name in names:
        if name in help_text:
            return name
    raise RuntimeError(f"Pinned binary does not advertise expected option: {names}")


def reconstruct(args, folder, report):
    colmap = find_binary("colmap", "colmap.exe")
    importer = find_binary("openmvs", "InterfaceCOLMAP.exe")
    densifier = find_binary("openmvs", "DensifyPointCloud.exe")
    mesher = find_binary("openmvs", "ReconstructMesh.exe")
    texturer = find_binary("openmvs", "TextureMesh.exe")
    environment = tool_environment()
    for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        environment[variable] = str(args.threads)
    report["toolchain"] = json.loads(Path(__file__).with_name("toolchain.json").read_text())
    report["hardware_snapshot"] = {
        "os": platform.platform(), "logical_cpus": os.cpu_count(),
        "total_ram_GiB": round(psutil.virtual_memory().total / 2**30, 2),
        "available_ram_GiB_at_start": round(psutil.virtual_memory().available / 2**30, 2),
        "free_disk_GiB": round(shutil.disk_usage(folder).free / 2**30, 2),
    }
    if psutil.virtual_memory().available < 0.8 * 2**30:
        raise RuntimeError("Less than 0.8 GiB RAM available. Close unused applications before retrying.")
    inputs = prepare_images(args.images, folder / "images", args.max_side)
    report["image_count"] = inputs["image_count"]
    if (args.images / "source.json").exists():
        shutil.copyfile(args.images / "source.json", folder / "dataset_source.json")
    save_json(folder / "report.json", report)
    print(f"Prepared {inputs['image_count']} images, max side {args.max_side}, threads {args.threads}", flush=True)

    def run(name, executable, *options):
        execute(name, [executable, *options], folder, environment, report)

    feature_help = colmap_options(colmap, "feature_extractor", environment, folder)
    matching_help = colmap_options(colmap, "exhaustive_matcher", environment, folder)
    gpu_extract = select_flag(feature_help, "--FeatureExtraction.use_gpu", "--SiftExtraction.use_gpu")
    threads_extract = select_flag(feature_help, "--FeatureExtraction.num_threads", "--SiftExtraction.num_threads")
    gpu_match = select_flag(matching_help, "--FeatureMatching.use_gpu", "--SiftMatching.use_gpu")
    threads_match = select_flag(matching_help, "--FeatureMatching.num_threads", "--SiftMatching.num_threads")
    database = folder / "database.db"
    shared_camera = "1" if inputs["all_same_dimensions"] and inputs.get('all_same_camera_metadata', True) else "0"
    run("01_features", colmap, "feature_extractor",
        "--database_path", database, "--image_path", folder / "images",
        "--ImageReader.camera_model", "SIMPLE_RADIAL",
        "--ImageReader.single_camera", shared_camera,
        gpu_extract, "0", threads_extract, str(args.threads),
        "--SiftExtraction.max_num_features", "4096")
    run("02_matching", colmap, "exhaustive_matcher", "--database_path", database,
        gpu_match, "0", threads_match, str(args.threads))
    sparse = folder / "sparse"
    sparse.mkdir()
    run("03_sparse", colmap, "mapper", "--database_path", database,
        "--image_path", folder / "images", "--output_path", sparse,
        "--Mapper.num_threads", str(args.threads))
    candidates = []
    for model in sparse.iterdir():
        image_file = model / "images.bin"
        if model.is_dir() and image_file.exists():
            with image_file.open("rb") as stream:
                count = struct.unpack("<Q", stream.read(8))[0]
            candidates.append((count, model))
    if not candidates:
        raise RuntimeError("SfM produced no registered model. Check overlap, focus, surface texture and lighting.")
    registered, chosen = max(candidates, key=lambda item: item[0])
    report["registered_images"] = registered
    report["registered_ratio"] = registered / inputs["image_count"]
    required = max(6, math.ceil(inputs["image_count"] * args.min_registered_ratio))
    if registered < required:
        raise RuntimeError(f"Only {registered}/{inputs['image_count']} cameras registered; require {required}. See sparse logs.")
    text_model = folder / "sparse_text"
    text_model.mkdir()
    run("04_sparse_export", colmap, "model_converter", "--input_path", chosen,
        "--output_path", text_model, "--output_type", "TXT")
    report["sparse_points"] = sum(
        bool(line.strip()) and not line.startswith("#")
        for line in (text_model / "points3D.txt").read_text().splitlines()
    )
    run("05_undistort", colmap, "image_undistorter", "--image_path", folder / "images",
        "--input_path", chosen, "--output_path", folder / "dense", "--output_type", "COLMAP",
        "--max_image_size", str(args.max_side))
    # Export COLMAP text as well: older OpenMVS binaries can then avoid binary-version differences.
    run("06_dense_camera_export", colmap, "model_converter", "--input_path", folder / "dense" / "sparse",
        "--output_path", folder / "dense" / "sparse", "--output_type", "TXT")
    run("07_import_mvs", importer, "-i", folder / "dense", "-o", "scene.mvs",
        "--image-folder", folder / "dense" / "images", "--binary", "0",
        "--max-threads", str(args.threads))
    dense_options = ["--resolution-level", str(args.dense_level), "--min-resolution", "320",
                     "--max-resolution", str(args.max_side), "--number-views", "4",
                     "--number-views-fuse", "2", "--tower-mode", "0",
                     "--max-threads", str(args.threads)]
    if args.dense_method == "sgm":
        dense_options.extend(["--fusion-mode", "-2"])
    run("08_dense_cpu", densifier, "-i", "scene.mvs", "-o", "scene_dense.mvs", *dense_options)
    run("09_mesh", mesher, "-i", "scene_dense.mvs", "-p", "scene_dense.ply", "-o", "mesh.mvs",
        "--max-threads", str(args.threads), "--target-face-num", "100000")
    run("10_texture_glb", texturer, "-i", "scene_dense.mvs", "-m", "mesh.ply", "-o", "textured.mvs",
        "--export-type", "glb", "--max-texture-size", "2048", "--max-threads", str(args.threads),
        "--global-seam-leveling", "0", "--local-seam-leveling", "0")
    run("11_embed_textures", sys.executable, Path(__file__).with_name("pack_glb.py"),
        folder / "textured.glb", folder / "model.glb")
    report["model"] = validate(folder / "model.glb")
    save_json(folder / "model_validation.json", report["model"])
    report["quality_review"] = "pending visual inspection; no claim of full coverage or metric scale"


def main():
    args = arguments()
    folder = args.output_dir.resolve() if args.output_dir else ROOT / "local_data" / "runs" / args.name
    folder.mkdir(parents=True, exist_ok=False)
    report = {
        "status": "processing", "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "configuration": {key: str(value) if isinstance(value, Path) else value for key, value in vars(args).items()},
        "steps": [], "pipeline": "COLMAP CPU -> OpenMVS CPU -> new textured GLB",
    }
    start = time.monotonic()
    code = 0
    try:
        reconstruct(args, folder, report)
        report["status"] = "completed"
        print(f"New textured GLB validated: {folder / 'model.glb'}", flush=True)
    except (Exception, KeyboardInterrupt) as error:
        report["status"] = "failed"
        report["error"] = str(error) or type(error).__name__
        print(f"FAILED: {report['error']}", file=sys.stderr, flush=True)
        code = 1
    finally:
        report["total_seconds"] = round(time.monotonic() - start, 3)
        report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
        save_json(folder / "report.json", report)
        print(f"Report: {folder / 'report.json'}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
