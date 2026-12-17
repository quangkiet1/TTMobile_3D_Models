"""Bounded video preprocessing. Run in the worker's killable native process tree."""
import argparse
from collections import Counter
from dataclasses import asdict, replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

import cv2
import imageio_ffmpeg
import numpy as np
import psutil

from .config import Settings, VideoQuality
from .processes import NativeJob, kill_recorded, process_snapshot
from .video_probe import ProbeError, inspect_video


class VideoError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    # Windows readers/antivirus may briefly hold the destination without delete
    # sharing. Keep the previous complete report and retry a bounded interval.
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt==9:
                raise
            time.sleep(min(.01 * 2**attempt,.2))


def describe(frame, sift, quality=VideoQuality()):
    """Central ROI is a framing aid, NOT automatic foreground segmentation."""
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)
    scale = min(1, quality.analysis_side / max(gray.shape))
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    roi = gray[int(h*.1):int(h*.9), int(w*.1):int(w*.9)]
    smooth = cv2.GaussianBlur(roi, (3, 3), .8)
    sharpness = float(cv2.Laplacian(smooth, cv2.CV_32F).var())
    points, descriptors = sift.detectAndCompute(smooth, None)
    return {"sharpness": round(sharpness, 3), "meanBrightness": round(float(roi.mean()), 3),
            "clippedFraction": round(float(((roi < 8) | (roi > 247)).mean()), 3),
            "keypoints": len(points), "_points": np.float32([p.pt for p in points]),
            "_descriptors": descriptors, "_area": roi.size,
            "_thumbnail": cv2.resize(roi, (64, 64), interpolation=cv2.INTER_AREA)}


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


def quality_candidates(candidates, duration, maximum, quality):
    if not candidates:
        raise VideoError("VIDEO_NO_FRAMES", "Video không có khung hình đọc được.")
    threshold = max(quality.sharpness_floor, float(np.percentile(
        [p["sharpness"] for p in candidates], quality.sharpness_percentile)) * quality.sharpness_fraction)
    good = []
    for p in candidates:
        for key in ("previousFrameMatch", "bestPreviousMatch", "incomingMatches", "duplicateOf"):
            p.pop(key, None)
        p.update(selected=False, reason="not_in_selected_path")
        reasons = []
        if p["sharpness"] < threshold:
            reasons.append("blurred")
        if p["keypoints"] < quality.min_keypoints:
            reasons.append("few_features")
        if not quality.min_brightness < p["meanBrightness"] < quality.max_brightness:
            reasons.append("too_dark_or_bright")
        if p["clippedFraction"] > quality.max_clipped_fraction:
            reasons.append("clipped_exposure")
        p["qualityReasons"] = reasons
        p["timeBin"] = min(maximum - 1, int(p["sampleTimeSeconds"] / duration * maximum))
        if reasons:
            p["reason"] = reasons[0]
        else:
            duplicate = next((earlier for earlier in good if "_thumbnail" in p and "_thumbnail" in earlier
                              and cv2.norm(p["_thumbnail"], earlier["_thumbnail"], cv2.NORM_L1) / p["_thumbnail"].size
                              <= quality.duplicate_thumbnail_difference), None)
            if duplicate is not None:
                p.update(reason="near_duplicate_frame", duplicateOf=duplicate["file"])
            else:
                good.append(p)
    return good, threshold


def choose_timeline(candidates, duration, maximum=60, minimum=30, *, check=lambda: None, quality=VideoQuality()):
    """Keep quality views throughout the clip; native SfM must verify overlap.

    This opt-in profile avoids discarding a whole segment solely because the
    cheap SIFT homography chain could not bridge it. It makes no pose claim.
    """
    good, threshold=quality_candidates(candidates,duration,maximum,quality)
    if not good:
        raise VideoError("VIDEO_QUALITY", "Không có khung đủ rõ và đủ chi tiết để ghép camera.")
    buckets={}
    for frame in good:
        check();frame["reason"]="lower_quality_in_time_bin"
        buckets.setdefault(frame["timeBin"],[]).append(frame)
    selected=[]
    for key in sorted(buckets):
        frame=max(buckets[key],key=lambda item:item["sharpness"])
        frame.update(selected=True,reason="selected");selected.append(frame)
    if len(selected)<minimum:
        raise VideoError("VIDEO_INSUFFICIENT_VIEWS", f"Chỉ chọn được {len(selected)} khung rõ và khác nhau; cần ít nhất {minimum}. Video có thể tĩnh, mờ hoặc thiếu chi tiết.")
    if selected[-1]["sampleTimeSeconds"]-selected[0]["sampleTimeSeconds"] < duration*quality.min_timeline_fraction:
        raise VideoError("VIDEO_POOR_COVERAGE", "Các khung rõ chỉ tập trung trong một đoạn ngắn của video.")
    return selected,threshold


def choose(candidates, duration, maximum=40, minimum=30, *, check=lambda: None, quality=VideoQuality()):
    """Find a connected temporal path instead of getting stuck on one greedy choice.

    At most one frame per time bin. Edges are bounded to three seconds, so this
    remains small (<=360 candidates). Homography only measures 2D correspondence.
    """
    good, threshold = quality_candidates(candidates, duration, maximum, quality)
    # state[i][length] = (first time, sum sharpness, path indices, edge metrics).
    # Earliest start dominates coverage for a fixed endpoint and length.
    states = []
    for i, current in enumerate(good):
        check()
        states.append({1: (current["sampleTimeSeconds"], current["sharpness"], [i], [])})
        best_match = None
        connected = False
        current["incomingMatches"] = []
        for j in range(i - 1, -1, -1):
            previous = good[j]
            if current["sampleTimeSeconds"] - previous["sampleTimeSeconds"] > quality.max_gap_seconds:
                break
            if previous["timeBin"] == current["timeBin"]:
                continue
            check()
            match = correspondence(previous, current)
            accepted = (match["inliers"] >= quality.min_inliers and match["spread"] >= quality.min_spread
                        and match["motionPixels"] >= quality.min_motion_pixels)
            current["incomingMatches"].append({"from": previous["file"], **match, "accepted": accepted})
            if best_match is None or (match["inliers"], match["spread"]) > (best_match["inliers"], best_match["spread"]):
                best_match = match
            if not accepted:
                continue
            connected = True
            for length, (start, score, path, edges) in states[j].items():
                if length >= maximum:
                    continue
                old = states[i].get(length + 1)
                new_score = score + current["sharpness"]
                if old is None or (start, -new_score) < (old[0], -old[1]):
                    states[i][length + 1] = (start, new_score, path + [i], edges + [match])
        if best_match:
            current["bestPreviousMatch"] = best_match
            if not connected:
                current["reason"] = ("near_duplicate_view" if best_match["inliers"] >= quality.min_inliers
                                     and best_match["spread"] >= quality.min_spread
                                     and best_match["motionPixels"] < quality.min_motion_pixels
                                     else "insufficient_correspondence")
    paths = []
    for i, lengths in enumerate(states):
        for length, state in lengths.items():
            span = good[i]["sampleTimeSeconds"] - state[0]
            valid = length >= minimum and span >= duration * quality.min_timeline_fraction
            paths.append(((valid, length, span, state[1]), state))
    if not paths:
        raise VideoError("VIDEO_QUALITY", "Không có khung đủ rõ và đủ chi tiết. Hãy tăng ánh sáng, lấy nét và giữ máy ổn định.")
    _, state = max(paths, key=lambda item: item[0])
    selected = [good[i] for i in state[2]]
    for number, p in enumerate(selected):
        p.update(selected=True, reason="selected")
        if number:
            p["previousFrameMatch"] = state[3][number - 1]
    if len(selected) < minimum:
        raise VideoError("VIDEO_INSUFFICIENT_VIEWS", f"Chỉ chọn được {len(selected)} khung khác góc có tương ứng; cần ít nhất {minimum}. Giữ vật đứng yên, đi chậm quanh vật, tránh bề mặt trơn/bóng và giữ chồng lấp giữa các góc.")
    if selected[-1]["sampleTimeSeconds"] - selected[0]["sampleTimeSeconds"] < duration * quality.min_timeline_fraction:
        raise VideoError("VIDEO_POOR_COVERAGE", "Chỉ một đoạn ngắn của video dùng được; hãy giữ vật trong khung, lấy nét liên tục và đi chậm quanh vật.")
    return selected, threshold


class Budget:
    def __init__(self, settings):
        self.settings = settings
        self.started = time.monotonic()
        self.peak = 0
        self.last_memory_sample = float("-inf")

    def check(self):
        now = time.monotonic()
        if now - self.started > self.settings.video_timeout:
            raise VideoError("VIDEO_TIMEOUT", "Tiền xử lý video quá thời gian; thử clip ngắn hơn hoặc đóng bớt ứng dụng trên PC.")
        # Enumerating a Windows process tree on every graph edge is expensive.
        # Deadline checks stay immediate; sampled RSS is checked at most 5 Hz.
        if now - self.last_memory_sample < .2:
            return
        self.last_memory_sample = now
        parent = psutil.Process()
        total = 0
        for process in [parent, *parent.children(recursive=True)]:
            try:
                total += process.memory_info().rss
            except psutil.Error:
                pass
        self.peak = max(self.peak, total)
        if total > self.settings.video_memory_mib * 1024**2:
            raise VideoError("VIDEO_MEMORY_LIMIT", "Tiền xử lý vượt ngân sách RAM; giảm cạnh ảnh/số khung lấy mẫu hoặc đóng bớt ứng dụng trên PC.")


def decode_candidates(folder, source, settings, report, budget):
    # ffmpeg's autorotation is retained; min(iw/ih,limit) prevents upscaling.
    scale = (f"fps={settings.video_sample_fps}:start_time=0,"
             f"scale='min(iw,{settings.max_side})':'min(ih,{settings.max_side})':"
             "force_original_aspect_ratio=decrease:force_divisible_by=2")
    candidate_limit = settings.max_video_seconds * settings.video_sample_fps + 1
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-loglevel", "error",
               "-protocol_whitelist", "file,pipe", "-threads", str(settings.threads), "-i", str(source),
               "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", scale, "-filter_threads", str(settings.threads),
               "-threads", str(settings.threads), "-t", str(settings.max_video_seconds + .1),
               "-frames:v", str(candidate_limit), "-q:v", "2", "-start_number", "0", "-n",
               str(folder / "video_candidates" / "%04d.jpg")]
    report["ffmpegCommand"] = command
    save(folder / "ffmpeg_command.json", {"argv": command, "shell": False})
    save(folder / "video_report.json", report)
    process = None
    job = NativeJob()
    try:
        with (folder / "ffmpeg.log").open("xb") as log:
            process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=log,
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                       start_new_session=os.name != "nt")
            job.attach(process.pid)
            while process.poll() is None:
                budget.check()
                time.sleep(.1)
            report["ffmpegExitCode"] = process.returncode
            budget.check()
            if process.returncode:
                raise VideoError("INVALID_VIDEO", "FFmpeg không giải mã được video; xem ffmpeg.log trên PC. Hãy dùng video gốc MP4 1080p.")
    finally:
        try:
            if process is not None and process.poll() is None:
                kill_recorded(process_snapshot(process.pid))
                process.wait(timeout=10)
                report["ffmpegExitCode"] = process.returncode
        finally:
            job.close()


def extract(folder, *, settings=None, max_seconds=None, maximum=None, minimum=None, max_side=None, threads=None):
    """Select frames only. A successful report never means a GLB was reconstructed."""
    folder = Path(folder).resolve()
    report_path = folder / "video_report.json"
    if any((folder / name).exists() for name in ("video_report.json", "video_candidates", "images", "images_tmp", "ffmpeg.log", "ffmpeg_command.json")):
        raise VideoError("VIDEO_OUTPUT_EXISTS", "Thư mục đã có kết quả tiền xử lý; hãy tạo thư mục job mới để giữ bằng chứng cũ.")
    settings = settings or Settings.from_env()
    overrides = {key: value for key, value in {"max_video_seconds": max_seconds, "max_video_frames": maximum,
        "min_video_frames": minimum, "max_side": max_side, "threads": threads}.items() if value is not None}
    settings = replace(settings, **overrides)
    quality = VideoQuality()
    budget = Budget(settings)
    cv2.setNumThreads(settings.threads)
    cv2.setRNGSeed(0)
    report = {"status": "processing", "stage": "extracting_video", "source": "video", "outputKind": "selected_frames",
              "selectionMode": settings.video_selection,
              "candidateCount": 0, "selectedCount": 0, "provisionalSelectedCount": 0,
              "roi": "central 80% rectangle, not foreground segmentation", "sampleTimelineFps": settings.video_sample_fps,
              "reconstructionStatus": "not_run", "cameraRegistrationVerified": False, "fullOrbitVerified": False,
              "configuration": {key: getattr(settings, key) for key in ("max_video_frames", "min_video_frames", "max_side",
                  "threads", "video_sample_fps", "min_video_seconds", "max_video_seconds", "video_timeout", "video_memory_mib", "video_selection")},
              "qualityThresholds": asdict(quality), "selected": [], "candidates": []}
    candidates = []
    temporary_images = None
    save(report_path, report)
    try:
        if settings.min_video_frames > settings.max_video_frames or settings.max_side > 1600:
            raise VideoError("VIDEO_CONFIGURATION", "Cần min frames ≤ max frames ≤80 và cạnh dài ≤1600 px.")
        manifest = json.loads((folder / "inputs.json").read_text(encoding="utf-8"))
        source = folder / "source.video"
        with source.open("rb") as stream:
            fingerprint = hashlib.file_digest(stream, "sha256").hexdigest()
        report["sourceSha256"] = fingerprint
        report["sourceBytes"] = source.stat().st_size
        if fingerprint != manifest["video"]["sha256"]:
            raise VideoError("VIDEO_CHANGED", "Video đã thay đổi sau khi nhận; không xử lý dữ liệu không khớp hash.")
        if source.stat().st_size > settings.max_video_bytes:
            raise VideoError("VIDEO_LIMITS", "Video vượt giới hạn dung lượng cấu hình.")
        budget.check()
        probe_settings = replace(settings, video_probe_timeout=min(settings.video_probe_timeout, settings.video_timeout))
        try:
            metadata = inspect_video(source, probe_settings)
        except ProbeError as error:
            code = "VIDEO_LIMITS" if error.code in {"VIDEO_DURATION", "VIDEO_RESOLUTION"} else error.code
            raise VideoError(code, str(error)) from None
        report["metadata"] = metadata
        duration = metadata["durationSeconds"]
        if duration < settings.min_video_seconds:
            raise VideoError("VIDEO_TOO_SHORT", f"Video chỉ dài {duration:.2f} giây; cần ít nhất {settings.min_video_seconds:g} giây, nên quay chậm 25–45 giây quanh vật đứng yên.")
        candidate_dir = folder / "video_candidates"
        candidate_dir.mkdir()
        decode_candidates(folder, source, settings, report, budget)
        paths = sorted(candidate_dir.glob("*.jpg"))
        if not paths:
            raise VideoError("VIDEO_NO_FRAMES", "FFmpeg không xuất được khung hình nào.")
        if len(paths) > settings.max_video_seconds * settings.video_sample_fps:
            raise VideoError("VIDEO_LIMITS", "Số khung giải mã vượt giới hạn thời lượng.")
        sift = cv2.SIFT_create(nfeatures=quality.sift_features)
        dimensions = set()
        for number, path in enumerate(paths):
            budget.check()
            frame = cv2.imread(str(path))
            if frame is None:
                raise VideoError("INVALID_VIDEO", "Không đọc được khung hình FFmpeg đã xuất.")
            h, w = frame.shape[:2]
            if max(w, h) > settings.max_side or min(w, h) < 320:
                raise VideoError("VIDEO_LIMITS", "Kích thước khung hình không phù hợp; cạnh ngắn cần ≥320 px.")
            dimensions.add((w, h))
            info = describe(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), sift, quality)
            info.update(file=path.name, sampleTimeSeconds=round(number / settings.video_sample_fps, 6), width=w, height=h)
            candidates.append(info)
        if len(dimensions) != 1:
            raise VideoError("VIDEO_DIMENSIONS_CHANGED", "Kích thước khung hình thay đổi trong video; hãy quay lại bằng một chế độ camera cố định.")
        report["frameDimensions"] = list(next(iter(dimensions)))
        report["stage"] = "selecting_frames"
        report["candidateCount"] = len(candidates)
        report["relativeSharpnessThreshold"] = max(quality.sharpness_floor, float(np.percentile(
            [p["sharpness"] for p in candidates], quality.sharpness_percentile)) * quality.sharpness_fraction)
        save(report_path, report)
        selector=choose_timeline if settings.video_selection=="quality_timeline" else choose
        selected, threshold = selector(candidates, duration, maximum=settings.max_video_frames,
                                     minimum=settings.min_video_frames, check=budget.check, quality=quality)
        temporary_images = folder / "images_tmp"
        temporary_images.mkdir()
        image_manifest = []
        for number, frame in enumerate(selected, 1):
            budget.check()
            target = temporary_images / f"{number:04d}.jpg"
            shutil.copyfile(candidate_dir / frame["file"], target)
            with target.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            image_manifest.append({"file": target.name, "candidate": frame["file"], "sha256": digest,
                "bytes": target.stat().st_size, "width": frame["width"], "height": frame["height"],
                "sampleTimeSeconds": frame["sampleTimeSeconds"]})
        with source.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != fingerprint:
                raise VideoError("VIDEO_CHANGED", "Video gốc thay đổi trong lúc xử lý; không công bố khung hình.")
        temporary_images.rename(folder / "images")
        temporary_images = None
        manifest["images"] = image_manifest
        save(folder / "inputs.json", manifest)
        report.update(status="completed", stage="frames_ready", selectedCount=len(selected), selected=image_manifest,
                      relativeSharpnessThreshold=threshold, firstLastMatch=correspondence(selected[0], selected[-1]),
                      warning=("Quality timeline does not verify connected 2D overlap. Native SfM registration is mandatory before dense reconstruction."
                               if settings.video_selection=="quality_timeline" else
                               "2D selection does not prove object-only matches, camera registration, full orbit or valid geometry."))
        return report
    except Exception as error:
        failure = error if isinstance(error, VideoError) else VideoError("INVALID_VIDEO", "Không đọc/chọn được khung hình; kiểm tra video và các log trên PC.")
        report.update(status="failed", error={"code": failure.code, "message": str(failure)})
        raise failure from None
    finally:
        if temporary_images is not None:
            shutil.rmtree(temporary_images)
        report["candidates"] = [{k: v for k, v in frame.items() if not k.startswith("_")} for frame in candidates]
        report["candidateCount"] = len(candidates)
        provisional = [p for p in candidates if p.get("selected")]
        report["provisionalSelectedCount"] = len(provisional)
        report["rejectionReasons"] = dict(Counter(p.get("reason", "not_evaluated") for p in candidates if not p.get("selected")))
        report["selectedSpanSeconds"] = round(provisional[-1]["sampleTimeSeconds"] - provisional[0]["sampleTimeSeconds"], 6) if provisional else 0
        report["peakTreeRssMiB"] = round(budget.peak / 1024**2, 2)
        report["seconds"] = round(time.monotonic() - budget.started, 3)
        save(report_path, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--selection",choices=["connected","quality_timeline"])
    for name, kind in (("max-seconds", int), ("min-seconds", float), ("max-frames", int), ("min-frames", int),
                       ("max-side", int), ("threads", int), ("sample-fps", int), ("timeout", float), ("memory-mib", int)):
        parser.add_argument("--" + name, type=kind)
    args = parser.parse_args()
    mapping = {"max_seconds": "max_video_seconds", "min_seconds": "min_video_seconds", "max_frames": "max_video_frames",
               "min_frames": "min_video_frames", "max_side": "max_side", "threads": "threads",
               "sample_fps": "video_sample_fps", "timeout": "video_timeout", "memory_mib": "video_memory_mib", "selection":"video_selection"}
    try:
        settings = replace(Settings.from_env(), **{target: getattr(args, name) for name, target in mapping.items() if getattr(args, name) is not None})
        report = extract(args.folder, settings=settings)
        print(f"frames_ready: {report['selectedCount']} frames; reconstruction not run", flush=True)
        return 0
    except (VideoError, ValueError) as error:
        print(f"{error.code if isinstance(error, VideoError) else 'VIDEO_CONFIGURATION'}: {error}", flush=True)
        return 1
    except OSError:
        print("VIDEO_STORAGE_ERROR: Cannot persist the preprocessing report on PC; original video is preserved.",flush=True)
        return 74


if __name__ == "__main__":
    raise SystemExit(main())


