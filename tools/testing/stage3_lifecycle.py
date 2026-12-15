"""Exercise a real launcher intent -> Unity -> Home -> same launcher intent."""
import json,re,time
from stage3_runtime_checks import BASE,PACKAGE,adb,pid,ui,wait_ready
def main():
    scan=json.loads((BASE/'fixtures_push/fixtures.json').read_text(encoding='utf-8'))['controls'][1]['entry']['scanId']
    adb('shell','am','force-stop',PACKAGE)
    def launcher():return adb('shell','am','start','-W','-a','android.intent.action.MAIN','-c','android.intent.category.LAUNCHER','-f','0x10200000','-n',PACKAGE+'/.MainActivity')
    launcher();ui('tap','Lịch sử phiên quét');ui('tap','Đối chứng Sceaux B - GĐ3');ui('tap','Mở mô hình 3D')
    unity,log=wait_ready(scan);host=pid(PACKAGE)
    adb('shell','input','keyevent','3');time.sleep(.5)
    result=launcher();time.sleep(.5)
    focus='\n'.join(line for line in adb('shell','dumpsys','window').splitlines() if 'mCurrentFocus=' in line)
    report={'hostPidUnchanged':pid(PACKAGE)==host,'unityPidUnchanged':pid(PACKAGE+':unityviewer')==unity,
            'unityFocusedAfterLauncher':PACKAGE in focus and 'ScanUnityActivity' in focus,'launcherResult':result,'focus':focus}
    report['passed']=all(report[k] for k in ['hostPidUnchanged','unityPidUnchanged','unityFocusedAfterLauncher'])
    run=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    ui('snapshot','lifecycle_'+run)
    (BASE/('lifecycle_'+run+'.json')).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)
    if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
