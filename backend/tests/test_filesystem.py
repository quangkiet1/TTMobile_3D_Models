from pathlib import Path
import pytest
from backend.filesystem import rename_new


@pytest.mark.parametrize('winerror', [5, 32, 33])
def test_transient_windows_lock_preserves_bytes_and_retries(tmp_path, monkeypatch, winerror):
    source, target = tmp_path/'incoming', tmp_path/'final'
    source.mkdir()
    (source/'original').write_bytes(b'original upload')
    real_rename = Path.rename
    calls = []
    def locked(path, destination):
        calls.append(path)
        if len(calls) == 1:
            error = PermissionError('Temporary Windows lock')
            error.winerror = winerror
            raise error
        return real_rename(path, destination)
    monkeypatch.setattr(Path, 'rename', locked)
    monkeypatch.setattr('backend.filesystem.time.sleep', lambda _: None)
    rename_new(source, target)
    assert len(calls) == 2
    assert not source.exists()
    assert (target/'original').read_bytes() == b'original upload'


def test_existing_scan_is_never_replaced(tmp_path):
    source, target = tmp_path/'incoming', tmp_path/'scan'
    source.mkdir(); target.mkdir()
    (target/'existing').write_bytes(b'keep')
    with pytest.raises(FileExistsError): rename_new(source, target)
    assert source.is_dir() and (target/'existing').read_bytes() == b'keep'


def test_permanent_lock_has_a_bounded_retry_and_keeps_source(tmp_path, monkeypatch):
    source, target = tmp_path/'incoming', tmp_path/'scan'
    source.mkdir()
    calls = []
    def locked(*_):
        calls.append(1)
        error = PermissionError('Locked')
        error.winerror = 32
        raise error
    monkeypatch.setattr(Path, 'rename', locked)
    monkeypatch.setattr('backend.filesystem.time.sleep', lambda _: None)
    with pytest.raises(PermissionError): rename_new(source,target)
    assert len(calls) == 5 and source.is_dir() and not target.exists()


def test_other_permission_failure_is_not_hidden(tmp_path, monkeypatch):
    source = tmp_path/'incoming'; source.mkdir()
    def denied(*_): raise PermissionError('Not a Windows sharing lock')
    monkeypatch.setattr(Path, 'rename', denied)
    def must_not_sleep(_): pytest.fail('Unrelated permission error must not retry')
    monkeypatch.setattr('backend.filesystem.time.sleep', must_not_sleep)
    with pytest.raises(PermissionError): rename_new(source,tmp_path/'scan')
