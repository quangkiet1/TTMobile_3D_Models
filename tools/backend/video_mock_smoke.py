"""Milestone 1 socket test: synthetic video -> MOCK GLB, not a reconstructed object.

Starts an isolated API and one worker process at a time; all artifacts stay in
an ignored, new directory. Does not touch existing server processes or jobs.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx2 as httpx
import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.photogrammetry.validate_glb import validate


def stop(process):
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path,
                        default=ROOT / 'local_data/test_runs' / datetime.now().strftime('video_mock_%Y%m%d_%H%M%S'))
    args = parser.parse_args()
    folder = args.output_dir.resolve()
    if not folder.is_relative_to((ROOT / 'local_data/test_runs').resolve()):
        parser.error('Output must be inside local_data/test_runs')
    if any(not part.isascii() or ' ' in part for part in folder.relative_to(ROOT / 'local_data/test_runs').parts):
        parser.error('Use ASCII output names without spaces')
    folder.mkdir(parents=True, exist_ok=False)
    clip = folder / 'synthetic_video.mp4'
    writer = imageio_ffmpeg.write_frames(str(clip), (320, 320), fps=6, codec='libx264',
                                         ffmpeg_log_level='error', output_params=['-threads', '1'])
    writer.send(None)
    try:
        for number in range(12):
            writer.send(np.full((320, 320, 3), 50 + number * 10, dtype=np.uint8))
    finally:
        writer.close()

    environment = os.environ.copy()
    environment.update(SCAN_PIPELINE_MODE='mock', SCAN_DATA_DIR=str(folder / 'server_data'),
                       MESHY_ALLOW_CREDITS='0', PYTHONUTF8='1')
    environment.pop('MESHY_API_KEY', None)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    address = f'http://127.0.0.1:{port}'
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    api = worker = None
    report = {'mode': 'MOCK', 'inputIsSynthetic': True, 'realReconstructionVerified': False,
              'address': address, 'checks': {}, 'timeline': []}
    try:
        with (folder / 'api.log').open('wb') as log:
            api = subprocess.Popen([sys.executable, '-u', '-m', 'uvicorn', 'backend.main:app',
                                    '--host', '127.0.0.1', '--port', str(port), '--workers', '1'],
                                   cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
        with httpx.Client(base_url=address, timeout=25, trust_env=False) as client:
            deadline = time.monotonic() + 20
            while True:
                try:
                    reply = client.get('/health')
                    if reply.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > deadline or api.poll() is not None:
                    raise RuntimeError('API did not start; see api.log')
                time.sleep(.1)
            health = reply.json()
            assert health['mock'] and not health['capabilities']['meshy']
            report['checks']['health'] = 'PASS'
            payload = clip.read_bytes()
            ids = []
            for number in range(2):
                response = client.post('/scans/video', files={'file': ('capture.mp4', payload, 'video/mp4')},
                                       data={'name': f'MOCK socket test {number}'}, headers={'Idempotency-Key': str(uuid4())})
                assert response.status_code == 202, response.text
                body = response.json()
                assert body['mock'] and body['status'] == 'queued'
                ids.append(body['scanId'])
            assert client.get(f'/scans/{ids[0]}/model').status_code == 409
            report['checks']['upload_two_queued'] = report['checks']['download_before_complete_rejected'] = 'PASS'

            for index, scan_id in enumerate(ids):
                with (folder / f'worker_{index}.log').open('wb') as log:
                    worker = subprocess.Popen([sys.executable, '-u', '-m', 'backend.worker', '--once'],
                                               cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
                deadline = time.monotonic() + 30
                previous = None
                while True:
                    body = client.get(f'/scans/{scan_id}').json()
                    counts = client.get('/health').json()['counts']
                    assert counts.get('processing', 0) <= 1
                    if index == 0:
                        assert client.get(f'/scans/{ids[1]}').json()['status'] == 'queued'
                    state = (body['status'], body['stage'])
                    if state != previous:
                        report['timeline'].append({'id': scan_id, 'status': state[0], 'stage': state[1], 'counts': counts})
                        previous = state
                    if body['status'] in {'completed', 'failed'}:
                        break
                    if time.monotonic() > deadline:
                        raise TimeoutError('Worker did not complete mock job')
                    time.sleep(.05)
                worker.wait(timeout=10)
                assert worker.returncode == 0 and body['status'] == 'completed', body
                model = client.get(f'/scans/{scan_id}/model')
                assert model.status_code == 200 and model.headers['x-scan-result'] == 'mock-sample-not-a-scan'
                assert hashlib.sha256(model.content).hexdigest() == body['model']['sha256']
                assert model.content == (ROOT / 'assets/models/Box.glb').read_bytes()
                path = folder / f'MOCK_model_{index}.glb'
                path.write_bytes(model.content)
                info = validate(path, require_embedded=True, require_texture=False)
                assert info['triangles'] > 0
            report['checks']['single_job_worker'] = report['checks']['download_sample_hash_and_mesh'] = 'PASS'
            invalid = client.post('/scans/video', files={'file': ('bad.mp4', b'not video', 'video/mp4')})
            assert invalid.status_code == 422
            report['checks']['invalid_upload_rejected'] = 'PASS'
            report['jobs'] = ids
            report['notice'] = body['notice']
            report['status'] = 'PASS'
    except Exception as error:
        report.update(status='FAIL', error=str(error))
        raise
    finally:
        stop(worker)
        stop(api)
        report['spawned_processes_stopped'] = all(p is None or p.poll() is not None for p in [worker, api])
        (folder / 'smoke_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({'status': report['status'], 'report': str(folder / 'smoke_report.json'),
                      'mode': 'MOCK', 'realReconstructionVerified': False}))


if __name__ == '__main__':
    main()
