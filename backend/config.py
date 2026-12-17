from dataclasses import dataclass, field
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MESHY_MAX_PHOTOS = 4
MESHY_MAX_FILE_BYTES = 20_000_000
MESHY_MAX_MODEL_BYTES = 250 * 1024**2
MOCK_NOTICE = "MOCK — mô hình mẫu kiểm thử truyền nhận, không phải kết quả scan 3D."


@dataclass(frozen=True)
class VideoQuality:
    """2D selection heuristics, never a camera-registration/3D quality guarantee."""
    analysis_side: int = 640
    sift_features: int = 1400
    sharpness_floor: float = 6.0
    sharpness_percentile: int = 25
    sharpness_fraction: float = 0.5
    min_keypoints: int = 24
    min_brightness: int = 15
    max_brightness: int = 240
    max_clipped_fraction: float = 0.65
    min_inliers: int = 12
    min_spread: float = 0.03
    min_motion_pixels: float = 2.5
    max_gap_seconds: float = 3.0
    min_timeline_fraction: float = 0.6
    duplicate_thumbnail_difference: float = 1.5


@dataclass(frozen=True)
class ReconstructionLimits:
    memory_mib: int = 1536
    minimum_available_mib: int = 1024
    step_timeout_seconds: float = 900
    min_registered_ratio: float = 0.8
    min_sparse_points: int = 100
    max_reprojection_error: float = 4.0

    def __post_init__(self):
        if not 256 <= self.memory_mib <= 8192 or not 256 <= self.minimum_available_mib <= 8192:
            raise ValueError("Reconstruction RAM budgets must be 256..8192 MiB")
        if not 1 <= self.step_timeout_seconds <= 7200 or not .5 <= self.min_registered_ratio <= 1:
            raise ValueError("Invalid reconstruction timeout or camera ratio")
        if self.min_sparse_points < 1 or not 0 < self.max_reprojection_error <= 20:
            raise ValueError("Invalid sparse quality limits")

    @classmethod
    def from_env(cls):
        return cls(memory_mib=int(os.environ.get("SCAN_RECONSTRUCTION_MEMORY_MIB", "1536")),
                   minimum_available_mib=int(os.environ.get("SCAN_RECONSTRUCTION_MIN_AVAILABLE_MIB", "1024")),
                   step_timeout_seconds=float(os.environ.get("SCAN_RECONSTRUCTION_STEP_TIMEOUT_SECONDS", "900")),
                   min_registered_ratio=float(os.environ.get("SCAN_MIN_REGISTERED_RATIO", ".8")),
                   min_sparse_points=int(os.environ.get("SCAN_MIN_SPARSE_POINTS", "100")),
                   max_reprojection_error=float(os.environ.get("SCAN_MAX_REPROJECTION_ERROR", "4")))


@dataclass(frozen=True)
class Settings:
    data_dir: Path | None = None
    pipeline_mode: str = "mock"
    video_only: bool = True
    max_file_bytes: int = 50 * 1024**2
    max_batch_bytes: int = 500 * 1024**2
    min_photos: int = 8
    max_photos: int = 9
    max_video_bytes: int = 250 * 1024**2
    max_video_seconds: int = 60
    max_video_frames: int = 40
    min_video_frames: int = 30
    video_sample_fps: int = 4
    min_video_seconds: float = 6
    video_memory_mib: int = 1024
    video_probe_timeout: float = 20
    video_timeout: float = 180
    max_pixels: int = 60_000_000
    max_pending: int = 3
    min_free_bytes: int = 2 * 1024**3
    pipeline_timeout: float = 7200
    max_side: int = 1280
    threads: int = 2
    guided_matching: bool = False
    feature_matcher: str = "sift"
    sift_max_features: int = 4096
    sfm_pairing: str = "exhaustive"
    video_selection: str = "connected"
    reconstruction: ReconstructionLimits = field(default_factory=ReconstructionLimits)
    meshy_key: str = field(default="", repr=False)
    meshy_allow_credits: bool = False
    meshy_timeout: float = 900

    @property
    def meshy_enabled(self):
        return bool(not self.video_only and self.pipeline_mode == "real" and self.meshy_key and self.meshy_allow_credits)

    def __post_init__(self):
        if not 256 <= self.sift_max_features <= 4096:
            raise ValueError('SIFT features must be 256..4096')
        if self.feature_matcher not in {"sift", "sift_lightglue"} or self.sfm_pairing not in {"exhaustive", "sequential"}:
            raise ValueError("Unsupported CPU feature matcher or pairing")
        if self.video_selection not in {"connected", "quality_timeline"}:
            raise ValueError("Unsupported video frame selection")
        if self.feature_matcher == "sift_lightglue" and self.guided_matching:
            raise ValueError("LightGlue and SIFT guided matching are separate profiles")
        if self.pipeline_mode not in {"mock", "real"}:
            raise ValueError("SCAN_PIPELINE_MODE must be mock or real")
        directory = self.data_dir if self.data_dir is not None else ROOT / "local_data" / f"video_scan_{self.pipeline_mode}"
        object.__setattr__(self, "data_dir", Path(directory).resolve())
        if not 640 <= self.max_side <= 2560 or not 1 <= self.threads <= 8:
            raise ValueError("SCAN_MAX_SIDE must be 640..2560; SCAN_THREADS must be 1..8")
        if self.pipeline_timeout <= 0 or self.max_pending < 1 or not 0 < self.meshy_timeout <= 7200:
            raise ValueError("Timeout and queue capacity must be positive")
        if not 8 <= self.min_photos <= self.max_photos <= 9:
            raise ValueError("Manual photo input must contain 8..9 images")
        if not 1 <= self.max_video_frames <= 80 or not 0 < self.video_probe_timeout <= 60:
            raise ValueError("Video frame limit must be 1..80; probe timeout must be 0..60 seconds")
        if not 12 <= self.min_video_frames <= 80 or not 1 <= self.video_sample_fps <= 6:
            raise ValueError("Video minimum frames must be 12..80; sample fps must be 1..6")
        if not 1 <= self.min_video_seconds <= 60 or not 128 <= self.video_memory_mib <= 2048:
            raise ValueError("Video minimum seconds must be 1..60; memory budget must be 128..2048 MiB")
        if not 0 < self.video_timeout <= 1800:
            raise ValueError("Video timeout must be 0..1800 seconds")
        if self.video_only and self.max_side > 1600:
            raise ValueError("Video pipeline long side must not exceed 1600 pixels")
        if self.max_video_bytes < 1 or not 1 <= self.max_video_seconds <= 60:
            raise ValueError("Video byte limit must be positive; duration limit must be 1..60 seconds")

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.environ["SCAN_DATA_DIR"]) if os.environ.get("SCAN_DATA_DIR") else None,
            pipeline_mode=os.environ.get("SCAN_PIPELINE_MODE", "mock"),
            max_pending=int(os.environ.get("SCAN_MAX_PENDING", "3")),
            pipeline_timeout=float(os.environ.get("SCAN_TIMEOUT_SECONDS", "7200")),
            max_side=int(os.environ.get("SCAN_MAX_SIDE", "1280")),
            threads=int(os.environ.get("SCAN_THREADS", "2")),
            guided_matching=os.environ.get("SCAN_GUIDED_MATCHING", "0") == "1",
            feature_matcher=os.environ.get("SCAN_FEATURE_MATCHER", "sift"),
            sift_max_features=int(os.environ.get('SCAN_SIFT_MAX_FEATURES','4096')),
            sfm_pairing=os.environ.get("SCAN_SFM_PAIRING", "exhaustive"),
            video_selection=os.environ.get("SCAN_VIDEO_SELECTION", "connected"),
            reconstruction=ReconstructionLimits.from_env(),
            max_video_bytes=int(os.environ.get("SCAN_MAX_VIDEO_BYTES", str(250 * 1024**2))),
            max_video_seconds=int(os.environ.get("SCAN_MAX_VIDEO_SECONDS", "60")),
            max_video_frames=int(os.environ.get("SCAN_MAX_VIDEO_FRAMES", "40")),
            min_video_frames=int(os.environ.get("SCAN_MIN_VIDEO_FRAMES", "30")),
            video_sample_fps=int(os.environ.get("SCAN_VIDEO_SAMPLE_FPS", "4")),
            min_video_seconds=float(os.environ.get("SCAN_MIN_VIDEO_SECONDS", "6")),
            video_memory_mib=int(os.environ.get("SCAN_VIDEO_MEMORY_MIB", "1024")),
            video_timeout=float(os.environ.get("SCAN_VIDEO_TIMEOUT_SECONDS", "180")),
            video_probe_timeout=float(os.environ.get("SCAN_VIDEO_PROBE_TIMEOUT_SECONDS", "20")),
            meshy_key=os.environ.get("MESHY_API_KEY", "").strip(),
            meshy_allow_credits=os.environ.get("MESHY_ALLOW_CREDITS") == "1",
            meshy_timeout=float(os.environ.get("MESHY_TIMEOUT_SECONDS", "900")),
        )

    def prepare(self):
        for name in ("scans", "incoming"):
            (self.data_dir / name).mkdir(parents=True, exist_ok=True)

    def scan_dir(self, scan_id):
        # Callers pass a server-generated UUID or a UUID validated by FastAPI.
        from uuid import UUID
        return self.data_dir / "scans" / str(UUID(str(scan_id)))
