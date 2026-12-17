"""Run from the repository root: python -m backend.worker (exactly one worker)."""
import argparse
from dataclasses import asdict
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
from threading import Event
import time

from tools.photogrammetry.validate_glb import validate

from .config import MOCK_NOTICE, ROOT, Settings
from .diagnostics import reconstruction_failure
from .meshy import MeshyClient, run_meshy, submission_unknown
from .processes import NativeJob, WorkerLock, kill_recorded, process_snapshot
from .store import Store
from .joblog import event

logger = logging.getLogger(__name__)


def preflight():
    specs = json.loads((ROOT / "tools/photogrammetry/toolchain.json").read_text())
    for group, filenames in {
        "colmap": ["colmap.exe"],
        "openmvs": ["InterfaceCOLMAP.exe", "DensifyPointCloud.exe", "ReconstructMesh.exe", "TextureMesh.exe"],
    }.items():
        spec = specs[group]
        folder = ROOT / ".tools" / f"{group}-{spec['version']}"
        marker = folder / ".verified-sha256"
        if not marker.is_file() or marker.read_text().strip() != spec["sha256"]:
            raise RuntimeError("Missing verified tools. Run tools/photogrammetry/bootstrap.py first.")
        for name in filenames:
            if len(list(folder.rglob(name))) != 1:
                raise RuntimeError(f"Missing or ambiguous native tool: {name}")


def pipeline_command(settings, row):
    folder = settings.scan_dir(row["id"])
    config = json.loads(row["configuration"])
    command = [sys.executable, "-u", str(ROOT / "tools/photogrammetry/run_pipeline.py"),
            "--images", str(folder / "images"), "--output-dir", str(folder / "work"),
            "--max-side", str(config["max_side"]), "--threads", str(config["threads"])]
    limits = config.get("reconstruction", asdict(settings.reconstruction))
    for flag, key in (("memory-mib", "memory_mib"), ("min-available-mib", "minimum_available_mib"),
                      ("step-timeout", "step_timeout_seconds"), ("min-registered-ratio", "min_registered_ratio"),
                      ("min-sparse-points", "min_sparse_points"), ("max-reprojection-error", "max_reprojection_error")):
        command.extend(["--" + flag, str(limits[key])])
    command.extend(["--total-timeout", str(config.get("pipeline_timeout", settings.pipeline_timeout))])
    command.append("--guided-matching" if config.get("guided_matching", settings.guided_matching) else "--no-guided-matching")
    command.extend(["--feature-matcher", config.get("feature_matcher", "sift"), "--matcher", config.get("sfm_pairing", "exhaustive")])
    command.extend(['--max-features',str(config.get('sift_max_features',4096))])
    return command


def read_report(folder):
    try:
        return json.loads((folder / "work/report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # The existing pipeline writes this report between steps; a concurrent read may be partial.
        return {}


def mock_command(settings, row):
    return [sys.executable, "-u", "-m", "backend.mock_pipeline", "--folder", str(settings.scan_dir(row["id"]) / "work")]


class Worker:
    def __init__(self, settings, *, command_factory=pipeline_command, meshy_client_factory=MeshyClient,
                 mock_command_factory=mock_command):
        self.settings = settings
        self.store = Store(settings)
        self.stop = Event()
        self.command_factory = command_factory
        self.meshy_client_factory = meshy_client_factory
        self.mock_command_factory = mock_command_factory

    def recover(self):
        for row in self.store.interrupted():
            if row["stage"] == "awaiting_viewer" and row["model"]:
                continue  # No native process remains; review survives worker restarts.
            if self.settings.video_only and row["source"] != "video":
                self.store.finish(row["id"], code="VIDEO_ONLY", message="Worker này chỉ nhận video, không xử lý ảnh hoặc cloud.")
                continue
            if row["source"] == "meshy":
                (self.settings.scan_dir(row["id"]) / "model.glb.tmp").unlink(missing_ok=True)
                if row["stage"] == "meshy_submitting" and not row["meshy_task_id"]:
                    error = submission_unknown()
                    self.store.finish(row["id"], code=error.code, message=str(error))
                else:
                    self.store.requeue_meshy(row["id"])
                continue
            kill_recorded(json.loads(row["processes"]))
            (self.settings.scan_dir(row["id"]) / "model.glb.tmp").unlink(missing_ok=True)
            self.store.finish(row["id"], code="WORKER_INTERRUPTED",
                              message="Worker đã dừng giữa chừng. Dữ liệu gốc vẫn còn trên máy chủ; hãy tạo phiên mới để thử lại.")
            event(self.settings.scan_dir(row["id"]), "failed", code="WORKER_INTERRUPTED")
            logger.warning("Recovered interrupted scan id=%s as failed", row["id"])

    def run_job(self, row):
        folder = self.settings.scan_dir(row["id"])
        mode = json.loads(row["configuration"]).get("pipeline_mode", "real")
        if mode != self.settings.pipeline_mode or (self.settings.video_only and row["source"] != "video"):
            self.store.finish(row["id"], code="PIPELINE_MODE_MISMATCH", message="Cấu hình worker không khớp job; hãy dùng đúng thư mục dữ liệu và chế độ xử lý.")
            event(folder, "failed", code="PIPELINE_MODE_MISMATCH")
            return
        if row["source"] == "meshy":
            run_meshy(self.settings, self.store, row, self.stop, self.meshy_client_factory)
            return
        scan_id = row["id"]
        mock = mode == "mock"
        started = time.monotonic()
        process = None
        native_job = None
        logger.info("Processing scan id=%s photos=%s", scan_id, row["image_count"])
        try:
            event(folder, "processing", pipelineMode=mode, mock=mock)
            native_job = NativeJob()
            if row.get("source") == "video" and not mock:
                config = json.loads(row["configuration"])
                video_config = config.get("video", {})
                def video_setting(key):
                    if key == "video_selection":
                        return video_config.get(key, "connected")
                    return video_config.get(key, getattr(self.settings, key))
                command = [sys.executable, "-u", "-m", "backend.video", "--folder", str(folder),
                           "--max-seconds", str(video_setting("max_video_seconds")),
                           "--min-seconds", str(video_setting("min_video_seconds")),
                           "--max-frames", str(video_setting("max_video_frames")),
                           "--min-frames", str(video_setting("min_video_frames")),
                           "--sample-fps", str(video_setting("video_sample_fps")),
                           "--timeout", str(video_setting("video_timeout")),
                           "--memory-mib", str(video_setting("video_memory_mib")),
                           "--selection", video_setting("video_selection"),
                           "--threads", str(config["threads"]), "--max-side", str(config["max_side"])]
                with (folder / "video.log").open("wb") as output:
                    process = subprocess.Popen(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT,
                                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                               start_new_session=os.name != "nt")
                    native_job.attach(process.pid)
                    while process.poll() is None:
                        try:
                            video = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            video = {}
                        self.store.progress(scan_id, video.get("stage", "extracting_video"), process_snapshot(process.pid))
                        self.store.heartbeat(os.getpid())
                        if self.stop.is_set():
                            raise InterruptedError("Worker shutdown requested")
                        if time.monotonic() - started > min(video_setting("video_timeout"), self.settings.pipeline_timeout):
                            raise TimeoutError("Video preprocessing timeout")
                        self.stop.wait(.5)
                    try:
                        video = json.loads((folder / "video_report.json").read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        video = {}
                    if process.returncode or video.get("status") != "completed":
                        failure = ({"code":"VIDEO_STORAGE_ERROR","message":"Không lưu được báo cáo tiền xử lý trên PC; kiểm tra quyền ghi/dung lượng và video.log. Video gốc được giữ nguyên."}
                                   if process.returncode==74 else video.get("error") or
                                   {"code": "INVALID_VIDEO", "message": "Không xử lý được video; xem video.log."})
                        self.store.finish(scan_id, **failure)
                        return
                    count = video["selectedCount"]
                    if not video_setting("min_video_frames") <= count <= video_setting("max_video_frames"):
                        raise ValueError("Invalid frame selector result")
                    self.store.selected_frames(scan_id, count)
                    row = self.store.get(scan_id)
                    process = None
            with (folder / "pipeline.log").open("wb") as output:
                command = (self.mock_command_factory(self.settings, row) if mock else self.command_factory(self.settings, row))
                process = subprocess.Popen(command, cwd=ROOT,
                                           stdout=output, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                           start_new_session=os.name != "nt")
                native_job.attach(process.pid)
                last_stage = None
                while process.poll() is None:
                    report = read_report(folder)
                    steps = report.get("steps", [])
                    stage = steps[-1]["name"] if steps else "mock_preparing" if mock else "preparing_images"
                    if stage != last_stage:
                        event(folder, stage, pipelineMode=mode)
                        last_stage = stage
                    self.store.progress(scan_id, stage, process_snapshot(process.pid))
                    self.store.heartbeat(os.getpid())
                    if self.stop.is_set():
                        raise InterruptedError("Worker shutdown requested")
                    if time.monotonic() - started > self.settings.pipeline_timeout:
                        raise TimeoutError("Pipeline timeout")
                    self.stop.wait(0.5)
                report = read_report(folder)
                if process.returncode or report.get("status") != "completed":
                    failure = ({"code": "MOCK_PIPELINE_FAILED", "message": "MOCK không chuẩn bị được GLB mẫu kiểm thử; xem log job."}
                               if mock else reconstruction_failure(report)) or {
                        "code": "PIPELINE_FAILED",
                        "message": "Pipeline dựng 3D thất bại. Xem pipeline.log và work/report.json trong thư mục phiên trên máy chủ.",
                    }
                    self.store.finish(scan_id, **failure)
                    event(folder, "failed", code=failure["code"], pipelineMode=mode, exitCode=process.returncode)
                    logger.error("Pipeline failed id=%s exit=%s", scan_id, process.returncode)
                    return
            self.store.progress(scan_id, "validating_model", [])
            model = validate(folder / "work/model.glb", require_embedded=self.settings.video_only, require_texture=not mock)
            if not mock and report.get("surface_quality"):
                model["surfaceQuality"] = report["surface_quality"]
            if mock:
                model.update({"mock": True, "notice": MOCK_NOTICE, "sample": "Cesium Box, CC BY 4.0"})
            temporary = folder / "model.glb.tmp"
            shutil.copyfile(folder / "work/model.glb", temporary)
            temporary.replace(folder / "model.glb")
            model.pop("file", None)
            if not mock and self.settings.video_only:
                self.store.await_viewer(scan_id, model)
                event(folder, "awaiting_viewer", pipelineMode=mode, bytes=model["bytes"], sha256=model["sha256"])
                return
            self.store.finish(scan_id, model=model)
            event(folder, "completed", pipelineMode=mode, mock=mock, bytes=model["bytes"],
                  seconds=round(time.monotonic() - started, 3))
            logger.info("Completed scan id=%s seconds=%.3f bytes=%s triangles=%s", scan_id,
                        time.monotonic() - started, model["bytes"], model["triangles"])
        except Exception as error:
            logger.exception("Worker failed scan id=%s", scan_id)
            if process is not None:
                kill_recorded(process_snapshot(process.pid))
                process.wait(timeout=10)
            code = "PIPELINE_TIMEOUT" if isinstance(error, TimeoutError) else "WORKER_INTERRUPTED" if isinstance(error, InterruptedError) else "INVALID_MODEL" if process is not None and process.returncode == 0 else "WORKER_ERROR"
            message = {"PIPELINE_TIMEOUT": "Tác vụ vượt thời gian cho phép; đã dừng pipeline. Kiểm tra log và giảm độ phân giải xử lý.",
                       "WORKER_INTERRUPTED": "Worker đã dừng; ảnh vẫn được giữ. Hãy tạo phiên mới để thử lại.",
                       "INVALID_MODEL": "Pipeline không tạo được GLB có mesh và texture hợp lệ; xem log phiên.",
                       "WORKER_ERROR": "Worker gặp lỗi khi chạy công cụ hoặc lưu kết quả; xem log trên máy chủ."}[code]
            self.store.finish(scan_id, code=code, message=message)
            event(folder, "failed", code=code, pipelineMode=mode)
        finally:
            if native_job:
                native_job.close()
            (folder / "model.glb.tmp").unlink(missing_ok=True)

    def run(self, *, once=False):
        with WorkerLock(self.settings.data_dir / "worker.lock"):
            self.recover()
            try:
                while not self.stop.is_set():
                    self.store.heartbeat(os.getpid())
                    row = self.store.claim()
                    if row:
                        self.run_job(row)
                    elif once:
                        break
                    else:
                        self.stop.wait(1)
                    if once:
                        break
            finally:
                self.store.offline()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Process at most one queued scan, then exit")
    args = parser.parse_args()
    settings = Settings.from_env()
    settings.prepare()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(settings.data_dir / "worker.log", encoding="utf-8")])
    if settings.pipeline_mode == "real":
        preflight()
    else:
        logger.warning("MOCK MODE: bundled sample only; no reconstruction or paid/cloud API calls")
    worker = Worker(settings)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: worker.stop.set())
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, lambda *_: worker.stop.set())
    worker.run(once=args.once)


if __name__ == "__main__":
    main()
