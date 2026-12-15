"""Exercise missing/corrupt GLB recovery on a labelled control only; restore in finally."""
import hashlib,json,subprocess,sys,time
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/stage3_unity_20261215'
PACKAGE='com.example.object_3d_scanner'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']

def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=45)
def ui(action,value):
    subprocess.run([sys.executable,str(ROOT/'tools/testing/stage3_device.py'),action,value],check=True,timeout=45)
def main():
    run=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    fixture=json.loads((BASE/'fixtures_push/fixtures.json').read_text(encoding='utf-8'))['controls'][1]
    entry=fixture['entry'];relative=fixture['deviceModel']
    assert entry['isTestData'] and relative=='app_flutter/scan_transfer/model_'+entry['scanId']+'.glb'
    expected=entry['model']['sha256']
    def digest():return adb('shell','run-as',PACKAGE,'sha256sum',relative).decode().split()[0]
    if digest()!=expected:raise RuntimeError('Refusing to modify a changed fixture')
    backup=relative+'.stage3-original'
    exists=subprocess.run([*PREFIX,'shell','run-as',PACKAGE,'test','-e',backup],capture_output=True,timeout=10)
    if exists.returncode==0:raise FileExistsError(backup)
    report={'testDataOnly':True,'scanId':entry['scanId'],'userFilesModified':False,'cases':[]}
    adb('shell','run-as',PACKAGE,'mv',relative,backup)
    try:
        ui('tap','Mở Unity toàn màn hình')
        missing='missing_control_b_'+run
        ui('snapshot',missing)
        raw=(BASE/('ui/'+missing+'.xml')).read_bytes()
        assert 'Không mở được Unity hoặc GLB đã thay đổi' in raw.decode('utf-8')
        report['cases'].append({'case':'missing','passed':True,'unityLaunched':False})
        original=(ROOT/fixture['source']).read_bytes()
        assert hashlib.sha256(original).hexdigest()==expected
        damaged=bytearray(original);damaged[64]^=1
        local=BASE/'corrupt-control-b.bin';local.write_bytes(damaged)
        remote='/data/local/tmp/object3d_stage3_corrupt_control_b.bin'
        adb('push',str(local),remote)
        try:adb('shell','run-as',PACKAGE,'cp',remote,relative)
        finally:adb('shell','rm',remote)
        assert digest()!=expected
        ui('tap','Thử mở lại')
        corrupt='corrupt_control_b_'+run
        ui('snapshot',corrupt)
        raw=(BASE/('ui/'+corrupt+'.xml')).read_bytes()
        assert 'Không mở được GLB đã lưu' in raw.decode('utf-8')
        report['cases'].append({'case':'corrupt_checksum','passed':True,'unityLaunched':False})
    finally:
        adb('shell','run-as',PACKAGE,'mv',backup,relative)
        report['originalControlRestored']=digest()==expected
        (BASE/('invalid-file-results_'+run+'.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        (BASE/'invalid-file-results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    assert report['originalControlRestored']
    ui('tap','Thử mở lại')
    print('Missing and corrupt controls rejected; original control restored; valid retry requested.')

if __name__=='__main__':main()
