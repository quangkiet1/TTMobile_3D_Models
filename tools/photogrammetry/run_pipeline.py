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
from PIL import Image

from probe import find_binary, tool_environment
from support import ROOT, ResourceLimitError, clone_database, execute, prepare_images, save_json, sha256
from validate_glb import validate
from mesh_quality import audit as audit_surface
from backend.config import ReconstructionLimits, Settings
from backend.processes import WorkerLock

RECONSTRUCTION_LOCK = ROOT / "local_data" / "reconstruction.lock"


def arguments():
    settings = Settings.from_env()
    limits = settings.reconstruction
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", required=True, type=Path)
    parser.add_argument("--name", default=datetime.now().strftime("scan_%Y%m%d_%H%M%S_%f"))
    parser.add_argument("--output-dir", type=Path, help="New output directory; must not already exist")
    parser.add_argument("--max-side", type=int, default=settings.max_side)
    parser.add_argument("--threads", type=int, default=settings.threads)
    parser.add_argument("--dense-level", type=int, choices=[0, 1, 2], default=1)
    parser.add_argument("--dense-method", choices=["patchmatch", "sgm"], default="patchmatch")
    parser.add_argument("--min-registered-ratio", type=float, default=limits.min_registered_ratio)
    parser.add_argument("--min-sparse-points", type=int, default=limits.min_sparse_points)
    parser.add_argument("--max-reprojection-error", type=float, default=limits.max_reprojection_error)
    parser.add_argument("--memory-mib", type=int, default=limits.memory_mib)
    parser.add_argument("--min-available-mib", type=int, default=limits.minimum_available_mib)
    parser.add_argument("--step-timeout", type=float, default=limits.step_timeout_seconds)
    parser.add_argument("--total-timeout", type=float, default=settings.pipeline_timeout)
    parser.add_argument("--matcher", choices=["exhaustive", "sequential"], default=settings.sfm_pairing)
    parser.add_argument("--feature-matcher", choices=["sift", "sift_lightglue"], default=settings.feature_matcher)
    parser.add_argument('--max-features',type=int,default=settings.sift_max_features)
    parser.add_argument("--camera-model", choices=["SIMPLE_RADIAL", "SIMPLE_PINHOLE", "PINHOLE", "OPENCV"], default="SIMPLE_RADIAL")
    parser.add_argument("--guided-matching", action=argparse.BooleanOptionalAction, default=settings.guided_matching,
                        help="Use geometric guided matching; retains the same sparse acceptance limits")
    parser.add_argument("--reuse-sparse-run", type=Path, help="Read-only camera checkpoint of these exact images; quality gates are rechecked")
    args = parser.parse_args()
    if args.feature_matcher == "sift_lightglue" and args.guided_matching:
        parser.error("SIFT guided matching and LightGlue are separate profiles")
    if not 256 <= args.max_features <= 4096:
        parser.error('Feature limit must be 256..4096')
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.name):
        parser.error("--name must contain only letters, digits, underscores and hyphens (max 80)")
    if not 640 <= args.max_side <= 1600 or not 1 <= args.threads <= 8:
        parser.error("Use --max-side 640..1600 and --threads 1..8 on this CPU setup")
    if not 0.5 <= args.min_registered_ratio <= 1:
        parser.error("--min-registered-ratio must be between 0.5 and 1")
    args.images = args.images.resolve()
    if args.total_timeout <= 0:
        parser.error("Total timeout must be positive")
    try:
        reconstruction_limits(args)
    except ValueError as error:
        parser.error(str(error))
    return args


def reconstruction_limits(args):
    return ReconstructionLimits(memory_mib=args.memory_mib, minimum_available_mib=args.min_available_mib,
                                step_timeout_seconds=args.step_timeout, min_registered_ratio=args.min_registered_ratio,
                                min_sparse_points=args.min_sparse_points, max_reprojection_error=args.max_reprojection_error)


def reuse_sparse_inputs(source, images, output, max_side):
    source=source.resolve()
    if images.resolve()!=source/'images' or output.resolve().is_relative_to(source):
        raise ValueError('Sparse reuse requires the exact source images and a separate new output')
    quality=json.loads((source/'sparse_quality.json').read_text(encoding='utf-8'))
    prior=json.loads((source/'report.json').read_text(encoding='utf-8'))
    if not quality.get('passed') or prior.get('status')=='processing':
        raise ValueError('Source sparse checkpoint has not passed quality or is still active')
    manifest=json.loads((source/'inputs.json').read_text(encoding='utf-8'))
    entries=[item for item in manifest['images'] if 'prepared' in item]
    if not 8<=len(entries)<=80 or len(entries)!=manifest['image_count']:
        raise ValueError('Invalid sparse input count')
    names=set()
    for entry in entries:
        name=entry['prepared']
        if not re.fullmatch(r'[0-9]{4}\.jpg',name) or name in names:
            raise ValueError('Invalid or duplicate prepared filename')
        names.add(name)
        path=images/name
        if sha256(path)!=entry['prepared_sha256']:
            raise ValueError('Image changed since sparse reconstruction')
        with Image.open(path) as frame:
            if max(frame.size)>max_side:raise ValueError('Sparse images exceed current resolution limit')
    if {p.name for p in images.glob('*.jpg')}!=names:
        raise ValueError('Sparse input set changed')
    shutil.copytree(images,output/'images')
    shutil.copytree(source/'sparse',output/'sparse')
    clone_database(source/'database.db',output/'database.db')
    save_json(output/'inputs.json',manifest)
    if (source/'dataset_source.json').is_file():
        shutil.copyfile(source/'dataset_source.json',output/'dataset_source.json')
    save_json(output/'sparse_checkpoint_source.json',{
        'run':str(source),'databaseSha256':sha256(source/'database.db'),
        'sourceSfmConfiguration':prior.get('configuration',prior.get('change',{})),
        'imageHashes':{item['prepared']:item['prepared_sha256'] for item in entries},
        'note':'Reuses real camera poses only; no mesh/GLB copied. Sparse quality is rechecked before OpenMVS.'})
    return manifest


def sparse_quality(folder, registered, image_count, limits):
    """Inspect the chosen single model; never sum disconnected reconstructions."""
    points = []
    for line in (folder / "points3D.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 10 or not all(math.isfinite(float(value)) for value in fields[1:4] + [fields[7]]):
            raise ResourceLimitError("SFM_INVALID_MODEL", "Sparse model contains invalid points or reprojection errors")
        error = float(fields[7])
        if error < 0:
            raise ResourceLimitError("SFM_INVALID_MODEL", "Sparse reprojection error cannot be negative")
        points.append(error)
    mean = sum(points) / len(points) if points else None
    required = max(6, math.ceil(image_count * limits.min_registered_ratio))
    result = {"registered_images": registered, "image_count": image_count, "registered_ratio": registered / image_count,
              "required_registered": required, "sparse_points": len(points), "mean_reprojection_error_px": mean,
              "registration_gate_passed": registered >= required,
              "points_gate_passed": len(points) >= limits.min_sparse_points,
              "reprojection_gate_passed": mean is not None and mean <= limits.max_reprojection_error}
    result["passed"] = all(result[key] for key in ("registration_gate_passed", "points_gate_passed", "reprojection_gate_passed"))
    return result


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
    limits = reconstruction_limits(args)
    start = time.monotonic()
    colmap = find_binary("colmap", "colmap.exe")
    importer = find_binary("openmvs", "InterfaceCOLMAP.exe")
    densifier = find_binary("openmvs", "DensifyPointCloud.exe")
    mesher = find_binary("openmvs", "ReconstructMesh.exe")
    texturer = find_binary("openmvs", "TextureMesh.exe")
    environment = tool_environment()
    for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        environment[variable] = str(args.threads)
    environment["CUDA_VISIBLE_DEVICES"] = ""
    report["toolchain"] = json.loads(Path(__file__).with_name("toolchain.json").read_text())
    report["hardware_snapshot"] = {
        "os": platform.platform(), "logical_cpus": os.cpu_count(),
        "total_ram_GiB": round(psutil.virtual_memory().total / 2**30, 2),
        "available_ram_GiB_at_start": round(psutil.virtual_memory().available / 2**30, 2),
        "free_disk_GiB": round(shutil.disk_usage(folder).free / 2**30, 2),
    }
    if psutil.virtual_memory().available < limits.minimum_available_mib * 2**20:
        raise ResourceLimitError("RECONSTRUCTION_LOW_MEMORY", "Insufficient free RAM for the configured CPU pipeline; close unused applications and retry.")
    if shutil.disk_usage(folder).free < 2 * 2**30:
        raise ResourceLimitError("RECONSTRUCTION_LOW_DISK", "Less than 2 GiB free disk space for reconstruction")
    source_files = [p for p in args.images.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}]
    if not 8 <= len(source_files) <= 80:
        raise ValueError("Reconstruction requires 8..80 input frames; no implicit truncation")
    inputs = (reuse_sparse_inputs(args.reuse_sparse_run, args.images, folder, args.max_side)
              if args.reuse_sparse_run else prepare_images(args.images, folder / "images", args.max_side))
    report["image_count"] = inputs["image_count"]
    if (args.images / "source.json").exists():
        shutil.copyfile(args.images / "source.json", folder / "dataset_source.json")
    save_json(folder / "report.json", report)
    print(f"Prepared {inputs['image_count']} images, max side {args.max_side}, threads {args.threads}", flush=True)

    def run(name, executable, *options):
        remaining = args.total_timeout - (time.monotonic() - start)
        if remaining <= 0:
            raise ResourceLimitError("RECONSTRUCTION_TIMEOUT", "Total reconstruction timeout reached")
        execute(name, [executable, *options], folder, environment, report,
                timeout=min(limits.step_timeout_seconds, remaining), limits=limits)

    database = folder / "database.db"
    sparse = folder / "sparse"
    if not args.reuse_sparse_run:
        feature_help = colmap_options(colmap, "feature_extractor", environment, folder)
        matching_command = args.matcher + "_matcher"
        matching_help = colmap_options(colmap, matching_command, environment, folder)
        gpu_extract = select_flag(feature_help, "--FeatureExtraction.use_gpu", "--SiftExtraction.use_gpu")
        threads_extract = select_flag(feature_help, "--FeatureExtraction.num_threads", "--SiftExtraction.num_threads")
        gpu_match = select_flag(matching_help, "--FeatureMatching.use_gpu", "--SiftMatching.use_gpu")
        threads_match = select_flag(matching_help, "--FeatureMatching.num_threads", "--SiftMatching.num_threads")
        guided_options = ([select_flag(matching_help, "--FeatureMatching.guided_matching", "--SiftMatching.guided_matching"), "1"]
                          if args.guided_matching else [])
        if args.feature_matcher == "sift_lightglue":
            from diagnose_learned import verified_model
            try:
                model = verified_model("sift-lightglue.onnx")
            except (ValueError, OSError) as error:
                raise ResourceLimitError("FEATURE_MODEL_MISSING", str(error)) from None
            guided_options = [select_flag(matching_help, "--FeatureMatching.type"), "SIFT_LIGHTGLUE",
                              select_flag(matching_help, "--SiftMatching.lightglue_model_path"), model]
            report["feature_matching"] = {"type": "SIFT_LIGHTGLUE", "model_sha256": sha256(model), "cpu": True}
        shared_camera = "1" if inputs["all_same_dimensions"] and inputs.get('all_same_camera_metadata', True) else "0"
        run("01_features", colmap, "feature_extractor",
            "--database_path", database, "--image_path", folder / "images",
            "--ImageReader.camera_model", args.camera_model,
            "--ImageReader.single_camera", shared_camera,
            gpu_extract, "0", threads_extract, str(args.threads),
            "--SiftExtraction.max_num_features", str(args.max_features))
        run("02_matching", colmap, matching_command, "--database_path", database,
            gpu_match, "0", threads_match, str(args.threads), *guided_options)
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
        report["sparse_models"] = []
        raise ResourceLimitError("SFM_NO_MODEL", "SfM produced no registered model. Check overlap, focus, surface texture and lighting.")
    report["sparse_models"] = [{"model": model.name, "registered_images": count} for count, model in candidates]
    registered, chosen = max(candidates, key=lambda item: item[0])
    report["registered_images"] = registered
    report["registered_ratio"] = registered / inputs["image_count"]
    text_model = folder / "sparse_text"
    text_model.mkdir()
    run("04_sparse_export", colmap, "model_converter", "--input_path", chosen,
        "--output_path", text_model, "--output_type", "TXT")
    quality = sparse_quality(text_model, registered, inputs["image_count"], limits)
    report.update(sparse_quality=quality, sparse_points=quality["sparse_points"])
    save_json(folder / "sparse_quality.json", quality)
    save_json(folder / "report.json", report)
    if not quality["passed"]:
        raise ResourceLimitError("SFM_QUALITY_FAILED", f"Sparse quality rejected: {registered}/{inputs['image_count']} cameras registered; require {quality['required_registered']}; {quality['sparse_points']} points; mean reprojection error {quality['mean_reprojection_error_px']}. See sparse_quality.json.")
    run("05_undistort", colmap, "image_undistorter", "--image_path", folder / "images",
        "--input_path", chosen, "--output_path", folder / "dense", "--output_type", "COLMAP",
        "--max_image_size", str(args.max_side), "--num_threads", str(args.threads))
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
        folder / "textured.glb", folder / "model_unoriented.glb")
    run("12_orient", sys.executable, Path(__file__).with_name("orient_glb.py"),
        folder / "model_unoriented.glb", text_model / "images.txt", folder / "model.glb")
    if (folder / "model.glb").stat().st_size > 100 * 1024**2:
        raise ResourceLimitError("MODEL_TOO_LARGE", "GLB exceeds the Android library limit of 100 MiB")
    report["model"] = validate(folder / "model.glb", require_embedded=True)
    save_json(folder / "model_validation.json", report["model"])
    report["surface_quality"] = audit_surface(folder / "model.glb")
    save_json(folder / "surface_quality.json", report["surface_quality"])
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
        RECONSTRUCTION_LOCK.parent.mkdir(parents=True, exist_ok=True)
        lease = WorkerLock(RECONSTRUCTION_LOCK)
        try:
            lease.__enter__()
        except RuntimeError:
            raise ResourceLimitError("RECONSTRUCTION_BUSY", "Another CPU reconstruction is already running on this PC. Keep one real worker and retry in a new job.") from None
        try:
            reconstruct(args, folder, report)
        finally:
            lease.__exit__(None, None, None)
        report["status"] = "completed"
        print(f"New textured GLB validated: {folder / 'model.glb'}", flush=True)
    except (Exception, KeyboardInterrupt) as error:
        report["status"] = "failed"
        report["error"] = str(error) or type(error).__name__
        report["error_code"] = getattr(error, "code", "RECONSTRUCTION_TIMEOUT" if isinstance(error, TimeoutError) else "PIPELINE_FAILED")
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
