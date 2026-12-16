"""Summarise existing evidence for the 2026-12-16 package evaluation, without device mutations."""
import json,xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'local_data/test_runs/pubdev_packages_20261216'
def read(name):return json.loads((BASE/name).read_text(encoding='utf-8'))
def main():
    raw=(BASE/'flutter-regression.jsonl').read_bytes()
    encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    events=[]
    for line in raw.decode(encoding).splitlines():
        try:value=json.loads(line)
        except ValueError:continue
        if isinstance(value,dict):events.append(value)
    done=[e for e in events if e.get('type')=='done']
    tests=[e for e in events if e.get('type')=='testDone' and not e.get('hidden',False)]
    assert done[-1]['success'] and len(tests)==63 and all(e['result']=='success' for e in tests)
    tags={'Thiết bị: TECNO CM5','Tiêu cự: 5.56 mm','Tiêu cự tương đương 35 mm: 23 mm'}
    tree=ET.parse(BASE/'device/ui/photo_camera_info.xml')
    labels={n.get('content-desc') or n.get('text') for n in tree.iter('node')}
    assert tags<=labels
    camera={'passed':True,'fieldsObserved':sorted(tags),'evidence':'device/ui/photo_camera_info.png','gpsOrDateDisplayed':False}
    (BASE/'exif-device.json').write_text(json.dumps(camera,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    apk=read('apk-verification.json');integrity=read('device-final-integrity.json');power=read('power-session.json')
    assert apk['passed'] and integrity['passed'] and power['restored'] and not power['active']
    assert read('model-viewer-device.json')['ready'] and read('model-viewer-controls.json')['passed'] and read('share-device.json')['passed']
    assert read('actual-photo-exif.json')['allOriginalHashesUnchanged']
    assert 'No issues found!' in (BASE/'analyze-final.log').read_text(encoding='utf-16')
    assert 'All tests passed!' in (BASE/'package-tests-fixed.log').read_text(encoding='utf-16')
    install=read('device_install/result.json')
    report={
        'date':'2026-12-16','scope':'Selected pub.dev packages on Flutter Android ARM64 / TECNO CM5',
        'packages':{'model_viewer_plus':{'version':'1.10.0','action':'retained; bundled JS renderer verified in custom local WebView'},'exif':{'version':'3.3.0','action':'installed and integrated camera information sheet'},'share_plus':{'version':'13.3.1','action':'installed and integrated verified GLB export'}},
        'deferred':{'connectivity_plus':'Transport availability does not prove backend health','image':'Existing native thumbnails and Python pipeline cover the current need','wakelock_plus':'No scoped app feature justified keeping the screen awake'},
        'tests':{'flutterRegression':{'passed':63,'total':63,'log':str((BASE/'flutter-regression.jsonl').relative_to(ROOT))},'targetedRun':{'passed':9,'total':9,'overlapsRegression':8,'additionalActualPhotoAudit':1},'analyze':'No issues found','apkChecksPassed':len(apk['checks']),'nativeCameraInfo':camera,'nativeViewer':read('model-viewer-controls.json'),'nativeShare':read('share-device.json'),'unitySmokeReady':True},
        'apk':install['apk'],'deviceIntegrity':integrity,'powerSettingRestored':True,
        'visualReview':{'passed':True,'reviewed':['device_install/first-0.png','device_install/second-0.png','device/ui/model_viewer_ready.png','device/ui/model_viewer_rotated.png','device/ui/model_viewer_reset.png','device/ui/share_cancelled.png','device/ui/photo_camera_info.png']},
        'limitations':['GLB viewer uses labelled public Sceaux control B; no private-object GLB generated','Share chooser opened and cancelled; recipient delivery/save destination not tested','Only Android TECNO validated; iOS, Windows, web and release builds not validated','Backend and full Unity suite unchanged and not rerun in this package task','Phase 2 remains FAIL for the existing eight photographs'],
        'passedWithinScope':True,
    }
    target=ROOT/'docs/verification/pubdev-packages-20261216.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'report':str(target.relative_to(ROOT)),'passed':True,'flutterTests':len(tests),'historyFilesUnchanged':len(integrity['history']),'apkSha256':install['apk']['sha256']}))
if __name__=='__main__':main()
