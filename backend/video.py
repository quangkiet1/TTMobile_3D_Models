"""Bounded video preprocessing. Run in the worker's killable native process tree."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import time

import cv2
import imageio_ffmpeg
import numpy as np


class VideoError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def describe(frame, sift):
    """Central ROI is a framing aid, NOT automatic foreground segmentation."""
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    scale = min(1, 640 / max(gray.shape))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    roi = gray[int(h*.1):int(h*.9), int(w*.1):int(w*.9)]
    smooth = cv2.GaussianBlur(roi, (3, 3), .8)
    sharpness = float(cv2.Laplacian(smooth, cv2.CV_32F).var())
    points, descriptors = sift.detectAndCompute(smooth, None)
    return {"sharpness": round(sharpness, 3), "meanBrightness": round(float(roi.mean()), 3),
            "clippedFraction": round(float(((roi < 8) | (roi > 247)).mean()), 3),
            "keypoints": len(points), "_points": np.float32([p.pt for p in points]),
            "_descriptors": descriptors, "_area": roi.size}


def correspondence(first, second):
    a, b = first["_descriptors"], second["_descriptors"]
    if a is None or b is None or len(a) < 12 or len(b) < 12:
        return {"inliers": 0, "motionPixels": 0., "spread": 0.}
    pairs = cv2.BFMatcher().knnMatch(a, b, k=2)
    good = [p[0] for p in pairs if len(p)==2 and p[0].distance < .75*p[1].distance]
    if len(good) < 12:
        return {"inliers": 0, "motionPixels": 0., "spread": 0.}
    x = first["_points"][[p.queryIdx for p in good]]
    y = second["_points"][[p.trainIdx for p in good]]
    _, mask = cv2.findHomography(x, y, cv2.RANSAC, 3.)
    if mask is None:
        return {"inliers": 0, "motionPixels": 0., "spread": 0.}
    keep = mask.ravel().astype(bool)
    points = y[keep]
    spread = float(np.ptp(points[:,0])*np.ptp(points[:,1])/second["_area"]) if len(points)>1 else 0.
    motion = float(np.median(np.linalg.norm(x[keep]-y[keep], axis=1))) if keep.any() else 0.
    return {"inliers": int(keep.sum()), "motionPixels": round(motion, 3), "spread": round(spread, 4)}


def choose(candidates, duration, maximum=60, minimum=12):
    """Retain temporally distributed, sharp and connected candidates; never invent missing views."""
    if not candidates:
        raise VideoError("VIDEO_NO_FRAMES", "Video không có khung hình đọc được.")
    threshold = max(6., float(np.percentile([p["sharpness"] for p in candidates], 25))*.5)
    buckets = {}
    for p in candidates:
        p["selected"] = False
        p["reason"] = "quality_or_exposure"
        if p["sharpness"] < threshold or p["keypoints"] < 24 or not 15 < p["meanBrightness"] < 240 or p["clippedFraction"] > .65:
            continue
        p["reason"] = "lower_quality_in_time_bin"
        bucket = min(maximum-1, int(p["sampleTimeSeconds"] / max(duration, .001) * maximum))
        buckets.setdefault(bucket, []).append(p)
    selected = []
    for bucket in sorted(buckets):
        for candidate in sorted(buckets[bucket], key=lambda p:p["sharpness"], reverse=True):
            if selected:
                match = correspondence(selected[-1], candidate)
                candidate["previousFrameMatch"] = match
                if match["inliers"] < 12 or match["spread"] < .03:
                    candidate["reason"] = "insufficient_correspondence"
                    continue
                if match["motionPixels"] < 2.5:
                    candidate["reason"] = "near_duplicate_view"
                    continue
                if candidate["sampleTimeSeconds"] - selected[-1]["sampleTimeSeconds"] > 3.:
                    raise VideoError("VIDEO_OVERLAP_GAP", "Video có đoạn dài không nối được góc nhìn rõ. Hãy giữ vật đứng yên và đi chậm hơn.")
            candidate["selected"] = True
            candidate["reason"] = "selected"
            selected.append(candidate)
            break
    if len(selected) < minimum:
        raise VideoError("VIDEO_INSUFFICIENT_VIEWS", f"Chỉ chọn được {len(selected)} khung khác góc có tương ứng; cần ít nhất {minimum}. Video có thể đứng một chỗ, mờ, thiếu chi tiết hoặc không đủ chồng lấp.")
    # A short usable fragment must not masquerade as successful coverage of the full recording.
    if duration > 6 and selected[-1]["sampleTimeSeconds"] - selected[0]["sampleTimeSeconds"] < duration*.6:
        raise VideoError("VIDEO_POOR_COVERAGE", "Chỉ một đoạn ngắn của video dùng được; chưa đủ phủ góc nhìn.")
    return selected, threshold


def extract(folder, *, max_seconds=60, maximum=60, max_side=1280):
    started = time.monotonic()
    cv2.setNumThreads(2)
    cv2.setRNGSeed(0)
    report_path = folder / "video_report.json"
    report = {"status": "processing", "stage": "extracting_video", "source": "video", "candidateCount": 0,
              "selectedCount": 0, "roi": "central 80% rectangle, not foreground segmentation",
              "sampleTimelineFps": 3, "selected": [], "candidates": []}
    save(report_path, report)
    manifest = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
    source = folder / "source.video"
    with source.open("rb") as stream:
        fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
    if fingerprint != manifest["video"]["sha256"]:
        raise VideoError("VIDEO_CHANGED", "Video đã thay đổi sau khi nhận; không xử lý dữ liệu không khớp hash.")
    candidate_dir = folder / "video_candidates"
    candidate_dir.mkdir(exist_ok=False)
    frames = imageio_ffmpeg.read_frames(str(source), input_params=["-protocol_whitelist", "file,pipe", "-threads", "2"],
        output_params=["-vf", f"fps=3:start_time=0,scale={max_side}:{max_side}:force_original_aspect_ratio=decrease:force_divisible_by=2",
                       "-filter_threads", "2", "-threads", "2", "-t", str(max_seconds+1)])
    candidates = []
    try:
        metadata = next(frames)
        duration = float(metadata.get("duration", 0))
        sw, sh = metadata["source_size"]
        w, h = metadata["size"]
        if not math.isfinite(duration) or not 1 <= duration <= max_seconds + .05 or min(sw, sh) < 320 or sw*sh > 3840*2160 or min(w,h)<320:
            raise VideoError("VIDEO_LIMITS", f"Video cần 1–{max_seconds} giây, cạnh ngắn ≥320 px, tối đa 4K; nên quay 1080p.")
        report["metadata"] = metadata
        save(report_path, report)
        sift = cv2.SIFT_create(nfeatures=1400)
        for number, raw in enumerate(frames):
            if number >= max_seconds*3+1:
                raise VideoError("VIDEO_LIMITS", "Video vượt giới hạn thời lượng giải mã.")
            frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            info = describe(frame, sift)
            path = candidate_dir / f"{number:04d}.jpg"
            if not cv2.imwrite(str(path), cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 95]):
                raise OSError("Could not save candidate frame")
            info.update({"file": path.name, "sampleTimeSeconds": round(number/3, 6)})
            candidates.append(info)
            report["candidateCount"] = len(candidates)
            if number % 9 == 0:
                save(report_path, report)
        report["stage"] = "selecting_frames"
        save(report_path, report)
        selected, threshold = choose(candidates, duration, maximum=maximum)
        images = folder / "images"
        images.mkdir(exist_ok=False)
        image_manifest = []
        for number, frame in enumerate(selected, 1):
            target = images / f"{number:04d}.jpg"
            shutil.copyfile(candidate_dir / frame["file"], target)
            with target.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            image_manifest.append({"file": target.name, "candidate": frame["file"], "sha256": digest,
                "bytes": target.stat().st_size, "width": w, "height": h, "sampleTimeSeconds": frame["sampleTimeSeconds"]})
        report.update({"status": "completed", "stage": "frames_ready", "selectedCount": len(selected),
                       "selected": image_manifest, "relativeSharpnessThreshold": threshold,
                       "firstLastMatch": correspondence(selected[0], selected[-1]),
                       "warning": "Selection does not prove object-only matches, camera registration, full orbit or valid geometry."})
        manifest["images"] = image_manifest
        save(folder / "inputs.json", manifest)
        return report
    finally:
        frames.close()
        report["candidates"] = [{k:v for k,v in frame.items() if not k.startswith("_")} for frame in candidates]
        report["seconds"] = round(time.monotonic()-started, 3)
        save(report_path, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--max-seconds", type=int, default=60)
    parser.add_argument("--max-frames", type=int, default=60)
    parser.add_argument("--max-side", type=int, default=1280)
    args = parser.parse_args()
    try:
        extract(args.folder, max_seconds=args.max_seconds, maximum=args.max_frames, max_side=args.max_side)
        return 0
    except Exception as error:
        path = args.folder / "video_report.json"
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            report = {}
        report.update({"status": "failed", "error": {"code": error.code if isinstance(error, VideoError) else "INVALID_VIDEO",
                       "message": str(error) if isinstance(error, VideoError) else "Không giải mã/chọn được khung hình video; xem video.log trên máy chủ."}})
        save(path, report)
        print(str(error), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
