from io import BytesIO
import json
from pathlib import Path
import socket
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from tools.dev.connect import DevConnection, DevError, parse_devices


def test_device_parser_only_accepts_known_adb_states():
    output='List of devices attached\nphone_A device product:test\nphone_B unauthorized\nemulator-5554 offline\n* daemon started successfully\n'
    assert parse_devices(output)=={'phone_A':'device','phone_B':'unauthorized','emulator-5554':'offline'}


def test_reconnect_restores_missing_mapping_without_touching_unauthorized_devices():
    dev=DevConnection.__new__(DevConnection)
    dev.port=8001;dev.device=None
    mappings={};calls=[]
    def adb(*args):
        calls.append(args)
        if args==('devices','-l'):return 'List of devices attached\nphone_A device\nphone_B unauthorized\n'
        if args[-1]=='--list':return mappings.get(args[1],'')
        mappings[args[1]]='UsbFfs tcp:8001 tcp:8001\n'
        return ''
    dev.adb_call=adb
    assert dev.connect_devices()[0]==['phone_A']
    assert sum(c[-2:]==('tcp:8001','tcp:8001') for c in calls)==1
    dev.connect_devices()
    assert sum(c[-2:]==('tcp:8001','tcp:8001') for c in calls)==1
    mappings.clear()  # Equivalent to adb reverse disappearing after a reconnect.
    dev.connect_devices()
    assert sum(c[-2:]==('tcp:8001','tcp:8001') for c in calls)==2
    assert not any('phone_B' in c for c in calls if c[0]=='-s')


@pytest.mark.parametrize('wrong', ['other_service','other_data'])
def test_health_does_not_reuse_an_unrelated_service(wrong):
    dev=DevConnection.__new__(DevConnection)
    dev.port=8001;dev.data_id='expected'
    payload={'status':'ok','service':'object_3d_scanner','dataId':'expected'}
    payload['service' if wrong=='other_service' else 'dataId']='different'
    class Opener:
        def open(self,*args,**kwargs):return BytesIO(json.dumps(payload).encode())
    dev.opener=Opener()
    with pytest.raises(DevError,match='khong phai backend'):
        dev.health()


def test_running_services_are_reused_without_spawn():
    dev=DevConnection.__new__(DevConnection)
    data={'workerOnline':True}
    dev.health=lambda:data
    def forbidden(*args):raise AssertionError('Healthy services must not be spawned again')
    dev.start=forbidden
    assert dev.ensure_services() is data


def test_busy_port_never_starts_a_duplicate_api():
    dev=DevConnection.__new__(DevConnection)
    with socket.socket() as occupied:
        occupied.bind(('127.0.0.1',0));occupied.listen()
        dev.port=occupied.getsockname()[1]
        dev.health=lambda:None
        dev.records=lambda:{}
        dev.start=lambda *_:pytest.fail('Do not start an API on an occupied port')
        with pytest.raises(DevError,match='khong khoi dong trung'):
            dev.ensure_services()


def test_stop_refuses_to_interrupt_an_active_scan():
    dev=DevConnection.__new__(DevConnection)
    dev.health=lambda:{'counts':{'processing':1}}
    dev.records=lambda:pytest.fail('Must reject before touching any process')
    with pytest.raises(DevError,match='Dang co tac vu'):
        dev.stop_services()


def test_recycled_process_id_is_not_considered_managed(monkeypatch):
    import tools.dev.connect as connect
    class Process:
        def __init__(self,pid):pass
        def is_running(self):return True
        def create_time(self):return 20
    monkeypatch.setattr(connect.psutil,'Process',Process)
    assert not DevConnection.alive({'pid':123,'created':10})


def test_stop_checks_queue_even_if_api_is_offline(monkeypatch):
    import tools.dev.connect as connect
    dev=DevConnection.__new__(DevConnection)
    dev.settings=object()
    dev.health=lambda:None
    dev.records=lambda:pytest.fail('Must not kill a worker while its API is offline')
    class Queue:
        def __init__(self,settings):assert settings is dev.settings
        def health(self):return {'counts':{'processing':1}}
    monkeypatch.setattr(connect,'Store',Queue)
    with pytest.raises(DevError,match='Dang co tac vu'):
        dev.stop_services()


def test_child_start_is_hidden_and_records_identity(tmp_path,monkeypatch):
    import tools.dev.connect as connect
    dev=DevConnection.__new__(DevConnection)
    dev.port=8001;dev.folder=tmp_path;dev.state_file=tmp_path/'services.json'
    seen={}
    def popen(command,**kwargs):
        seen.update(kwargs);seen['command']=command
        class Child:pid=123
        return Child()
    class Process:
        def __init__(self,pid):pass
        def create_time(self):return 42
    monkeypatch.setattr(connect.subprocess,'Popen',popen)
    monkeypatch.setattr(connect.psutil,'Process',Process)
    dev.start('api')
    record=json.loads(dev.state_file.read_text())['api']
    assert record['pid']==123 and record['created']==42
    assert seen['cwd']==connect.ROOT
    assert seen['stdin']==connect.subprocess.DEVNULL
    assert 'uvicorn' in seen['command'] and '127.0.0.1' in seen['command']
    if connect.os.name=='nt':assert seen['creationflags'] & connect.subprocess.CREATE_NO_WINDOW
