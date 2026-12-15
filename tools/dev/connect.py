"""Start local API/worker once and maintain adb reverse while Android devices reconnect."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError, HTTPError
from urllib.request import build_opener, ProxyHandler

import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backend.config import Settings
from backend.processes import WorkerLock, kill_recorded
from backend.store import Store


class DevError(RuntimeError):
    pass


def find_adb(explicit=None):
    candidates = [explicit, shutil.which('adb')]
    for key in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        if os.environ.get(key):
            candidates.append(str(Path(os.environ[key]) / 'platform-tools' / 'adb.exe'))
    properties = ROOT / 'android/local.properties'
    if properties.is_file():
        for line in properties.read_text(encoding='utf-8').splitlines():
            if line.startswith('sdk.dir='):
                sdk = line.split('=',1)[1].replace('\\:', ':').replace('\\\\','\\')
                candidates.append(str(Path(sdk) / 'platform-tools' / 'adb.exe'))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate).resolve())
    raise DevError('Khong tim thay adb. Dat ANDROID_HOME hoac dung --adb <duong-dan-adb.exe>.')


def parse_devices(output):
    devices = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 2 and re.fullmatch(r'[A-Za-z0-9_.:\[\]-]+', fields[0]) and fields[1] in ('device','offline','unauthorized'):
            devices[fields[0]] = fields[1]
    return devices


class DevConnection:
    def __init__(self, *, port=8001, adb=None, device=None):
        self.port = port
        self.adb = find_adb(adb)
        self.device = device
        self.settings = Settings.from_env()
        self.data_id = hashlib.sha256(str(self.settings.data_dir).casefold().encode()).hexdigest()[:16]
        self.folder = ROOT / 'local_data/dev'
        self.folder.mkdir(parents=True, exist_ok=True)
        self.state_file = self.folder / f'services-{port}.json'
        self.opener = build_opener(ProxyHandler({}))
        self.last_event = None

    def event(self, text):
        if text != self.last_event:
            print(text, flush=True)
            self.last_event = text

    def health(self):
        try:
            with self.opener.open(f'http://127.0.0.1:{self.port}/health', timeout=2) as response:
                data = json.load(response)
        except HTTPError as error:
            raise DevError(f'Cong {self.port} dang phuc vu API khac (HTTP {error.code}); khong dung hay tat no.') from None
        except (URLError, TimeoutError, ConnectionError):
            return None
        except (ValueError, OSError):
            raise DevError(f'Cong {self.port} khong tra health hop le. Xem lai chuong trinh dang giu cong.') from None
        if not isinstance(data, dict) or data.get('status') != 'ok' or data.get('service') != 'object_3d_scanner' or data.get('dataId') != self.data_id:
            raise DevError(f'Cong {self.port} khong phai backend moi cua project/data hien tai. Dung terminal backend cu roi chay lai; script khong tu tat dich vu khac.')
        return data

    def records(self):
        try:
            return json.loads(self.state_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    @staticmethod
    def alive(record):
        if not record:
            return False
        try:
            process = psutil.Process(record['pid'])
            return process.is_running() and abs(process.create_time()-record['created']) < .001
        except (psutil.Error, KeyError):
            return False

    def start(self, role):
        records = self.records()
        if self.alive(records.get(role)):
            return
        command = [sys.executable, '-u', '-m']
        command += ['uvicorn','backend.main:app','--host','127.0.0.1','--port',str(self.port),'--workers','1'] if role=='api' else ['backend.worker']
        environment = os.environ.copy()
        environment.update({'PYTHONUNBUFFERED':'1','PYTHONIOENCODING':'utf-8'})
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name=='nt' else 0
        with (self.folder / f'{role}-{self.port}.log').open('ab') as log:
            process = subprocess.Popen(command, cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                stdout=log, stderr=subprocess.STDOUT, creationflags=flags, start_new_session=os.name!='nt')
        records[role] = {'pid':process.pid, 'created':psutil.Process(process.pid).create_time(), 'command':command}
        temporary = self.state_file.with_suffix('.tmp')
        temporary.write_text(json.dumps(records,indent=2),encoding='utf-8')
        temporary.replace(self.state_file)
        print(f'STARTED {role}: pid={process.pid}; log={self.folder / (role+"-"+str(self.port)+".log")}',flush=True)

    def ensure_services(self):
        data = self.health()
        if data is None:
            if not self.alive(self.records().get('api')):
                with socket.socket() as sock:
                    try:
                        sock.bind(('127.0.0.1',self.port))
                    except OSError:
                        raise DevError(f'Cong {self.port} dang duoc su dung nhung API khong phan hoi; khong khoi dong trung.') from None
                self.start('api')
            deadline = time.monotonic()+20
            while data is None and time.monotonic()<deadline:
                time.sleep(.25)
                data = self.health()
            if data is None:
                raise DevError('API chua san sang. Xem log api trong local_data/dev.')
        if not data.get('workerOnline'):
            self.start('worker')
            deadline = time.monotonic()+20
            while not data.get('workerOnline') and time.monotonic()<deadline:
                time.sleep(.5)
                data = self.health()
                if data is None:
                    raise DevError('API dung trong luc cho worker.')
            if not data.get('workerOnline'):
                raise DevError('Worker chua san sang. Xem log worker; khong gui tac vu neu cong cu 3D chua du.')
        return data

    def adb_call(self, *arguments):
        try:
            result = subprocess.run([self.adb,*arguments],capture_output=True,text=True,encoding='utf-8',errors='replace',
                timeout=12,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        except subprocess.TimeoutExpired:
            raise DevError('ADB qua thoi gian. Kiem tra cap USB/quyen USB debugging.') from None
        if result.returncode:
            raise DevError((result.stderr or result.stdout).strip())
        return result.stdout

    def connect_devices(self):
        devices = parse_devices(self.adb_call('devices','-l'))
        connected = []
        for serial,state in devices.items():
            if self.device and serial != self.device:
                continue
            if state != 'device':
                continue
            port = f'tcp:{self.port}'
            mappings = self.adb_call('-s',serial,'reverse','--list')
            if not any(line.split()[-2:] == [port,port] for line in mappings.splitlines()):
                self.adb_call('-s',serial,'reverse',port,port)
                verified = self.adb_call('-s',serial,'reverse','--list')
                if not any(line.split()[-2:] == [port,port] for line in verified.splitlines()):
                    raise DevError(f'Khong xac minh duoc adb reverse cho {serial}')
                print(f'USB_CONNECTED {serial}: {port} -> {port}',flush=True)
            connected.append(serial)
        return connected,devices

    def tick(self):
        self.ensure_services()
        connected, devices = self.connect_devices()
        if connected:
            self.event(f'DEV_READY http://127.0.0.1:{self.port} worker=online devices={",".join(connected)}')
            return True
        if any(state=='unauthorized' for serial,state in devices.items() if not self.device or serial==self.device):
            self.event('WAIT_DEVICE Xac nhan Allow USB debugging tren dien thoai; ket noi se tu tiep tuc.')
        else:
            self.event('WAIT_DEVICE API/worker da bat. Cam dien thoai, bat USB debugging; dang tu doi thiet bi ADB.')
        return False

    def stop_services(self):
        data = self.health()
        if data is None:
            # The worker can still be reconstructing while the API is stopped.
            data = Store(self.settings).health()
        if data and any(data.get('counts',{}).get(state,0) for state in ('queued','processing')):
            raise DevError('Dang co tac vu quet; khong dung backend giua chung. Cho hoan tat truoc.')
        for role,record in self.records().items():
            if self.alive(record):
                kill_recorded([record])
                print(f'STOPPED managed {role}',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8001)
    parser.add_argument('--adb')
    parser.add_argument('--device')
    parser.add_argument('--once',action='store_true',help='Prepare services/USB once; leave services running')
    parser.add_argument('--stop-services',action='store_true',help='Stop only recorded project services, and only with an idle queue')
    parser.add_argument('--interval',type=float,default=2)
    args=parser.parse_args()
    if not 1024 <= args.port <= 65535 or args.interval < .5:
        parser.error('Port 1024..65535; interval >= 0.5 seconds')
    try:
        dev=DevConnection(port=args.port,adb=args.adb,device=args.device)
        try:
            with WorkerLock(dev.folder / f'monitor-{args.port}.lock'):
                if args.stop_services:
                    dev.stop_services()
                    return 0
                print('DEV_START Dang chuan bi backend + ket noi Android...',flush=True)
                if args.once:
                    return 0 if dev.tick() else 2
                while True:
                    try:
                        dev.tick()
                    except DevError as error:
                        dev.event(f'DEV_WAIT {error}')
                    time.sleep(args.interval)
        except RuntimeError as error:
            if 'Another worker' not in str(error):
                raise
            if args.once and dev.health() and dev.health().get('workerOnline'):
                connected,_ = dev.connect_devices()
                if connected:
                    print(f'DEV_READY Watcher da chay; tai su dung ket noi cho {",".join(connected)}',flush=True)
                    return 0
            raise DevError('Watcher da chay. Giu mot terminal/task theo doi; dung --once de kiem tra lai.')
    except KeyboardInterrupt:
        print('\nDa dung theo doi USB; API/worker van chay de khong ngat tac vu. Dung --stop-services khi hang doi trong.',flush=True)
        return 0
    except (DevError,OSError) as error:
        print(f'DEV_ERROR {error}',file=sys.stderr,flush=True)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
