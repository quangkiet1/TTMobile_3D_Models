"""Read-only Unity Editor/Android-module discovery; does not launch, install or activate Unity."""
import argparse
import json
import os
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[2]


def probe(explicit=None):
    checked = []
    editors = set()
    hubs = set()
    if explicit:
        path = Path(explicit).resolve()
        checked.append(str(path))
        if path.is_file() and path.name.lower() == 'unity.exe':
            editors.add(path)
    for name in ('Unity.exe', 'UnityHub.exe', 'Unity Hub.exe'):
        found = shutil.which(name)
        if found:
            (editors if name == 'Unity.exe' else hubs).add(Path(found).resolve())
    locations = [ROOT / '.tools/unity-editor', Path('C:/Unity'), Path('D:/Unity')]
    for key in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        value = os.environ.get(key)
        if not value:
            continue
        base = Path(value)
        locations += [base / 'Unity', base / 'Unity Hub', base / 'Programs/Unity', base / 'Programs/Unity Hub']
    denied = []
    for base in dict.fromkeys(locations):
        checked.append(str(base))
        try:
            if not base.is_dir():
                continue
            for relative in ('Editor/Unity.exe', 'Unity.exe'):
                editor = base / relative
                if editor.is_file(): editors.add(editor.resolve())
            for relative in ('Unity Hub.exe', 'UnityHub.exe'):
                hub = base / relative
                if hub.is_file(): hubs.add(hub.resolve())
            for pattern in ('Hub/Editor/*/Editor/Unity.exe', '*f*/Editor/Unity.exe'):
                editors.update(path.resolve() for path in base.glob(pattern) if path.is_file())
        except OSError:
            denied.append(str(base))
    for key in ('LOCALAPPDATA', 'APPDATA'):
        value = os.environ.get(key)
        if not value:
            continue
        path = Path(value) / 'UnityHub/editors-v2.json'
        checked.append(str(path))
        if path.is_file():
            try:
                metadata = json.loads(path.read_text(encoding='utf-8-sig'))
                def find_paths(item):
                    if isinstance(item, dict):
                        for k,v in item.items():
                            if k in ('location','path') and isinstance(v,str):
                                candidate=Path(v)
                                for p in (candidate,candidate/'Unity.exe',candidate/'Editor/Unity.exe'):
                                    if p.name.lower()=='unity.exe' and p.is_file(): editors.add(p.resolve())
                            elif isinstance(v,(dict,list)):find_paths(v)
                    elif isinstance(item,list):
                        for v in item:find_paths(v)
                find_paths(metadata)
            except (OSError, ValueError):
                denied.append(str(path))
    details = []
    for editor in sorted(editors):
        android = editor.parent / 'Data/PlaybackEngines/AndroidPlayer'
        details.append({'editor': str(editor), 'androidBuildSupportFolder': android.is_dir(),
                        'sdkFolder': (android/'SDK').is_dir(), 'ndkFolder': (android/'NDK').is_dir(),
                        'openJdkFolder': (android/'OpenJDK').is_dir(),
                        'versionExecuted': False, 'licenseValidityChecked': False})
    return {'kind':'unity_read_only_preflight','editorFound':bool(editors),'editors':details,
            'hubPaths':[str(path) for path in sorted(hubs)],'checkedLocations':checked,'unreadable':denied,
            'editorLaunched':False,'softwareInstalled':False,'licenseReadOrActivated':False,
            'unityProjectBuilt':False,'androidRuntimeTested':False,
            'limitation':'Checks PATH and common install/Hub metadata locations; does not search every portable location or prove license validity.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--editor',type=Path,help='Explicit Unity.exe location, only check files/modules')
    parser.add_argument('--output',type=Path,required=True,help='New JSON output file')
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    report=probe(args.editor)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
    print(json.dumps({key:report[key] for key in ('editorFound','editors','hubPaths','softwareInstalled','unityProjectBuilt')},indent=2))


if __name__=='__main__':main()
