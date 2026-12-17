"""Video identity lookup fixtures; no actual reconstruction is asserted here."""
from dataclasses import replace
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.main import create_app
from backend.store import Store
from backend.worker import pipeline_command


def enqueue(settings,digest,*,source='video'):
    store=Store(settings);ident=str(uuid4());folder=settings.scan_dir(ident);folder.mkdir()
    (folder/'inputs.json').write_text(json.dumps({'video':{'sha256':digest}}))
    store.enqueue(ident,'LOOKUP FIXTURE ONLY',0,source=source)
    return ident


def test_lookup_matches_input_digest_and_returns_latest_job_without_enqueuing(tmp_path):
    settings=Settings(data_dir=tmp_path,pipeline_mode='real',max_pending=8);digest='a'*64
    enqueue(settings,digest);latest=enqueue(settings,digest)
    enqueue(settings,'b'*64)
    enqueue(settings,digest,source='photos')
    before=len(Store(settings).recent_videos())
    with TestClient(create_app(settings)) as client:
        response=client.get('/scans/by-video/'+digest)
        assert response.status_code==200
        assert response.json()['scanId']==latest and response.json()['inputVideoSha256']==digest
        assert response.json()['mock'] is False and response.json()['model'] is None
        assert client.get('/scans/by-video/'+'c'*64).status_code==404
        assert client.get('/scans/by-video/not-a-digest').status_code==422
    assert len(Store(settings).recent_videos())==before


def test_lookup_does_not_adopt_mock_jobs_or_broken_manifests(tmp_path):
    settings=Settings(data_dir=tmp_path,pipeline_mode='real');digest='a'*64
    enqueue(replace(settings,pipeline_mode='mock'),digest)
    broken=enqueue(settings,digest)
    (settings.scan_dir(broken)/'inputs.json').write_text('broken')
    with TestClient(create_app(settings)) as client:
        assert client.get('/scans/by-video/'+digest).status_code==404


def test_feature_cap_is_validated_and_frozen_in_job_snapshot(tmp_path):
    settings=Settings(data_dir=tmp_path,sift_max_features=2048)
    ident=enqueue(settings,'a'*64)
    row=Store(settings).get(ident)
    command=pipeline_command(replace(settings,sift_max_features=4096),row)
    assert command[command.index('--max-features')+1]=='2048'
    for value in [255,4097]:
        with pytest.raises(ValueError):replace(settings,sift_max_features=value)
