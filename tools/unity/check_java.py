"""Compile and run pure Java GLB boundary checks, not Unity rendering tests."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jdk', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.relative_to(ROOT / 'local_data')
    output.mkdir(parents=True, exist_ok=False)
    javac = args.jdk / 'bin/javac.exe' if args.jdk else Path(shutil.which('javac') or '')
    if not javac.is_file(): parser.error('Set --jdk to an installed JDK directory')
    java = javac.parent / ('java.exe' if os.name == 'nt' else 'java')
    commands = [
        [str(javac), '--release', '17', '-encoding', 'UTF-8', '-d', str(output),
         str(ROOT/'android/app/src/main/java/com/example/object_3d_scanner/ViewerFile.java'),
         str(ROOT/'tools/unity/tests/ViewerFileCheck.java')],
        [str(java), '-cp', str(output), 'ViewerFileCheck', str(output/'fixtures')],
    ]
    results = []
    for command in commands:
        run = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace')
        results.append({'command':command,'exitCode':run.returncode,'stdout':run.stdout,'stderr':run.stderr})
        if run.returncode: break
    passed = len(results)==2 and all(r['exitCode']==0 for r in results) and 'JAVA_VIEWER_FILE_CHECKS_PASSED=7' in results[-1]['stdout']
    report = {'time':datetime.now(timezone.utc).isoformat(),'passed':passed,'checks':7 if passed else 0,
              'unityRenderingTested':False,'androidRuntimeTested':False,'results':results}
    (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':passed,'report':str(output/'result.json')},ensure_ascii=False))
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__': main()
