"""Verify preserved photos, original history, fixture hashes and installed APK after stage 3."""
import argparse,hashlib,json,subprocess,sys,tarfile
from pathlib import Path
from stage1_device_check import installed_apk_sha256

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/stage3_unity_20261215'
PACKAGE='com.example.object_3d_scanner'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=30)
def digest(relative):return adb('shell','run-as',PACKAGE,'sha256sum',relative).decode().split()[0]
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install-report',type=Path,default=BASE/'device_install_canonical/result.json')
    args=parser.parse_args()
    before=json.loads((BASE/'device_install/photos-before.json').read_text(encoding='utf-8'))
    draft=adb('exec-out','run-as',PACKAGE,'cat','app_flutter/photo_draft/draft.json')
    current=json.loads(draft)
    photos=[{'file':p['fileName'],'sha256':digest('app_flutter/photo_draft/photos/'+p['fileName'])} for p in current['photos']]
    report={'photoCount':len(photos),'photosUnchanged':current['id']==before['batchId'] and photos==before['photos'],
            'draftJsonUnchanged':hashlib.sha256(draft).hexdigest()==before['draftSha256'],'originalHistoryFiles':[],'controls':[]}
    with tarfile.open(BASE/'device_install/app_flutter-before.tar') as archive:
        for member in archive:
            if member.isfile() and member.name.startswith('app_flutter/scan_transfer/history/'):
                with archive.extractfile(member) as stream:expected=hashlib.file_digest(stream,'sha256').hexdigest()
                actual=digest(member.name)
                report['originalHistoryFiles'].append({'file':member.name,'unchanged':actual==expected})
    fixture=json.loads((BASE/'fixtures_push/fixtures.json').read_text(encoding='utf-8'))
    for control in fixture['controls']:
        report['controls'].append({'scanId':control['entry']['scanId'],'sha256Matches':digest(control['deviceModel'])==control['entry']['model']['sha256']})
    install=json.loads(args.install_report.read_text(encoding='utf-8'))
    report['installReport']=str(args.install_report.resolve().relative_to(ROOT))
    report['installedApkSha256']=installed_apk_sha256(PREFIX)
    report['installedApkMatches']=report['installedApkSha256']==install['apk']['sha256']
    report['passed']=report['photosUnchanged'] and report['draftJsonUnchanged'] and report['installedApkMatches'] and all(x['unchanged'] for x in report['originalHistoryFiles']) and all(x['sha256Matches'] for x in report['controls'])
    (BASE/'final-integrity.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)
    if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
