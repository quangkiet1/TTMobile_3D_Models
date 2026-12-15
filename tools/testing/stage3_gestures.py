"""Measure visible model changes for orbit, two-pointer zoom and repeatable reset."""
import json,subprocess,sys,time
from pathlib import Path
import numpy as np
from PIL import Image
from stage3_runtime_checks import wait_ready

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/stage3_unity_20261215'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=40).decode(errors='replace')
def ui(action,value):subprocess.run([sys.executable,str(ROOT/'tools/testing/stage3_device.py'),action,value],check=True,timeout=40,stdout=subprocess.DEVNULL)
def main():
    fixture=json.loads((BASE/'fixtures_push/fixtures.json').read_text(encoding='utf-8'))['controls'][1]
    scan=fixture['entry']['scanId'];unity_pid,_=wait_ready(scan)
    run=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime());images={}
    def capture(label):
        name='gestures_'+run+'_'+label;ui('snapshot',name)
        path=BASE/'ui'/ (name+'.png');images[label]=np.asarray(Image.open(path).convert('RGB'))
        return path
    capture('initial');height,width=images['initial'].shape[:2]
    if height<width:raise RuntimeError('Use portrait for this controlled gesture test')
    adb('shell','input','tap',str(int(width*.72)),str(int(height*.10)))
    capture('baseline')
    adb('shell','input','swipe',str(int(width*.35)),str(int(height*.63)),str(int(width*.70)),str(int(height*.65)),'650')
    capture('orbit')
    for label,start,end in [('zoom_in','.10','.25'),('zoom_out','.25','.10')]:
        receipt=adb('shell','am','instrument','-w','-e','width',str(width),'-e','height',str(height),'-e','start',start,'-e','end',end,
                    'com.example.object3d.gesturetest/com.example.object_3d_scanner.ViewerGestureInstrumentation')
        if 'two_pointer_events_injected' not in receipt:raise RuntimeError(receipt)
        (BASE/('gesture_'+run+'_'+label+'.log')).write_text(receipt,encoding='utf-8')
        capture(label)
    adb('shell','input','tap',str(int(width*.72)),str(int(height*.10)))
    capture('reset')
    metrics={};top=int(height*.18);bottom=height-100
    for label,arr in images.items():
        roi=arr[top:bottom,20:width-20]
        colours,counts=np.unique(roi.reshape(-1,3),axis=0,return_counts=True)
        background=colours[np.argmax(counts)]
        mask=np.max(np.abs(roi.astype(np.int16)-background.astype(np.int16)),axis=2)>10
        ys,xs=np.nonzero(mask)
        metrics[label]={'foregroundPixels':int(mask.sum()),'bbox':[int(xs.min()+20),int(ys.min()+top),int(xs.max()+20),int(ys.max()+top)] if len(xs) else None}
    orbit_changed=float(np.mean(np.max(np.abs(images['orbit'][top:bottom].astype(np.int16)-images['baseline'][top:bottom].astype(np.int16)),axis=2)>10))
    reset_changed=float(np.mean(np.max(np.abs(images['reset'][top:bottom].astype(np.int16)-images['baseline'][top:bottom].astype(np.int16)),axis=2)>10))
    zoom_ratio=metrics['zoom_in']['foregroundPixels']/metrics['orbit']['foregroundPixels']
    out_ratio=metrics['zoom_out']['foregroundPixels']/metrics['orbit']['foregroundPixels']
    end_pid,_=wait_ready(scan)
    report={'run':run,'metrics':metrics,'orbitChangedPixelFraction':orbit_changed,'resetChangedPixelFraction':reset_changed,
            'zoomForegroundRatio':zoom_ratio,'zoomOutVsOrbitRatio':out_ratio,'unityPidUnchanged':unity_pid==end_pid,
            'passed':orbit_changed>.01 and reset_changed<.01 and zoom_ratio>1.5 and .8<out_ratio<1.2 and unity_pid==end_pid}
    (BASE/('gestures_'+run+'.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)
    if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
