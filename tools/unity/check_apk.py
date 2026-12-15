"""Verify that the Flutter APK actually contains the ARM64 Unity player and only the host launcher."""
import argparse,hashlib,json,re,subprocess,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk',type=Path,required=True)
    parser.add_argument('--aapt2',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve();output.relative_to(ROOT/'local_data')
    if output.exists():raise FileExistsError(output)
    checks=[]
    with zipfile.ZipFile(args.apk) as archive:
        for name in ['lib/arm64-v8a/libunity.so','lib/arm64-v8a/libil2cpp.so','lib/arm64-v8a/libmain.so','lib/arm64-v8a/libflutter.so']:
            checks.append({'check':name,'passed':name in archive.namelist() and archive.getinfo(name).file_size>0})
        checks.append({'check':'unity_player_data','passed':any(p.startswith('assets/bin/Data/') for p in archive.namelist())})
        checks.append({'check':'no_fixed_glb_bundled','passed':not any(p.lower().endswith('.glb') for p in archive.namelist())})
    result=subprocess.run([str(args.aapt2),'dump','xmltree',str(args.apk.resolve()),'--file','AndroidManifest.xml'],capture_output=True,text=True,encoding='utf-8',errors='replace',check=True)
    text=result.stdout
    # aapt2 prints both decoded and Raw strings on each attribute line.
    launcher_lines=[line for line in text.splitlines() if 'android.intent.category.LAUNCHER' in line]
    checks.append({'check':'one_launcher','passed':len(launcher_lines)==1})
    blocks=re.split(r'(?=E: activity \()',text)
    activity=next((b for b in blocks if 'com.example.object3d.viewer.ScanUnityActivity' in b), '')
    checks.append({'check':'private_separate_unity_activity','passed':bool(activity) and ':unityviewer' in activity and bool(re.search(r'android:exported[^\n]*(?:false|0x0)',activity))})
    checks.append({'check':'no_microphone_or_shared_write_permission','passed':'android.permission.RECORD_AUDIO' not in text and 'android.permission.WRITE_EXTERNAL_STORAGE' not in text})
    with args.apk.open('rb') as stream:sha=hashlib.file_digest(stream,'sha256').hexdigest()
    report={'apk':str(args.apk),'bytes':args.apk.stat().st_size,'sha256':sha,'checks':checks,'passed':all(c['passed'] for c in checks)}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.with_suffix('.manifest.txt').write_text(text,encoding='utf-8')
    output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)
    raise SystemExit(0 if report['passed'] else 1)
if __name__=='__main__':main()
