"""Capture and operate the scanner package or Android DocumentsUI during library tests."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[2] / "local_data/test_runs/glb_library"
PREFIX = ["C:/Android/Sdk/platform-tools/adb.exe", "-s", "138412552J008284"]

def adb(*parts):
    return subprocess.check_output([*PREFIX, *parts], timeout=35)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "tap", "back", "swipe"])
    parser.add_argument("value", nargs="?", default="state")
    parser.add_argument("--output-dir", type=Path, default=BASE)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    evidence_root = BASE.parent.resolve()
    if not output.is_relative_to(evidence_root):
        raise ValueError("Evidence must stay inside local_data/test_runs")
    output.mkdir(parents=True, exist_ok=True)
    if args.action == "back":
        adb("shell", "input", "keyevent", "4")
        return
    if args.action == "swipe":
        coords = args.value.split(",")
        if len(coords) != 5 or not all(value.isdecimal() for value in coords):
            raise ValueError("Invalid swipe coordinates")
        adb("shell", "input", "swipe", *coords)
        return
    adb("shell", "rm", "-f", "/sdcard/library_probe.xml")
    adb("shell", "uiautomator", "dump", "--compressed", "/sdcard/library_probe.xml")
    raw = adb("exec-out", "cat", "/sdcard/library_probe.xml")
    tree = ET.fromstring(raw)
    nodes = list(tree.iter("node"))
    allowed = {"com.example.object_3d_scanner", "com.google.android.documentsui", "com.android.documentsui"}
    if not any(node.get("package") in allowed for node in nodes):
        raise RuntimeError("Unexpected foreground application")
    if args.action == "tap":
        matches = [n for n in nodes if args.value in (n.get("text"), n.get("hint"), n.get("content-desc"),
                   n.get("content-desc", "").split("\n")[0])]
        if len(matches) != 1:
            raise ValueError(f"Expected unique label, got {len(matches)}")
        node = matches[0]
        if node.get("enabled") != "true":
            raise ValueError("Disabled control")
        x1, y1, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds", "")))
        adb("shell", "input", "tap", str((x1+x2)//2), str((y1+y2)//2))
        return
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.value):
        raise ValueError("Invalid evidence name")
    (output / (args.value+".xml")).write_bytes(raw)
    (output / (args.value+".png")).write_bytes(adb("exec-out", "screencap", "-p"))
    print(json.dumps([{"text": n.get("text"), "desc": n.get("content-desc"), "bounds": n.get("bounds"),
                     "id": n.get("resource-id")} for n in nodes if (n.get("text") or n.get("content-desc"))
                     and "@" not in (n.get("text", "") + n.get("content-desc", ""))],
                     ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
