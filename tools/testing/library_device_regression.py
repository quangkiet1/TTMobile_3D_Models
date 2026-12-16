"""Run reversible device checks on a NEW CMP177_ test import; preserve user models.

Requires library_phone.py, a pre-test phone-before.tar in --output-dir and an
already imported test model. Never run against an existing user model.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import time

from library_phone import adb


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--test-name', required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    root = Path(__file__).resolve().parents[2] / 'local_data/test_runs'
    if not output.is_relative_to(root.resolve()) or not args.test_name.startswith('CMP177_'):
        raise ValueError('Only a labeled test import and project evidence directory are allowed')
    package = 'com.example.object_3d_scanner'
    library = 'app_flutter/model_library_v1'
    models = []
    for entry in adb('shell', 'run-as', package, 'ls', library).decode().split():
        if re.fullmatch('[a-f0-9]{32}', entry):
            models.append(json.loads(adb('exec-out', 'run-as', package, 'cat', f'{library}/{entry}/info.json')))
    matches = [m for m in models if m['name'] == args.test_name]
    if len(matches) != 1:
        raise ValueError('Expected exactly one test model')
    model = matches[0]
    target = f"{library}/{model['id']}/model.glb"
    with tarfile.open(output / 'phone-before.tar') as archive:
        if target in archive.getnames():
            raise ValueError('Refusing to modify a model that existed before this test')

    def ui(action, value='state'):
        subprocess.run([sys.executable, str(Path(__file__).with_name('library_phone.py')),
                        action, value, '--output-dir', str(output)], check=True, timeout=45)

    def snapshot(name, expected):
        ui('snapshot', name)
        if expected not in (output / f'{name}.xml').read_text(encoding='utf8'):
            raise AssertionError(f'Missing expected state: {name}')

    # A missing private copy must show an error; restore it even if UI fails.
    original = adb('exec-out', 'run-as', package, 'cat', target)
    assert hashlib.sha256(original).hexdigest() == model['sha256']
    adb('shell', 'run-as', package, 'mv', target, target + '.test-backup')
    try:
        ui('tap', args.test_name)
        snapshot('missing-file', 'Tệp mô hình không còn tồn tại hoặc đã hỏng')
    finally:
        adb('shell', 'run-as', package, 'mv', target + '.test-backup', target)
    ui('tap', 'Thử mở lại')
    time.sleep(3)
    snapshot('retry-ready', 'Mô hình sẵn sàng')
    ui('back')

    settings = {key: adb('shell', 'settings', 'get', 'global', key).decode().strip()
                for key in ['airplane_mode_on', 'wifi_on']}
    try:
        adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'enable')
        adb('shell', 'svc', 'wifi', 'disable')
        time.sleep(2)
        network = adb('shell', 'dumpsys', 'connectivity').decode(errors='replace')
        assert 'Active default network: none' in network, 'Device still has a default network'
        (output / 'offline-network.txt').write_text('Active default network: none\n', encoding='utf8')
        adb('shell', 'am', 'force-stop', package)
        adb('shell', 'am', 'start', '-n', package + '/.MainActivity')
        time.sleep(2)
        snapshot('offline-restart-library', args.test_name)
        ui('tap', args.test_name)
        time.sleep(3)
        snapshot('offline-test-ready', 'Mô hình sẵn sàng')
        ui('back')
        ui('tap', 'Khối hộp · Cesium')
        time.sleep(3)
        snapshot('offline-sample-ready', 'Mô hình sẵn sàng')
        ui('back')
        # Read-only test of the user's existing large model, if present.
        if any(m['name'] == 'dire-wolf' for m in models):
            ui('tap', 'dire-wolf')
            time.sleep(10)
            snapshot('offline-wolf-ready', 'Mô hình sẵn sàng')
            ui('back')
    finally:
        adb('shell', 'cmd', 'connectivity', 'airplane-mode',
            'enable' if settings['airplane_mode_on'] == '1' else 'disable')
        adb('shell', 'svc', 'wifi', 'enable' if settings['wifi_on'] == '1' else 'disable')
        restored = {key: adb('shell', 'settings', 'get', 'global', key).decode().strip() for key in settings}
        (output / 'network-settings.json').write_text(json.dumps({'before': settings, 'after': restored}, indent=2))
        assert restored == settings, 'Network settings were not restored'
    (output / 'native-regression.json').write_text(json.dumps({
        'missing_file': 'PASS', 'retry': 'PASS', 'offline_restart': 'PASS',
        'offline_test_model': 'PASS', 'offline_sample': 'PASS',
        'offline_wolf': 'PASS' if any(m['name'] == 'dire-wolf' for m in models) else 'NOT_RUN',
        'test_model_id': model['id'],
    }, indent=2))


if __name__ == '__main__':
    main()
