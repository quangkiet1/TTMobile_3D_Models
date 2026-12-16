"""Temporarily keep the authorised USB test device awake; restore its exact setting."""
import argparse,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
STATE=ROOT/'local_data/test_runs/pubdev_packages_20261216/power-session.json'
PREFIX=['C:/Android/Sdk/platform-tools/adb.exe','-s','138412552J008284']
def adb(*args):return subprocess.check_output([*PREFIX,*args],stderr=subprocess.PIPE,timeout=20).decode().strip()
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['begin','restore']);args=parser.parse_args()
    if args.action=='begin':
        if STATE.exists() and json.loads(STATE.read_text()).get('active'):raise RuntimeError('Existing power session requires restore first')
        old=adb('shell','settings','get','global','stay_on_while_plugged_in')
        if old!='null' and not old.isdecimal():raise ValueError('Unexpected power setting')
        data={'device':'138412552J008284','previous':old,'active':True,'restored':False}
        STATE.write_text(json.dumps(data,indent=2)+'\n')
        adb('shell','svc','power','stayon','usb')
        data['during']=adb('shell','settings','get','global','stay_on_while_plugged_in')
    else:
        data=json.loads(STATE.read_text())
        if data['previous']=='null':adb('shell','settings','delete','global','stay_on_while_plugged_in')
        else:adb('shell','settings','put','global','stay_on_while_plugged_in',data['previous'])
        data['restored']=adb('shell','settings','get','global','stay_on_while_plugged_in')==data['previous']
        data['active']=not data['restored']
    STATE.write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data))
if __name__=='__main__':main()
