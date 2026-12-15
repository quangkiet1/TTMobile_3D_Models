"""Run repeatable project checks and record evidence. Missing Unity is never a pass."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New directory beneath local_data')
    parser.add_argument('--flutter-sdk', type=Path)
    parser.add_argument('--jdk', type=Path)
    parser.add_argument('--unity-editor', type=Path)
    parser.add_argument('--build-apk', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    output.relative_to(ROOT/'local_data')
    output.mkdir(parents=True, exist_ok=False)
    sdk = args.flutter_sdk
    if not sdk:
        properties = (ROOT/'android/local.properties').read_text(encoding='utf-8')
        match = re.search(r'^flutter.sdk=(.+)$', properties, re.M)
        if match: sdk = Path(match[1].strip().replace('\\\\','\\'))
    if not sdk: parser.error('Set --flutter-sdk')
    dart = sdk/'bin/cache/dart-sdk/bin'/('dart.exe' if os.name=='nt' else 'dart')
    flutter = [str(dart),str(sdk/'bin/cache/flutter_tools.snapshot')]
    checks = []

    def run(name, command, env=None, timeout=1800):
        start = time.monotonic()
        log = output/(name+'.log')
        print('RUN',name,flush=True)
        try:
            with log.open('w',encoding='utf-8') as stream:
                result = subprocess.run(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT,
                                        encoding='utf-8',timeout=timeout)
            code = result.returncode
        except (OSError,subprocess.TimeoutExpired) as error:
            with log.open('a',encoding='utf-8') as stream: stream.write('\n'+str(error))
            code = -1
        item = {'name':name,'exitCode':code,'passed':code==0,'seconds':round(time.monotonic()-start,2),
                'log':str(log.relative_to(ROOT)),'command':command}
        checks.append(item)
        print(name, 'PASS' if item['passed'] else 'FAIL',flush=True)
        return item

    run('python',[sys.executable,'-m','pytest','backend/tests','tools/photogrammetry/tests','tools/dev/tests',
                  '-q','-o','cache_dir='+str(output/'pytest-cache'),'--basetemp='+str(output/'pytest-temp'),'--junitxml='+str(output/'python.xml')])
    run('dependencies',[sys.executable,'-m','pip','check'])
    run('analyze',[str(dart),'analyze','lib','test','integration_test'])
    run('flutter',[*flutter,'test','--no-pub','--machine'])
    java = [sys.executable,'tools/unity/check_java.py','--output',str(output/'java')]
    if args.jdk: java += ['--jdk',str(args.jdk)]
    run('java',java)
    if args.build_apk:
        run('apk',[*flutter,'build','apk','--debug','--no-pub','--dart-define=BACKEND_URL=http://127.0.0.1:8001'])
    unity = {'status':'not_requested_in_this_run','testsExecuted':False,'androidDeviceTested':False}
    if args.unity_editor:
        if args.unity_editor.is_file():
            item = run('unity-editmode',[str(args.unity_editor.resolve()),'-batchmode','-nographics',
                '-projectPath',str(ROOT/'unity/Viewer'),'-runTests','-testPlatform','EditMode',
                '-testResults',str(output/'unity-editmode.xml'),'-logFile',str(output/'unity-editor.log')])
            xml = output/'unity-editmode.xml'
            verified = False
            if xml.is_file():
                result = ET.parse(xml).getroot()
                verified = result.attrib.get('result')=='Passed' and int(result.attrib.get('total','0'))>=6
            unity.update(status='editmode_passed_runtime_pending' if item['passed'] and verified else 'editmode_failed_or_not_executed',
                         testsExecuted=verified)
        else: unity['status']='editor_path_missing'
    report = {'time':datetime.now(timezone.utc).isoformat(),'checks':checks,
              'softwareChecksPassed':all(c['passed'] for c in checks),'unity':unity,
              'stage2UserObjectPassed':False,'stage3Accepted':False,
              'note':'Phone Unity mesh/texture/orbit/zoom/lifecycle checks must be recorded separately.'}
    xml = output/'python.xml'
    if xml.is_file(): report['pythonTestCount']=sum(int(s.attrib.get('tests','0')) for s in ET.parse(xml).getroot().iter('testsuite'))
    success_ids=set()
    for line in (output/'flutter.log').read_text(encoding='utf-8',errors='replace').splitlines():
        try:
            event=json.loads(line)
            if not isinstance(event,dict): continue
            if event.get('type')=='testDone' and not event.get('hidden') and event.get('result')=='success': success_ids.add(event['testID'])
        except (ValueError,KeyError): pass
    report['flutterTestCount']=len(success_ids)
    (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'report':str(output/'result.json'),'softwareChecksPassed':report['softwareChecksPassed'],
                      'stage3Accepted':False},ensure_ascii=False))
    raise SystemExit(0 if report['softwareChecksPassed'] else 1)


if __name__=='__main__': main()
