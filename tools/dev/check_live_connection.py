"""Verify watcher recovery of ONLY this project's adb reverse; never starts a scan."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.dev.connect import DevConnection


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    dev=DevConnection()
    health=dev.health()
    assert health and health['workerOnline']
    assert not any(health['counts'].get(s,0) for s in ('queued','processing')), 'Wait for an idle queue before testing reverse recovery'
    devices,_=dev.connect_devices()
    assert devices,'Connect one authorized Android device first'
    before=dev.records()
    port=f'tcp:{dev.port}'
    recovered=[]
    for serial in devices:
        dev.adb_call('-s',serial,'reverse','--remove',port)
        started=time.monotonic()
        while time.monotonic()-started<12:
            listing=dev.adb_call('-s',serial,'reverse','--list')
            if any(line.split()[-2:]==[port,port] for line in listing.splitlines()):
                recovered.append({'device':serial,'restoredSeconds':round(time.monotonic()-started,3)})
                break
            time.sleep(.25)
        else:
            # Leave the phone usable even when the test finds a broken watcher.
            dev.adb_call('-s',serial,'reverse',port,port)
            raise AssertionError('Watcher did not automatically restore project reverse mapping')
    repeated=subprocess.run([sys.executable,str(ROOT/'tools/dev/connect.py'),'--once'],capture_output=True,text=True,timeout=20)
    assert repeated.returncode==0,repeated.stdout+repeated.stderr
    assert 'DEV_READY' in repeated.stdout
    after=dev.records()
    assert before==after,'Repeated preparation must reuse existing API/worker PIDs'
    current=dev.health()
    assert current['counts']==health['counts'],'This check must not submit/reconstruct any object'
    result={'passed':True,'apiOnline':True,'workerOnline':True,'reverseRecovery':recovered,
            'repeatedStartReusedSameProcesses':True,'requestCountsUnchanged':True,
            'apiPid':after.get('api',{}).get('pid'),'workerPid':after.get('worker',{}).get('pid'),
            'repeatOutput':repeated.stdout.strip()}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
