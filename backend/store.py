from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
import json
import sqlite3
import time


def utcnow():
    return datetime.now(timezone.utc).isoformat()


class QueueFull(Exception):
    pass


class RequestConflict(Exception):
    pass


class Store:
    def __init__(self, settings):
        self.settings = settings
        settings.prepare()
        self.path = settings.data_dir / "jobs.sqlite3"
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS scans (
                    id TEXT PRIMARY KEY, status TEXT NOT NULL,
                    name TEXT NOT NULL, image_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT,
                    stage TEXT, error TEXT, model TEXT, processes TEXT NOT NULL DEFAULT '[]',
                    configuration TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS scans_queue ON scans(status, created_at);
                CREATE TABLE IF NOT EXISTS worker (id INTEGER PRIMARY KEY, seen REAL NOT NULL, pid INTEGER NOT NULL);
            """)
            db.execute("BEGIN IMMEDIATE")
            columns = {r[1] for r in db.execute("PRAGMA table_info(scans)")}
            for column in ("request_id", "request_hash", "meshy_task_id"):
                if column not in columns:
                    db.execute(f"ALTER TABLE scans ADD COLUMN {column} TEXT")
            if "source" not in columns:
                db.execute("ALTER TABLE scans ADD COLUMN source TEXT NOT NULL DEFAULT 'photos'")
            if "progress" not in columns:
                db.execute("ALTER TABLE scans ADD COLUMN progress INTEGER")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS scans_request ON scans(request_id) WHERE request_id IS NOT NULL")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def enqueue(self, scan_id, name, count, request_id=None, request_hash=None, *, source="photos"):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if request_id:
                existing = db.execute("SELECT id,request_hash FROM scans WHERE request_id=?", (request_id,)).fetchone()
                if existing:
                    if existing[1] != request_hash:
                        raise RequestConflict()
                    return existing[0]
            pending = db.execute("SELECT count(*) FROM scans WHERE status IN ('queued','processing')").fetchone()[0]
            if pending >= self.settings.max_pending:
                raise QueueFull()
            config = {"max_side": self.settings.max_side, "threads": self.settings.threads,
                      "guided_matching": self.settings.guided_matching,
                      "feature_matcher": self.settings.feature_matcher, "sfm_pairing": self.settings.sfm_pairing,
                      "sift_max_features": self.settings.sift_max_features,
                      "pipeline_mode": self.settings.pipeline_mode,
                      "pipeline_timeout": self.settings.pipeline_timeout,
                      "reconstruction": asdict(self.settings.reconstruction),
                      "video": {key: getattr(self.settings, key) for key in (
                          "max_video_seconds", "min_video_seconds", "max_video_frames", "min_video_frames",
                          "video_sample_fps", "video_timeout", "video_memory_mib", "video_selection")}}
            db.execute("INSERT INTO scans(id,status,name,image_count,created_at,configuration,request_id,request_hash,source) VALUES(?,?,?,?,?,?,?,?,?)",
                       (scan_id, "queued", name, count, utcnow(), json.dumps(config), request_id, request_hash, source))
        return scan_id

    def by_request(self, request_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM scans WHERE request_id=?", (request_id,)).fetchone()
        return dict(row) if row else None

    def recent_videos(self):
        with self.connection() as db:
            rows = db.execute("SELECT * FROM scans WHERE source='video' ORDER BY created_at DESC LIMIT 100").fetchall()
        return [dict(row) for row in rows]

    def get(self, scan_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM scans WHERE id=?", (str(scan_id),)).fetchone()
        return dict(row) if row else None

    def claim(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM scans WHERE status='processing'").fetchone():
                return None
            row = db.execute("SELECT id FROM scans WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE scans SET status='processing',started_at=COALESCE(started_at,?),stage='starting' WHERE id=?",
                       (utcnow(), row[0]))
        return self.get(row[0])

    def meshy_progress(self, scan_id, stage, progress=None, *, task_id=None):
        with self.connection() as db:
            db.execute("""UPDATE scans SET stage=?,progress=?,meshy_task_id=COALESCE(?,meshy_task_id)
                          WHERE id=? AND source='meshy' AND status='processing'""",
                       (stage, progress, task_id, scan_id))

    def requeue_meshy(self, scan_id):
        with self.connection() as db:
            db.execute("UPDATE scans SET status='queued' WHERE id=? AND source='meshy' AND status='processing'",
                       (scan_id,))

    def progress(self, scan_id, stage, processes):
        with self.connection() as db:
            db.execute("UPDATE scans SET stage=?,processes=? WHERE id=? AND status='processing'",
                       (stage, json.dumps(processes), scan_id))

    def selected_frames(self, scan_id, count):
        with self.connection() as db:
            db.execute("UPDATE scans SET image_count=? WHERE id=? AND source='video' AND status='processing'",
                       (count, scan_id))

    def finish(self, scan_id, *, model=None, code=None, message=None):
        error = {"code": code, "message": message} if code else None
        with self.connection() as db:
            db.execute("UPDATE scans SET status=?,finished_at=?,model=?,error=?,processes='[]' WHERE id=? AND status='processing'",
                       ("failed" if code else "completed", utcnow(), json.dumps(model) if model else None,
                        json.dumps(error, ensure_ascii=False) if error else None, scan_id))

    def await_viewer(self, scan_id, model):
        with self.connection() as db:
            db.execute("UPDATE scans SET stage='awaiting_viewer',model=?,processes='[]',progress=NULL WHERE id=? AND status='processing'",
                       (json.dumps({**model, "viewerVerified": False}), scan_id))

    def review_model(self, scan_id, sha256, loaded, accepted):
        """Hash-bound, idempotent review. A generated file alone is not done."""
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
            model = json.loads(row["model"]) if row and row["model"] else None
            approved = loaded and accepted
            if row and row["status"] == "completed" and approved and model and model["sha256"] == sha256 and model.get("viewerVerified"):
                return
            if not row or row["status"] != "processing" or row["stage"] != "awaiting_viewer" or not model or model["sha256"] != sha256:
                raise RequestConflict()
            model["viewerVerified"] = loaded
            error = None if approved else ({"code": "VIEWER_RENDER_FAILED", "message": "GLB dựng được nhưng không mở được bằng viewer Android; chưa nghiệm thu scan. Dữ liệu và log vẫn được giữ."} if not loaded else
                {"code": "MODEL_VISUAL_REJECTED", "message": "GLB mở được nhưng chất lượng hình dạng hoặc độ phủ chưa đạt. Giữ kết quả thử và video gốc để chẩn đoán; không thay bằng mô hình mẫu."})
            db.execute("UPDATE scans SET status=?,stage=?,finished_at=?,model=?,error=? WHERE id=?",
                       ("completed" if approved else "failed", "completed" if approved else "viewer_failed", utcnow(),
                        json.dumps(model) if approved else None, json.dumps(error, ensure_ascii=False) if error else None, scan_id))

    def interrupted(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM scans WHERE status='processing'")]

    def heartbeat(self, pid):
        with self.connection() as db:
            db.execute("INSERT OR REPLACE INTO worker VALUES(1,?,?)", (time.time(), pid))

    def health(self):
        with self.connection() as db:
            row = db.execute("SELECT seen FROM worker WHERE id=1").fetchone()
            counts = {r[0]: r[1] for r in db.execute("SELECT status,count(*) FROM scans GROUP BY status")}
        return {"workerOnline": bool(row and time.time() - row[0] < 10), "counts": counts}

    def offline(self):
        with self.connection() as db:
            db.execute("DELETE FROM worker WHERE id=1")
