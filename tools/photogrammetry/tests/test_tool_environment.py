import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import probe


def test_only_pinned_native_tools_are_added_not_unity_or_other_downloads(tmp_path,monkeypatch):
    import json
    spec=json.loads(Path(probe.__file__).with_name('toolchain.json').read_text())
    expected=[]
    for name in ('colmap','openmvs'):
        folder=tmp_path/'.tools'/f'{name}-{spec[name]["version"]}'/'bin'
        folder.mkdir(parents=True);(folder/'native.dll').write_bytes(b'fixture')
        expected.append(str(folder))
    unity=tmp_path/'.tools/unity-editor/Editor/Data/Managed';unity.mkdir(parents=True);(unity/'native.dll').write_bytes(b'unrelated')
    old=tmp_path/'.tools/colmap-old';old.mkdir();(old/'native.dll').write_bytes(b'unpinned')
    monkeypatch.setattr(probe,'ROOT',tmp_path)
    monkeypatch.setenv('PATH','existing-path')
    result=probe.tool_environment()
    assert result['PATH'].split(os.pathsep)==sorted(expected)+['existing-path']
    assert os.environ['PATH']=='existing-path'
    assert result['QT_QPA_PLATFORM']=='offscreen'


def test_missing_tool_directories_do_not_scan_unrelated_dlls(tmp_path,monkeypatch):
    unrelated=tmp_path/'.tools/other';unrelated.mkdir(parents=True);(unrelated/'native.dll').write_bytes(b'fixture')
    monkeypatch.setattr(probe,'ROOT',tmp_path);monkeypatch.setenv('PATH','original')
    assert probe.tool_environment()['PATH']=='original'
