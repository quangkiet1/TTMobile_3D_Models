import json
from pathlib import Path
import sqlite3
import struct
import sys

from PIL import Image
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import refine_sparse
from support import sha256


def source_run(folder):
    folder.mkdir();(folder/'images').mkdir()
    for i in range(8):Image.new('RGB',(320,640),(i*20,30,40)).save(folder/'images'/f'{i:04d}.jpg')
    (folder/'report.json').write_text('{"status":"failed"}')
    with sqlite3.connect(folder/'database.db') as db:
        db.executescript('CREATE TABLE matches(value int); CREATE TABLE two_view_geometries(value int); INSERT INTO matches VALUES(1); INSERT INTO two_view_geometries VALUES(2);')
    return folder


def fake_native(monkeypatch,tmp_path,cameras=8):
    calls=[]
    monkeypatch.setattr(refine_sparse,'RECONSTRUCTION_LOCK',tmp_path/'native.lock')
    monkeypatch.setattr(refine_sparse,'find_binary',lambda *_:'colmap')
    monkeypatch.setattr(refine_sparse,'colmap_options',lambda *_:'--FeatureMatching.use_gpu --FeatureMatching.num_threads --FeatureMatching.guided_matching --Mapper.abs_pose_min_num_inliers --GlobalMapper.gp_use_gpu --GlobalMapper.ba_ceres_use_gpu')
    def execute(name,command,folder,environment,report,**kwargs):
        calls.append([str(item) for item in command])
        assert kwargs['limits'].min_registered_ratio==.8
        if name=='01_guided_matching':
            with sqlite3.connect(folder/'database.db') as db:
                assert db.execute('select count(*) from matches').fetchone()[0]==0
                assert db.execute('select count(*) from two_view_geometries').fetchone()[0]==0
        if name=='02_sparse':
            (folder/'sparse/0').mkdir();(folder/'sparse/0/images.bin').write_bytes(struct.pack('<Q',cameras))
        if name=='03_export':
            (folder/'sparse_text/points3D.txt').write_text(''.join(f'{i} 0 1 2 0 0 0 1 1 0 2 0\n' for i in range(100)))
    monkeypatch.setattr(refine_sparse,'execute',execute)
    return calls


def test_guided_matching_clears_only_copy_and_never_creates_a_model(tmp_path,monkeypatch):
    source=source_run(tmp_path/'source');before=sha256(source/'database.db');calls=fake_native(monkeypatch,tmp_path)
    report=refine_sparse.trial(source,tmp_path/'guided',guided=True)
    assert report['status']=='sparse_ready' and report['sourceUnchanged'] and not report['glbProduced']
    assert sha256(source/'database.db')==before and not list((tmp_path/'guided').rglob('*.glb'))
    assert '--FeatureMatching.guided_matching' in calls[0]
    assert calls[0][calls[0].index('--FeatureMatching.use_gpu')+1]=='0'
    with sqlite3.connect(source/'database.db') as db:assert db.execute('select count(*) from matches').fetchone()[0]==1


def test_pose_diagnostic_does_not_relax_the_final_quality_gate(tmp_path,monkeypatch):
    source=source_run(tmp_path/'source');calls=fake_native(monkeypatch,tmp_path,cameras=6)
    report=refine_sparse.trial(source,tmp_path/'pose',abs_pose_min_inliers=20)
    assert report['status']=='insufficient_registration'
    assert report['sparse_quality']['required_registered']==7
    assert '--Mapper.abs_pose_min_num_inliers' in calls[0] and report['sourceUnchanged']


def test_global_sfm_calibrates_private_copy_and_keeps_cpu_limits(tmp_path,monkeypatch):
    source=source_run(tmp_path/'source');calls=fake_native(monkeypatch,tmp_path)
    report=refine_sparse.trial(source,tmp_path/'global',global_sfm=True)
    assert report['status']=='sparse_ready' and report['sourceUnchanged']
    assert calls[0][1]=='view_graph_calibrator' and calls[1][1]=='global_mapper'
    assert calls[1][calls[1].index('--GlobalMapper.num_threads')+1]=='2'
    assert calls[1][calls[1].index('--GlobalMapper.gp_use_gpu')+1]=='0'
    assert calls[1][calls[1].index('--GlobalMapper.ba_ceres_use_gpu')+1]=='0'


def test_local_lightglue_uses_separate_database_and_keeps_sift_features(tmp_path,monkeypatch):
    import diagnose_learned
    source=source_run(tmp_path/'source');calls=fake_native(monkeypatch,tmp_path)
    model=tmp_path/'fixture.onnx';model.write_bytes(b'CONTROL FIXTURE, NATIVE CALL IS MOCKED')
    monkeypatch.setattr(diagnose_learned,'verified_model',lambda *_:model)
    monkeypatch.setattr(refine_sparse,'colmap_options',lambda *_:'--FeatureMatching.use_gpu --FeatureMatching.num_threads --FeatureMatching.type --SiftMatching.lightglue_model_path')
    report=refine_sparse.trial(source,tmp_path/'lightglue',lightglue=True)
    assert report['status']=='sparse_ready' and report['sourceUnchanged']
    assert report['modelSha256']==sha256(model)
    assert calls[0][1]=='sequential_matcher' and 'SIFT_LIGHTGLUE' in calls[0]
    assert '--SiftMatching.lightglue_model_path' in calls[0]


@pytest.mark.parametrize('kwargs',[{}, {'guided':True,'abs_pose_min_inliers':20},{'guided':True,'lightglue':True},{'abs_pose_min_inliers':10}])
def test_diagnostic_requires_one_bounded_change(tmp_path,kwargs):
    with pytest.raises(ValueError):refine_sparse.trial(tmp_path/'source',tmp_path/'out',**kwargs)
    assert not (tmp_path/'out').exists()
