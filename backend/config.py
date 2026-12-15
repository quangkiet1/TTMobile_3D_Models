from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    data_dir: Path = ROOT / "local_data" / "backend"
    max_file_bytes: int = 50 * 1024**2
    max_batch_bytes: int = 500 * 1024**2
    min_photos: int = 8
    max_photos: int = 9
    max_video_bytes: int = 250 * 1024**2
    max_video_seconds: int = 60
    max_video_frames: int = 60
    video_timeout: float = 180
    max_pixels: int = 60_000_000
    max_pending: int = 3
    min_free_bytes: int = 2 * 1024**3
    pipeline_timeout: float = 7200
    max_side: int = 1280
    threads: int = 2

    def __post_init__(self):
        object.__setattr__(self, "data_dir", self.data_dir.resolve())
        if not 640 <= self.max_side <= 2560 or not 1 <= self.threads <= 8:
            raise ValueError("SCAN_MAX_SIDE must be 640..2560; SCAN_THREADS must be 1..8")
        if self.pipeline_timeout <= 0 or self.max_pending < 1:
            raise ValueError("Timeout and queue capacity must be positive")
        if not 8 <= self.min_photos <= self.max_photos <= 9:
            raise ValueError("Manual photo input must contain 8..9 images")

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.environ.get("SCAN_DATA_DIR", ROOT / "local_data/backend")),
            max_pending=int(os.environ.get("SCAN_MAX_PENDING", "3")),
            pipeline_timeout=float(os.environ.get("SCAN_TIMEOUT_SECONDS", "7200")),
            max_side=int(os.environ.get("SCAN_MAX_SIDE", "1280")),
            threads=int(os.environ.get("SCAN_THREADS", "2")),
        )

    def prepare(self):
        for name in ("scans", "incoming"):
            (self.data_dir / name).mkdir(parents=True, exist_ok=True)

    def scan_dir(self, scan_id):
        # Callers pass a server-generated UUID or a UUID validated by FastAPI.
        from uuid import UUID
        return self.data_dir / "scans" / str(UUID(str(scan_id)))
