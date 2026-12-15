"""Add labelled public reconstruction controls to a backed-up debug app; never alter user scans."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'com.example.object_3d_scanner'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--adb',type=Path,required=True)
    parser.add_argument('--device',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--backup-result',type=Path,required=True)
    args=parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_.:-]+',args.device):raise ValueError('Invalid device')
    output=args.output.resolve();output.relative_to(ROOT/'local_data')
    if output.exists():raise FileExistsError(output)
    backup=json.loads(args.backup_result.read_text(encoding='utf-8'))
    if not backup.get('backup',{}).get('verified') or not backup.get('allPhotoHashesUnchanged'):
        raise ValueError('Complete verified backup/device installation check first')
    output.mkdir(parents=True)
    prefix=[str(args.adb),'-s',args.device]
    def adb(*parts,input=None):
        return subprocess.run([*prefix,*parts],input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=90).stdout
    def put(relative,data):
        if not re.fullmatch(r'app_flutter/scan_transfer/(history/)?[a-z0-9_.-]+',relative):raise ValueError(relative)
        exists=subprocess.run([*prefix,'shell','run-as',PACKAGE,'test','-e',relative],capture_output=True,timeout=10)
        if exists.returncode==0:raise FileExistsError(relative)
        local=output/Path(relative).name
        local.write_bytes(data)
        remote='/data/local/tmp/object3d_stage3_'+Path(relative).name
        adb('push',str(local),remote)
        try:
            adb('shell','run-as',PACKAGE,'cp',remote,relative)
        finally:
            adb('shell','rm',remote)
        actual=adb('shell','run-as',PACKAGE,'sha256sum',relative).decode().split()[0]
        if actual!=hashlib.sha256(data).hexdigest():raise RuntimeError('Device copy mismatch')
    adb('shell','am','force-stop',PACKAGE)
    adb('shell','run-as',PACKAGE,'mkdir','-p','app_flutter/scan_transfer/history')
    controls=[('A',ROOT/'local_data/runs/control_9_real_photos_20261213/model.glb',99880),
              ('B',ROOT/'local_data/test_runs/stage2_retest_20261215T032122Z/public_control_9_after_fixes/model.glb',99936)]
    records=[]
    for label,path,triangles in controls:
        data=path.read_bytes();scan=str(uuid.uuid4());now=datetime.now(timezone.utc).isoformat()
        if data[:4]!=b'glTF':raise ValueError('Not a GLB')
        entry={'version':1,'requestId':scan,'scanId':scan,'name':f'Đối chứng Sceaux {label} - GĐ3',
               'baseUrl':'http://127.0.0.1:8001','createdAt':now,'updatedAt':now,'finishedAt':now,
               'imageCount':9,'source':'photos','status':'completed','error':None,'errorCode':None,
               'model':{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'triangles':triangles},
               'modelFile':f'model_{scan}.glb','dateEstimated':False,'isTestData':True,'flipUpright':False}
        print('Adding labelled control '+label,flush=True)
        model=f'app_flutter/scan_transfer/model_{scan}.glb'
        history=f'app_flutter/scan_transfer/history/entry_{scan}.json'
        put(model,data);put(history,json.dumps(entry,ensure_ascii=False).encode())
        records.append({'entry':entry,'source':str(path.relative_to(ROOT)), 'deviceModel':model,'deviceHistory':history})
    (output/'fixtures.json').write_text(json.dumps({'testDataOnly':True,'existingEntriesReplaced':False,'controls':records},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'labelledControlsAdded':len(records),'report':str(output/'fixtures.json')}))


if __name__=='__main__':main()
