"""Compile the exported Java viewer against the real Android SDK and Unity classes, without a Gradle APK build."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export',type=Path,required=True)
    parser.add_argument('--jdk',type=Path,required=True)
    parser.add_argument('--android-jar',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    export=args.export.resolve()
    export.relative_to(ROOT/'local_data/unity_exports')
    output=args.output.resolve()
    output.relative_to(ROOT/'local_data')
    output.mkdir(parents=True,exist_ok=False)
    activity=export/'unityLibrary/src/main/java/com/example/object3d/viewer/ScanUnityActivity.java'
    base=export/'unityLibrary/src/main/java/com/unity3d/player/UnityPlayerActivity.java'
    classes=export/'unityLibrary/libs/unity-classes.jar'
    command=[str(args.jdk.resolve()/'bin/javac.exe'),'--release','17','-encoding','UTF-8',
             '-cp',str(args.android_jar.resolve())+';'+str(classes),'-d',str(output),str(base),str(activity)]
    result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace')
    expected=output/'com/example/object3d/viewer/ScanUnityActivity.class'
    report={'passed':result.returncode==0 and expected.is_file(),'exitCode':result.returncode,
            'stdout':result.stdout,'stderr':result.stderr,'command':command,
            'androidRuntimeTested':False,'gradleApkBuildTested':False}
    (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'exitCode':result.returncode,'report':str(output/'result.json')},ensure_ascii=False))
    raise SystemExit(0 if report['passed'] else 1)


if __name__=='__main__':main()
