"""Review protocol uses a labelled Box fixture; never evidence of a real scan."""
from dataclasses import replace
import hashlib
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.config import ROOT, Settings
from backend.main import create_app
from backend.store import Store
from backend.worker import Worker, pipeline_command


@pytest.fixture
def pending(tmp_path):
    settings = Settings(data_dir=tmp_path / 'data', pipeline_mode='real')
    store = Store(settings)
    scan_id = str(uuid4())
    folder = settings.scan_dir(scan_id)
    folder.mkdir()
    raw = (ROOT / 'assets/models/Box.glb').read_bytes()
    (folder / 'model.glb').write_bytes(raw)
    metadata = {'bytes':len(raw), 'sha256':hashlib.sha256(raw).hexdigest(), 'triangles':12}
    store.enqueue(scan_id, 'PROTOCOL FIXTURE ONLY', 34, source='video')
    store.claim()
    store.await_viewer(scan_id, metadata)
    return settings, store, scan_id, metadata, raw


def body(metadata, loaded=True):
    return {'sha256':metadata['sha256'], 'loaded':loaded, 'accepted':loaded, 'renderer':'android-model-viewer'}


def test_generated_candidate_is_not_done_until_hash_bound_viewer_review(pending):
    settings, store, scan_id, metadata, raw = pending
    with TestClient(create_app(settings)) as client:
        url = f'/scans/{scan_id}'
        scan = client.get(url).json()
        assert scan['status']=='processing' and scan['stage']=='awaiting_viewer'
        assert scan['finishedAt'] is None and scan['model']['viewerVerified'] is False
        preview = client.get(url+'/model')
        assert preview.content==raw and preview.headers['x-scan-result']=='candidate-awaiting-viewer'
        review = client.post(url+'/viewer-review', json=body(metadata))
        assert review.status_code==200
        assert review.json()['status']=='completed' and review.json()['model']['viewerVerified'] is True
        assert client.post(url+'/viewer-review', json=body(metadata)).json()==review.json()
        assert client.get(url+'/model').headers['x-scan-result']=='reconstruction'


def test_renderer_failure_is_failure_with_no_fallback(pending):
    settings, store, scan_id, metadata, _ = pending
    with TestClient(create_app(settings)) as client:
        url=f'/scans/{scan_id}'
        result=client.post(url+'/viewer-review',json=body(metadata, False)).json()
        assert result['status']=='failed' and result['error']['code']=='VIEWER_RENDER_FAILED'
        assert result['model'] is None and client.get(url+'/model').status_code==409
        assert (settings.scan_dir(scan_id)/'model.glb').is_file()


def test_renderable_but_visually_wrong_model_is_not_done(pending):
    settings, store, scan_id, metadata, _ = pending
    with TestClient(create_app(settings)) as client:
        result=client.post(f'/scans/{scan_id}/viewer-review',json={**body(metadata),'accepted':False}).json()
        assert result['status']=='failed' and result['error']['code']=='MODEL_VISUAL_REJECTED'
        assert result['model'] is None


def test_wrong_hash_damaged_model_or_unready_job_cannot_be_approved(pending):
    settings, store, scan_id, metadata, _ = pending
    with TestClient(create_app(settings)) as client:
        url=f'/scans/{scan_id}/viewer-review'
        assert client.post(url,json={**body(metadata),'sha256':'0'*64}).status_code==409
        (settings.scan_dir(scan_id)/'model.glb').write_bytes(b'corrupt')
        assert client.post(url,json=body(metadata)).status_code==409
        assert store.get(scan_id)['status']=='processing'
        assert client.post(url,json={**body(metadata),'renderer':'unknown'}).status_code==422


def test_review_survives_restart_without_claiming_second_job(pending):
    settings, store, scan_id, _, _ = pending
    Worker(settings).recover()
    assert store.get(scan_id)['stage']=='awaiting_viewer'
    store.enqueue(str(uuid4()), 'queued fixture', 0, source='video')
    assert store.claim() is None


def test_pipeline_command_uses_job_resource_snapshot(pending):
    settings, store, scan_id, _, _ = pending
    row=store.get(scan_id)
    changed=replace(settings, reconstruction=replace(settings.reconstruction,memory_mib=2048))
    command=pipeline_command(changed,row)
    assert command[command.index('--memory-mib')+1]=='1536'
    assert command[command.index('--min-registered-ratio')+1]=='0.8'
    assert command[command.index('--total-timeout')+1]=='7200'
    assert '--no-guided-matching' in command


def test_guided_matching_setting_is_snapshotted(tmp_path):
    settings=Settings(data_dir=tmp_path,pipeline_mode='real',guided_matching=True)
    store=Store(settings);scan_id=str(uuid4());store.enqueue(scan_id,'snapshot',34,source='video')
    command=pipeline_command(replace(settings,guided_matching=False),store.get(scan_id))
    assert '--guided-matching' in command and '--no-guided-matching' not in command


def test_cpu_lightglue_timeline_profile_is_snapshotted(tmp_path):
    settings=Settings(data_dir=tmp_path,pipeline_mode='real',feature_matcher='sift_lightglue',
                      sfm_pairing='sequential',video_selection='quality_timeline',max_video_frames=60,video_sample_fps=6)
    store=Store(settings);scan_id=str(uuid4());store.enqueue(scan_id,'same real video',0,source='video')
    command=pipeline_command(replace(settings,feature_matcher='sift',sfm_pairing='exhaustive'),store.get(scan_id))
    assert command[command.index('--feature-matcher')+1]=='sift_lightglue'
    assert command[command.index('--matcher')+1]=='sequential'
    config=json.loads(store.get(scan_id)['configuration'])
    assert config['video']['video_selection']=='quality_timeline' and config['video']['max_video_frames']==60


def test_unsupported_or_mixed_profiles_fail_early(tmp_path):
    with pytest.raises(ValueError):Settings(feature_matcher='remote_generator')
    with pytest.raises(ValueError):Settings(feature_matcher='sift_lightglue',guided_matching=True)
    with pytest.raises(ValueError):Settings(video_selection='unverified_random_frames')
