"""Device probes for the selected pub.dev packages; never sends a share to a recipient."""
import argparse,hashlib,json,re,subprocess,sys,tarfile,time
from pathlib import Path
import xml.etree.ElementTree as ET
from stage1_device_check import installed_apk_sha256
from stage3_runtime_checks import wait_ready

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/pubdev_packages_20261216'
UI=BASE/'device/ui'
PACKAGE='com.example.object_3d_scanner'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=35).decode(errors='replace')
def ui(action,value):
    subprocess.run([sys.executable,str(ROOT/'tools/testing/stage3_device.py'),action,value,'--output-dir',str(UI)],check=True,timeout=45)
def wait_label(label,timeout=20):
    """Unity Back may return before Flutter accessibility becomes available."""
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            adb('shell','uiautomator','dump','--compressed','/sdcard/object3d_packages_wait.xml')
            tree=ET.fromstring(adb('exec-out','cat','/sdcard/object3d_packages_wait.xml'))
            if any(n.get('package')==PACKAGE and label in [n.get('text'),n.get('content-desc')] for n in tree.iter('node')):return
        except (subprocess.CalledProcessError,ET.ParseError):pass
        time.sleep(.4)
    raise TimeoutError('Flutter label not ready: '+label)
def events():
    value=adb('shell','pidof',PACKAGE).strip()
    if not value.isdecimal():raise RuntimeError('Flutter host not running')
    text=adb('logcat','-d','--pid='+value,'-v','threadtime')
    found=[]
    for line in text.splitlines():
        if 'SCAN_VIEWER ' not in line:continue
        try:found.append(json.loads(line.split('SCAN_VIEWER ',1)[1]))
        except ValueError:pass
    return found
def wait_camera(predicate,timeout=12,after=0):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        messages=events()[after:]
        if any(m.get('type')=='error' for m in messages):raise RuntimeError('Model Viewer reported error')
        matches=[m for m in messages if m.get('type') in ['ready','camera'] and predicate(m)]
        if matches:return matches[-1]
        time.sleep(.4)
    raise TimeoutError('Expected renderer camera event not observed')
def save(name,data):
    path=BASE/(name+'.json')
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['open-viewer','viewer-controls','share','integrity'])
    args=parser.parse_args()
    if args.mode=='open-viewer':
        ui('tap','Lịch sử phiên quét');ui('tap','Đối chứng Sceaux B - GĐ3');ui('tap','Mở mô hình 3D')
        value,log=wait_ready('833c4b6d-ed9e-4a94-82c2-a808caa12de4')
        (BASE/'unity-smoke.log').write_text(log,encoding='utf-8')
        ui('key','4');wait_label('Xem 3D ngay trong ứng dụng');ui('tap','Xem 3D ngay trong ứng dụng')
        initial=wait_camera(lambda m:m.get('type')=='ready',timeout=55)
        ui('snapshot','model_viewer_ready')
        save('model-viewer-device',{'package':'model_viewer_plus 1.10.0','ready':True,'initial':initial,'unitySmokePid':value})
    elif args.mode=='viewer-controls':
        initial=wait_camera(lambda m:m.get('type')=='ready')
        start=len(events())
        ui('tap','Phóng to')
        zoom=wait_camera(lambda m:abs(m.get('radius',0)/initial['radius']-.8)<.04,after=start)
        ui('snapshot','model_viewer_zoom')
        start=len(events())
        ui('tap','Thu nhỏ')
        out=wait_camera(lambda m:m.get('type')=='camera' and abs(m.get('radius',0)/initial['radius']-1)<.04,after=start)
        start=len(events())
        ui('tap','Xoay phải')
        rotated=wait_camera(lambda m:abs(m.get('theta',0)-initial['theta'])>.2,after=start)
        ui('snapshot','model_viewer_rotated')
        start=len(events())
        ui('tap','Đặt lại góc nhìn')
        reset=wait_camera(lambda m:abs(m.get('theta',0)-initial['theta'])<.02 and abs(m.get('radius',0)/initial['radius']-1)<.04,after=start)
        ui('snapshot','model_viewer_reset')
        save('model-viewer-controls',{'passed':True,'initial':initial,'zoom':zoom,'zoomOut':out,'rotated':rotated,'reset':reset})
    elif args.mode=='share':
        ui('key','4');wait_label('Xem 3D ngay trong ứng dụng');ui('key','4');wait_label('Xuất GLB');ui('tap','Xuất GLB')
        end=time.monotonic()+12;focus=''
        while time.monotonic()<end:
            focus='\n'.join(line for line in adb('shell','dumpsys','window').splitlines() if 'mCurrentFocus=' in line)
            if re.search(r'ChooserActivity|ResolverActivity',focus):break
            time.sleep(.4)
        else:raise RuntimeError('No native share chooser observed: '+focus)
        # Cancel only: no destination selection, communication or external upload.
        adb('shell','input','keyevent','4');time.sleep(.4)
        ui('snapshot','share_cancelled')
        raw=(UI/'share_cancelled.xml').read_text(encoding='utf-8')
        if 'Đã đóng bảng chia sẻ.' not in raw:raise RuntimeError('Native cancellation result not displayed')
        save('share-device',{'package':'share_plus 13.3.1','nativeChooserObserved':True,'cancelled':True,'destinationSelected':False,'fileSent':False,'focus':focus,'passed':True})
    else:
        installation=json.loads((BASE/'device_install/result.json').read_text(encoding='utf-8'))
        before=json.loads((BASE/'device_install/photos-before.json').read_text(encoding='utf-8'))
        draft=adb('exec-out','run-as',PACKAGE,'cat','app_flutter/photo_draft/draft.json')
        current=json.loads(draft)
        photos=[{'file':p['fileName'],'sha256':adb('shell','run-as',PACKAGE,'sha256sum','app_flutter/photo_draft/photos/'+p['fileName']).split()[0]} for p in current['photos']]
        history=[]
        with tarfile.open(ROOT/installation['backup']['file']) as archive:
            for member in archive:
                if member.isfile() and member.name.startswith('app_flutter/scan_transfer/history/'):
                    with archive.extractfile(member) as stream:expected=hashlib.file_digest(stream,'sha256').hexdigest()
                    actual=adb('shell','run-as',PACKAGE,'sha256sum',member.name).split()[0]
                    history.append({'file':member.name,'unchanged':actual==expected})
        report={'photoCount':len(photos),'allPhotoHashesUnchanged':photos==before['photos'],'batchUnchanged':current['id']==before['batchId'],
                'history':history,'installedApkSha256':installed_apk_sha256(PREFIX),'filesSent':False}
        report['passed']=report['allPhotoHashesUnchanged'] and report['batchUnchanged'] and all(h['unchanged'] for h in history) and report['installedApkSha256']==installation['apk']['sha256']
        save('device-final-integrity',report);print(json.dumps(report),flush=True)
        if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
