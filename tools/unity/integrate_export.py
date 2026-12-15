"""Copy a verified Unity export into the optional Flutter Android library location."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, required=True)
    args = parser.parse_args()
    source = args.export.resolve()
    source.relative_to(ROOT / 'local_data/unity_exports')
    required = ('unityLibrary/build.gradle', 'shared/common.gradle',
                'shared/keepUnitySymbols.gradle', 'gradle.properties',
                'unityLibrary/src/main/java/com/example/object3d/viewer/ScanUnityActivity.java')
    for name in required:
        if not (source / name).is_file(): raise FileNotFoundError(name)
    destination = ROOT / 'android/unity-export'
    if destination.exists(): raise FileExistsError('Refusing to replace an existing integration')
    shutil.copytree(source, destination)
    records = []
    for path in sorted(source.rglob('*')):
        if path.is_file():
            relative = path.relative_to(source)
            with path.open('rb') as stream: before = hashlib.file_digest(stream, 'sha256').hexdigest()
            with (destination / relative).open('rb') as stream: after = hashlib.file_digest(stream, 'sha256').hexdigest()
            if before != after: raise RuntimeError('Copy mismatch: ' + str(relative))
            records.append({'path': relative.as_posix(), 'sha256': before, 'bytes': path.stat().st_size})
    report = {'source': str(source), 'destination': str(destination), 'files': records,
              'allCopiedHashesMatch': True, 'sourceModified': False, 'runtimeTested': False}
    # Java-only bridge fixes do not require another C#/IL2CPP export. Track the
    # exact source overlay separately from the immutable original export hashes.
    activity = Path('unityLibrary/src/main/java/com/example/object3d/viewer/ScanUnityActivity.java')
    current = ROOT / 'unity/Viewer/Assets/Plugins/Android/ScanUnityActivity.java'
    before = hashlib.sha256((destination/activity).read_bytes()).hexdigest()
    after = hashlib.sha256(current.read_bytes()).hexdigest()
    if before != after:
        shutil.copy2(current, destination/activity)
        report['sourceOverlays'] = [{'path':activity.as_posix(),'originalSha256':before,
            'sha256':after,'source':str(current.relative_to(ROOT))}]
    (destination / 'integration-provenance.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'files': len(records), 'allCopiedHashesMatch': True, 'destination': str(destination)}))


if __name__ == '__main__': main()
