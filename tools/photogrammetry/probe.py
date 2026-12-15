"""Capture installed tool help/version and exit codes before constructing commands."""

import json
import os
from pathlib import Path
import subprocess

from support import ROOT, save_json


def find_binary(tool, filename):
    spec = json.loads(Path(__file__).with_name("toolchain.json").read_text())[tool]
    base = ROOT / ".tools" / f"{tool}-{spec['version']}"
    marker = base / ".verified-sha256"
    if not marker.exists() or marker.read_text().strip() != spec["sha256"]:
        raise FileNotFoundError(f"Run bootstrap.py first: no verified {tool} toolchain")
    matches = list(base.rglob(filename))
    if len(matches) != 1:
        raise FileNotFoundError(f"Expected one {filename} in {base}; found {len(matches)}")
    return matches[0]


def tool_environment():
    environment = os.environ.copy()
    # Only the pinned reconstruction tools belong on this process's DLL path.
    # Scanning all .tools also includes portable Unity/.NET, can exceed Windows
    # PATH limits and introduces unrelated DLLs into COLMAP/OpenMVS processes.
    spec = json.loads(Path(__file__).with_name("toolchain.json").read_text())
    tool_roots = [ROOT / '.tools' / f'{name}-{spec[name]["version"]}' for name in ('colmap', 'openmvs')]
    dll_folders = sorted({str(path.parent) for base in tool_roots for path in base.rglob('*.dll')})
    environment["PATH"] = os.pathsep.join(dll_folders + [environment.get("PATH", "")])
    environment["QT_QPA_PLATFORM"] = "offscreen"
    return environment


def main():
    folder = ROOT / ".tools" / "probes"
    folder.mkdir(parents=True, exist_ok=True)
    environment = tool_environment()
    results = {}
    tools = {
        "colmap": ("colmap", "colmap.exe"),
        "InterfaceCOLMAP": ("openmvs", "InterfaceCOLMAP.exe"),
        "DensifyPointCloud": ("openmvs", "DensifyPointCloud.exe"),
        "ReconstructMesh": ("openmvs", "ReconstructMesh.exe"),
        "RefineMesh": ("openmvs", "RefineMesh.exe"),
        "TextureMesh": ("openmvs", "TextureMesh.exe"),
        "TransformScene": ("openmvs", "TransformScene.exe"),
        "CreateStructure": ("openmvs", "CreateStructure.exe"),
    }
    for name, (group, filename) in tools.items():
        try:
            executable = find_binary(group, filename)
            command = [str(executable), "--help"]
            previous = set(folder.glob(f"{name}-*.log"))
            result = subprocess.run(command, env=environment, cwd=folder, capture_output=True, timeout=30,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            text = (result.stdout + result.stderr).decode("utf-8", errors="replace")
            native_logs = set(folder.glob(f"{name}-*.log")) - previous
            for native_log in sorted(native_logs):
                text += native_log.read_text(encoding="utf-8", errors="replace")
            (folder / f"{name}.txt").write_text(text, encoding="utf-8")
            results[name] = {"executable": str(executable), "exit_code": result.returncode, "output_bytes": len(text)}
            print(name, result.returncode, len(text), flush=True)
        except (OSError, subprocess.TimeoutExpired) as error:
            results[name] = {"error": str(error)}
            print(name, str(error), flush=True)
    save_json(folder / "results.json", results)


if __name__ == "__main__":
    main()
