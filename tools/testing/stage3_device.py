"""Small ADB UI evidence helper for stage 3; never clears app storage."""
import argparse,json,re,subprocess,xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
PACKAGE='com.example.object_3d_scanner'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['snapshot','tap','swipe','key','launch'])
    parser.add_argument('value',nargs='?',default='state')
    parser.add_argument('--name',default='state')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'local_data/test_runs/stage3_unity_20261215/ui')
    args=parser.parse_args()
    out=args.output_dir.resolve();out.relative_to(ROOT/'local_data');out.mkdir(parents=True,exist_ok=True)
    prefix=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
    def adb(*parts):return subprocess.check_output([*prefix,*parts],stderr=subprocess.PIPE,timeout=35)
    power=adb('shell','dumpsys','power').decode(errors='replace')
    policy=adb('shell','dumpsys','window','policy').decode(errors='replace')
    if 'mWakefulness=Awake' not in power or re.search(r'\bshowing=true',policy):
        raise RuntimeError('Phone must be awake and unlocked; refusing stale UI actions/evidence')
    def dump():
        adb('shell','uiautomator','dump','--compressed','/sdcard/object3d_stage3.xml')
        return adb('exec-out','cat','/sdcard/object3d_stage3.xml')
    if args.action=='launch':print(adb('shell','am','start','-W','-n',PACKAGE+'/.MainActivity').decode());return
    if args.action=='key':
        if args.value not in ['4','3','187']:raise ValueError('Unsupported key')
        adb('shell','input','keyevent',args.value);return
    if args.action=='swipe':
        values=args.value.split(',')
        if len(values)!=5 or not all(v.isdecimal() for v in values):raise ValueError('Invalid swipe')
        adb('shell','input','swipe',*values);return
    try:raw=dump()
    except subprocess.CalledProcessError:
        # Native Unity can be continuously rendering without an accessible idle
        # root. Capture visual evidence only when its actual focused window is ours.
        if args.action!='snapshot':raise
        focus='\n'.join(line for line in adb('shell','dumpsys','window').decode(errors='replace').splitlines() if 'mCurrentFocus=' in line)
        if PACKAGE not in focus or 'ScanUnityActivity' not in focus:raise
        name=args.value
        if not re.fullmatch(r'[a-zA-Z0-9_-]+',name):raise ValueError('Unsafe evidence name')
        if (out/(name+'.png')).exists():raise FileExistsError(name)
        (out/(name+'.focus.txt')).write_text(focus+'\n',encoding='utf-8')
        (out/(name+'.png')).write_bytes(adb('exec-out','screencap','-p'))
        print(json.dumps({'screenshot':name+'.png','focusedUnityWindowVerified':True,'accessibilityDumpAvailable':False}))
        return
    tree=ET.fromstring(raw)
    if not any(n.get('package')==PACKAGE for n in tree.iter('node')):
        raise RuntimeError('Scanner app must be foreground; no unrelated UI captured or operated')
    if args.action=='tap':
        matches=[n for n in tree.iter('node') if n.get('package')==PACKAGE and args.value in [n.get('text'),n.get('content-desc'),n.get('content-desc','').split('\n')[0]]]
        if len(matches)!=1:raise ValueError('UI label must have exactly one current match: '+str(len(matches)))
        n=matches[0]
        if n.get('enabled')!='true':raise ValueError('Control is disabled')
        x1,y1,x2,y2=map(int,re.findall(r'\d+',n.get('bounds','')))
        adb('shell','input','tap',str((x1+x2)//2),str((y1+y2)//2));return
    name=args.value
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',name):raise ValueError('Unsafe evidence name')
    if (out/(name+'.png')).exists():raise FileExistsError(name)
    (out/(name+'.xml')).write_bytes(raw)
    (out/(name+'.png')).write_bytes(adb('exec-out','screencap','-p'))
    print(json.dumps([{'text':n.get('text'),'desc':n.get('content-desc'),'bounds':n.get('bounds'),'package':n.get('package')}
                      for n in tree.iter('node') if n.get('package')==PACKAGE and (n.get('text') or n.get('content-desc'))],ensure_ascii=False,indent=2))

if __name__=='__main__':main()
