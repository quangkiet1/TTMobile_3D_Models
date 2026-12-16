"""Bounded upload validation only; does not select reconstruction frames or build 3D."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from .config import ROOT
from .processes import NativeJob, kill_recorded, process_snapshot


class ProbeError(ValueError):
    def __init__(self, code, message, status=422):
        super().__init__(message)
        self.code = code
        self.status = status


def inspect_video(path, settings):
    """Run decoder outside API process, with deadline and child-process cleanup."""
    command = [sys.executable, "-u", "-m", "backend.video_probe", "--path", str(path),
               "--max-seconds", str(settings.max_video_seconds)]
    process = None
    job = NativeJob()
    try:
        process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                   start_new_session=os.name != "nt")
        job.attach(process.pid)
        try:
            raw, _ = process.communicate(timeout=settings.video_probe_timeout)
        except subprocess.TimeoutExpired:
            raise ProbeError("VIDEO_PROBE_TIMEOUT", "Kiểm tra video quá lâu. Hãy chọn clip ngắn hơn hoặc thử lại.") from None
        try:
            reply = json.loads(raw)
        except (ValueError, UnicodeError):
            raise ProbeError("VIDEO_PROBE_UNAVAILABLE", "Không chạy được công cụ kiểm tra video trên PC.", 503) from None
        if process.returncode or not reply.get("ok"):
            raise ProbeError(reply.get("code", "INVALID_VIDEO"), reply.get("message", "Video hỏng hoặc không có hình ảnh đọc được."),
                             reply.get("status", 422))
        return reply["metadata"]
    finally:
        try:
            if process is not None and process.poll() is None:
                kill_recorded(process_snapshot(process.pid))
                process.wait(timeout=10)
        finally:
            job.close()


def decode_metadata(path, maximum):
    import imageio_ffmpeg
    try:
        executable = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if not executable.is_file():
            raise FileNotFoundError()
    except (OSError, RuntimeError):
        raise ProbeError("VIDEO_PROBE_UNAVAILABLE", "Máy chủ chưa có FFmpeg khả dụng; kiểm tra cấu hình PC.", 503) from None
    frames = imageio_ffmpeg.read_frames(str(path),
        input_params=["-protocol_whitelist", "file,pipe", "-threads", "1"],
        output_params=["-map", "0:v:0", "-an", "-sn", "-dn", "-frames:v", "1",
                       "-vf", "scale=64:64:force_original_aspect_ratio=decrease:force_divisible_by=2",
                       "-filter_threads", "1", "-threads", "1"])
    try:
        meta = next(frames)
        duration = float(meta.get("duration", 0))
        width, height = meta["source_size"]
        if not math.isfinite(duration) or not 1 <= duration <= maximum + .05:
            raise ProbeError("VIDEO_DURATION", f"Video cần từ 1 đến {maximum} giây.")
        if min(width, height) < 320 or width * height > 3840 * 2160:
            raise ProbeError("VIDEO_RESOLUTION", "Video cần cạnh ngắn ít nhất 320 px, tối đa 4K; nên quay 1080p.")
        if not next(frames):
            raise ProbeError("INVALID_VIDEO", "Video không có khung hình đọc được.")
        fps = float(meta.get("fps", 0))
        return {"durationSeconds": duration, "width": width, "height": height,
                "fps": fps if math.isfinite(fps) and fps > 0 else None,
                "check": "metadata_and_one_decoded_frame", "coverageVerified": False}
    finally:
        frames.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, required=True)
    parser.add_argument("--max-seconds", type=int, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps({"ok": True, "metadata": decode_metadata(args.path, args.max_seconds)}))
        return 0
    except Exception as error:
        # Decoder exceptions may contain original metadata. Return bounded, safe messages.
        print(json.dumps({"ok": False, "code": error.code if isinstance(error, ProbeError) else "INVALID_VIDEO",
                          "message": str(error) if isinstance(error, ProbeError) else "Video hỏng hoặc không có hình ảnh đọc được.",
                          "status": error.status if isinstance(error, ProbeError) else 422}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
