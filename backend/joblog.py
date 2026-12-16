"""Small per-job events: never include upload names, video bytes or credentials."""
from datetime import datetime, timezone
import json


def event(folder, stage, **values):
    record = {"time": datetime.now(timezone.utc).isoformat(), "stage": stage, **values}
    with (folder / "job.log").open("a", encoding="utf-8") as output:
        output.write(json.dumps(record, ensure_ascii=False) + "\n")
