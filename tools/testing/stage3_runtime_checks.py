"""Repeat real Unity opens and capture rotation, restoring phone rotation preferences."""
import json,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/stage3_unity_20261215'
PACKAGE='com.example.object_3d_scanner'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=30).decode(errors='replace')
def ui(action,value):subprocess.run([sys.executable,str(ROOT/'tools/testing/stage3_device.py'),action,value],check=True,timeout=40,stdout=subprocess.DEVNULL)
def pid(name):
    result=subprocess.run([*PREFIX,'shell','pidof',name],capture_output=True,text=True,timeout=10)
    return result.stdout.strip()
def wait_ready(scan):
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        value=pid(PACKAGE+':unityviewer')
        if value.isdecimal():
            log=adb('logcat','-d','--pid='+value,'-v','threadtime')
            if 'OBJECT3D_VIEWER_ERROR' in log:raise RuntimeError('Unity reported GLB load error')
            if 'OBJECT3D_VIEWER_READY '+scan in log:return value,log
        time.sleep(.5)
    raise TimeoutError('Unity did not report READY for selected scan')
def main():
    fixture=json.loads((BASE/'fixtures_push/fixtures.json').read_text(encoding='utf-8'))['controls'][1]
    scan=fixture['entry']['scanId'];run=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    report={'scanId':scan,'testDataOnly':True,'hostPidBefore':pid(PACKAGE),'opens':[]}
    wait_ready(scan)
    for index in range(1,6):
        ui('key','4')
        if pid(PACKAGE)!=report['hostPidBefore']:raise RuntimeError('Flutter host process changed after Back')
        ui('tap','Mở Unity toàn màn hình')
        value,log=wait_ready(scan)
        (BASE/f'reopen_{run}_{index}.log').write_text(log,encoding='utf-8')
        ui('snapshot',f'reopen_{run}_{index}')
        memory=adb('shell','dumpsys','meminfo',PACKAGE+':unityviewer')
        (BASE/f'reopen_{run}_{index}_meminfo.txt').write_text(memory,encoding='utf-8')
        report['opens'].append({'index':index,'unityPid':value,'hostPidUnchanged':True,'ready':True})
        print('Reopen',index,'READY',value,flush=True)
    original={key:adb('shell','settings','get','system',key).strip() for key in ['accelerometer_rotation','user_rotation']}
    report['originalRotationPreferences']=original
    try:
        adb('shell','settings','put','system','accelerometer_rotation','0')
        adb('shell','settings','put','system','user_rotation','1')
        time.sleep(1)
        ui('snapshot','landscape_'+run)
        report['landscapeScreenshot']='ui/landscape_'+run+'.png'
    finally:
        for key,value in original.items():
            if value=='null':adb('shell','settings','delete','system',key)
            else:adb('shell','settings','put','system',key,value)
        report['rotationPreferencesRestored']=all(adb('shell','settings','get','system',key).strip()==value for key,value in original.items())
        (BASE/('runtime_checks_'+run+'.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)
if __name__=='__main__':main()
