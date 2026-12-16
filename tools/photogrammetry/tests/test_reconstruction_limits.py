"""Control-plane/quality fixtures; these do not prove reconstruction of an object."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import psutil
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.config import ReconstructionLimits
from run_pipeline import sparse_quality
from support import ResourceLimitError, execute


def points(folder, count, error=1):
    (folder / 'points3D.txt').write_text('# COLMAP\n' + ''.join(
        f'{i} 0 1 2 255 255 255 {error} 1 0 2 0\n' for i in range(count)), encoding='utf-8')


def test_sparse_gate_requires_one_model_enough_points_and_low_error(tmp_path):
    points(tmp_path, 100)
    good = sparse_quality(tmp_path, 28, 34, ReconstructionLimits())
    assert good['passed'] and good['required_registered'] == 28
    assert not sparse_quality(tmp_path, 27, 34, ReconstructionLimits())['registration_gate_passed']
    points(tmp_path, 99)
    assert not sparse_quality(tmp_path, 34, 34, ReconstructionLimits())['points_gate_passed']
    points(tmp_path, 100, 5)
    assert not sparse_quality(tmp_path, 34, 34, ReconstructionLimits())['reprojection_gate_passed']


@pytest.mark.parametrize('error', ['nan', 'inf', '-1'])
def test_invalid_sparse_errors_are_rejected(tmp_path, error):
    points(tmp_path, 100, error)
    with pytest.raises(ResourceLimitError) as caught:
        sparse_quality(tmp_path, 34, 34, ReconstructionLimits())
    assert caught.value.code == 'SFM_INVALID_MODEL'


def test_native_timeout_stops_owned_process_and_records_exit(tmp_path):
    report = {'steps': []}
    with pytest.raises(TimeoutError):
        execute('timeout', [sys.executable, '-c', 'import time;time.sleep(20)'], tmp_path, None,
                report, timeout=.3)
    step = report['steps'][0]
    assert step['interrupted'] and step['exit_code'] is not None
    assert step['error_code'] == 'RECONSTRUCTION_TIMEOUT'
    assert json.loads((tmp_path / 'report.json').read_text())['steps'][0]['exit_code'] == step['exit_code']


def test_low_free_ram_refuses_to_start_native_command(tmp_path, monkeypatch):
    import support
    monkeypatch.setattr(support.psutil, 'virtual_memory', lambda: SimpleNamespace(available=512 * 2**20))
    sentinel = tmp_path / 'must_not_exist'
    with pytest.raises(ResourceLimitError) as caught:
        execute('low_memory', [sys.executable, '-c', f'open({str(sentinel)!r},"w").close()'],
                tmp_path, None, {'steps': []}, limits=ReconstructionLimits())
    assert caught.value.code == 'RECONSTRUCTION_LOW_MEMORY' and not sentinel.exists()


def test_tree_memory_budget_kills_native_process(tmp_path, monkeypatch):
    import support
    from backend import processes
    original_process = psutil.Process
    spawned = []
    # Leave identity/cleanup APIs real; inject only the RSS sampler's observer.
    class Observer:
        def __init__(self, pid):
            self.actual = original_process(pid)
            spawned.append(pid)
        def children(self, **_): return []
        def memory_info(self): return SimpleNamespace(rss=257 * 2**20)
        def cpu_times(self): return self.actual.cpu_times()
        def create_time(self): return self.actual.create_time()
        @property
        def pid(self): return self.actual.pid
    monkeypatch.setattr(support.psutil, 'virtual_memory', lambda: SimpleNamespace(available=4096 * 2**20))
    # psutil is a shared module, so restore the real Process for kill_recorded.
    monkeypatch.setattr(processes, 'process_snapshot', lambda pid: [{'pid':pid,'created':original_process(pid).create_time()}])
    real_kill = processes.kill_recorded
    def kill(records):
        monkeypatch.setattr(psutil, 'Process', original_process)
        real_kill(records)
    monkeypatch.setattr(processes, 'kill_recorded', kill)
    monkeypatch.setattr(support.psutil, 'Process', Observer)
    report = {'steps': []}
    with pytest.raises(ResourceLimitError) as caught:
        execute('memory', [sys.executable, '-c', 'import time;time.sleep(20)'], tmp_path, None,
                report, limits=ReconstructionLimits(memory_mib=256))
    assert caught.value.code == 'RECONSTRUCTION_MEMORY_LIMIT'
    assert all(not psutil.pid_exists(pid) for pid in spawned)


def test_cli_refuses_second_reconstruction_before_native_work(tmp_path, monkeypatch):
    import run_pipeline
    from backend.processes import WorkerLock
    output=tmp_path/'second_run'
    lock=tmp_path/'global_reconstruction.lock'
    monkeypatch.setattr(run_pipeline,'RECONSTRUCTION_LOCK',lock)
    monkeypatch.setattr(run_pipeline,'arguments',lambda: SimpleNamespace(output_dir=output,name='test'))
    def forbidden(*_):raise AssertionError('Second native reconstruction must never start')
    monkeypatch.setattr(run_pipeline,'reconstruct',forbidden)
    with WorkerLock(lock):
        assert run_pipeline.main()==1
    report=json.loads((output/'report.json').read_text())
    assert report['status']=='failed' and report['error_code']=='RECONSTRUCTION_BUSY'
    assert report['steps']==[]
