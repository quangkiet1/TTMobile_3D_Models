"""Stage 1 device regression: backup, install-r, cold start/home checks, preserve photo hashes. Never uninstall or clear data."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import time
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
PACKAGE='com.example.object_3d_scanner'
LABELS=('Quét bằng camera','Tạo 3D từ ảnh')


def digest(path):
    with path.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()


def installed_apk_sha256(prefix):
    raw=subprocess.check_output([*prefix,'shell','pm','path',PACKAGE],timeout=20,text=True)
    paths=[line.removeprefix('package:').strip() for line in raw.splitlines() if line.startswith('package:') and line.strip().endswith('/base.apk')]
    if len(paths)!=1 or not re.fullmatch(r'/data/app/[a-zA-Z0-9_./=+~\-]+/base\.apk',paths[0]):
        raise RuntimeError('Unexpected installed APK path')
    value=subprocess.check_output([*prefix,'shell','sha256sum',paths[0]],timeout=30,text=True).split()[0]
    if not re.fullmatch(r'[0-9a-f]{64}',value):raise RuntimeError('Invalid installed APK hash')
    return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb',type=Path,required=True)
    parser.add_argument('--device',required=True)
    parser.add_argument('--apk',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_.:-]+',args.device):parser.error('Invalid device serial')
    out=args.output.resolve();out.relative_to(ROOT/'local_data')
    out.mkdir(parents=True,exist_ok=False)
    prefix=[str(args.adb.resolve()),'-s',args.device]
    report={'date':datetime.now(timezone.utc).isoformat(),'stage':1,'automatedDeviceChecksPassed':False,
            'visualReviewPassed':False,'uninstalled':False,'dataCleared':False,'photosCaptured':False,
            'photosImported':False,'reconstructionRequested':False,'device':args.device}

    def adb(*parts,timeout=60):
        return subprocess.check_output([*prefix,*parts],timeout=timeout,stderr=subprocess.STDOUT)

    def snapshot():
        raw=adb('exec-out','run-as',PACKAGE,'cat','app_flutter/photo_draft/draft.json')
        draft=json.loads(raw)
        photos=[]
        for photo in draft['photos']:
            name=photo['fileName']
            if not re.fullmatch(r'photo_[0-9a-z_]+\.(jpg|png)',name):raise ValueError('Unexpected photo filename')
            value=adb('shell','run-as',PACKAGE,'sha256sum','app_flutter/photo_draft/photos/'+name).decode().split()[0]
            if value!=photo['sha256']:raise RuntimeError('Stored photo checksum mismatch')
            photos.append({'file':name,'sha256':value})
        return {'batchId':draft['id'],'draftSha256':hashlib.sha256(raw).hexdigest(),'photos':photos}

    def bounds(node):
        values=[int(v) for v in re.findall(r'\d+',node.get('bounds',''))]
        if len(values)!=4:raise ValueError('Missing UI bounds')
        return values

    def home(label):
        adb('shell','am','force-stop',PACKAGE)
        launch=adb('shell','am','start','-W','-n',PACKAGE+'/.MainActivity').decode(errors='replace')
        (out/(label+'-launch.log')).write_text(launch,encoding='utf-8')
        if 'Error:' in launch:raise RuntimeError('App launch failed')
        seen={}; title=False; captures=[]
        for attempt in range(6):
            remote=f'/sdcard/object3d_stage1_{out.parent.name}_{label}_{attempt}.xml'
            dump=adb('shell','uiautomator','dump','--compressed',remote,timeout=25)
            try: raw=adb('exec-out','cat',remote,timeout=10)
            except subprocess.CalledProcessError:
                time.sleep(1);continue
            tree=ET.fromstring(raw)
            nodes=[n for n in tree.iter('node') if n.get('package')==PACKAGE]
            if not nodes:
                time.sleep(1);continue
            parents={c:p for p in tree.iter() for c in p}
            title=title or any('Quét vật thể 3D' in (n.get('text','')+' '+n.get('content-desc','')) for n in nodes)
            for text in LABELS:
                for node in nodes:
                    if text not in (node.get('text','')+' '+node.get('content-desc','')):continue
                    button=node
                    while button.get('clickable')!='true' and button in parents:button=parents[button]
                    if button.get('clickable')=='true' and button.get('enabled')=='true':
                        seen[text]={'enabled':True,'clickable':True,'bounds':button.get('bounds')}
            name=f'{label}-{attempt}'
            (out/(name+'.xml')).write_bytes(raw)
            (out/(name+'.png')).write_bytes(adb('exec-out','screencap','-p'))
            captures.append(name+'.png')
            if title and all(text in seen for text in LABELS):break
            scrolling=next((n for n in nodes if n.get('scrollable')=='true'),None)
            if scrolling is None:
                time.sleep(1);continue
            x1,y1,x2,y2=bounds(scrolling); x=(x1+x2)//2
            adb('shell','input','swipe',str(x),str(y1+(y2-y1)*3//4),str(x),str(y1+(y2-y1)//3),'350')
        pid=adb('shell','pidof',PACKAGE).decode().strip().split()[0]
        if not pid.isdecimal():raise RuntimeError('App is not running')
        crash=adb('logcat','-b','crash','-d','--pid',pid,'-v','brief').decode(errors='replace')
        (out/(label+'-crash.log')).write_text(crash,encoding='utf-8')
        passed=title and all(text in seen for text in LABELS) and not re.search(r'FATAL EXCEPTION|Fatal signal',crash)
        return {'passed':passed,'homeTitleObserved':title,'buttons':seen,'pid':pid,'screenshots':captures,'fatalCrashFound':bool(re.search(r'FATAL EXCEPTION|Fatal signal',crash))}

    try:
        before=snapshot()
        (out/'photos-before.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
        backup=out/'app_flutter-before.tar'
        with backup.open('wb') as stream:
            subprocess.run([*prefix,'exec-out','run-as',PACKAGE,'tar','-cf','-','app_flutter'],stdout=stream,stderr=subprocess.PIPE,check=True,timeout=120)
        with tarfile.open(backup) as archive:
            members=archive.getnames()
            if not members or any(not n.startswith('app_flutter') or '..' in Path(n).parts for n in members):raise RuntimeError('Backup validation failed')
            expected={p['file']:p['sha256'] for p in before['photos']}
            for member in archive:
                if member.isfile() and member.name.startswith('app_flutter/photo_draft/photos/') and Path(member.name).name in expected:
                    with archive.extractfile(member) as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==expected.pop(Path(member.name).name)
            if expected:raise RuntimeError('Original photos missing from backup')
        report['backup']={'file':str(backup.relative_to(ROOT)),'bytes':backup.stat().st_size,'sha256':digest(backup),'verified':True}
        print('BACKUP_VERIFIED',flush=True)
        apk=out/'app-stage1-debug.apk';shutil.copy2(args.apk,apk)
        report['apk']={'file':str(apk.relative_to(ROOT)),'bytes':apk.stat().st_size,'sha256':digest(apk)}
        installed=adb('install','-r',str(apk),timeout=180).decode(errors='replace')
        (out/'install.log').write_text(installed,encoding='utf-8')
        if 'Success' not in installed:raise RuntimeError('install-r did not succeed')
        report['installedApkSha256']=installed_apk_sha256(prefix)
        report['installedApkHashMatches']=report['installedApkSha256']==report['apk']['sha256']
        if not report['installedApkHashMatches']:raise RuntimeError('Installed APK differs from tested build')
        print('INSTALL_R_SUCCESS',flush=True)
        if snapshot()!=before:raise RuntimeError('Photo draft changed during install')
        report['firstLaunch']=home('first')
        report['secondLaunch']=home('second')
        after=snapshot()
        (out/'photos-after.json').write_text(json.dumps(after,indent=2),encoding='utf-8')
        report['photoCount']=len(after['photos']);report['allPhotoHashesUnchanged']=after==before
        report['automatedDeviceChecksPassed']=report['firstLaunch']['passed'] and report['secondLaunch']['passed'] and after==before
    except Exception as error:
        report['error']=str(error)
    finally:
        (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':report['automatedDeviceChecksPassed'],'visualReviewPending':True,'report':str(out/'result.json'),'error':report.get('error')},ensure_ascii=False),flush=True)
    raise SystemExit(0 if report['automatedDeviceChecksPassed'] else 1)


if __name__=='__main__':main()
