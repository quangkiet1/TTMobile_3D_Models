"""Check a generated Unity Android export. Does not claim a Gradle build or phone render passed."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
ANDROID = '{http://schemas.android.com/apk/res/android}'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, required=True)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--preparation', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--java-check', type=Path, required=True)
    parser.add_argument('--editmode-results', type=Path, required=True)
    args = parser.parse_args()
    export = args.export.resolve()
    export.relative_to(ROOT/'local_data/unity_exports')
    output = args.output.resolve()
    output.relative_to(ROOT/'local_data')
    if output.exists(): raise FileExistsError(output)
    required = ['build.gradle', 'settings.gradle', 'gradle/wrapper/gradle-wrapper.properties',
                'launcher/build.gradle', 'unityLibrary/build.gradle', 'unityLibrary/src/main/AndroidManifest.xml']
    checks = []
    for name in required:
        path = export/name
        checks.append({'check':name,'passed':path.is_file() and path.stat().st_size>0})
    activities = list(export.rglob('ScanUnityActivity.java'))
    checks.append({'check':'custom_java_activity_exported','passed':len(activities)==1})
    checks.append({'check':'custom_java_activity_in_unity_gradle_source_set','passed':len(activities)==1 and activities[0].is_relative_to(export/'unityLibrary/src/main/java')})
    activity_manifest = None
    for manifest in export.rglob('AndroidManifest.xml'):
        tree = ET.parse(manifest)
        for activity in tree.iter('activity'):
            if activity.attrib.get(ANDROID+'name')=='com.example.object3d.viewer.ScanUnityActivity':
                activity_manifest = str(manifest.relative_to(export))
                checks.append({'check':'activity_not_exported','passed':activity.attrib.get(ANDROID+'exported')=='false'})
                checks.append({'check':'activity_separate_process','passed':activity.attrib.get(ANDROID+'process')==':unityviewer'})
    checks.append({'check':'custom_activity_manifest_exported','passed':activity_manifest is not None})
    native = list(export.glob('unityLibrary/src/main/jniLibs/arm64-v8a/libunity.so'))
    checks.append({'check':'arm64_unity_engine_present','passed':len(native)==1 and native[0].stat().st_size>0})
    data = export/'unityLibrary/src/main/assets/bin/Data'
    checks.append({'check':'unity_player_data_present','passed':data.is_dir() and any(p.is_file() for p in data.rglob('*'))})
    log = args.log.read_text(encoding='utf-8',errors='replace')
    checks.append({'check':'export_success_marker','passed':'OBJECT3D_UNITY_EXPORT_OK ' in log})
    prep = json.loads(args.preparation.read_text(encoding='utf-8'))
    original = Path(prep['sourceProject'])
    unchanged = all((original/item['file']).is_file() and digest(original/item['file'])==item['sha256']
                    for item in prep['copiedFiles'] if item['file'].startswith(('Assets/','ProjectSettings/')) and not item['file'].endswith('.meta'))
    checks.append({'check':'original_assets_and_project_settings_unchanged','passed':unchanged})
    expected_manifest = next(item for item in prep['copiedFiles'] if item['file']=='Packages/manifest.json')
    checks.append({'check':'original_manifest_matches_intentional_jni_fix','passed':digest(original/'Packages/manifest.json')==expected_manifest['sha256']})
    tests = args.editmode_results.resolve()
    tests.relative_to(ROOT)
    xml = ET.parse(tests).getroot()
    checks.append({'check':'six_real_unity_editmode_tests_passed','passed':xml.attrib.get('result')=='Passed' and int(xml.attrib.get('passed','0'))==6 and int(xml.attrib.get('failed','-1'))==0})
    java=json.loads(args.java_check.read_text(encoding='utf-8'))
    checks.append({'check':'exported_java_activity_compiles_against_real_unity_sdk','passed':java.get('passed') is True and java.get('exitCode')==0})
    files = [p for p in export.rglob('*') if p.is_file()]
    report = {'time':datetime.now(timezone.utc).isoformat(),'export':str(export.relative_to(ROOT)),
              'passed':all(c['passed'] for c in checks),'checks':checks,
              'activityManifest':activity_manifest,'fileCount':len(files),'bytes':sum(p.stat().st_size for p in files),
              'keyFiles':[{'file':str((export/name).relative_to(ROOT)), 'sha256':digest(export/name)} for name in required if (export/name).is_file()],
              'unityEditmodeXml':str(tests.relative_to(ROOT)),'log':str(args.log.resolve().relative_to(ROOT)),
              'javaCheck':str(args.java_check.resolve().relative_to(ROOT)),'unityMetaFilesExcludedFromSourcePreservationCheck':True,
              'gradleBuildTested':False,'flutterIntegrationTested':False,'phoneRuntimeTested':False,
              'stage3Accepted':False,'stage2UserObjectAccepted':False}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'checks':checks,'report':str(output.relative_to(ROOT))},ensure_ascii=False,indent=2))
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':main()
