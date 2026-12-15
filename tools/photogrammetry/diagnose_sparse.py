"""Try a bounded, higher-detail CPU SfM run without changing inputs or publishing a GLB."""
import argparse
import json
from pathlib import Path
import sqlite3
import struct
import time

from probe import find_binary, tool_environment
from run_pipeline import colmap_options, select_flag
from support import execute, prepare_images, save_json
from feature_masks import prepare_feature_masks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--images', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--max-side', type=int, default=1600)
    parser.add_argument('--threads', type=int, default=2)
    parser.add_argument('--mask-dir', type=Path, help='Optional binary foreground PNGs, original basename + .png; feature diagnostics only')
    args = parser.parse_args()
    if not 640 <= args.max_side <= 2048 or not 1 <= args.threads <= 2:
        parser.error('Diagnostic bounds: 640..2048 pixels, 1..2 CPU threads')
    folder = args.output_dir.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    report = {'kind': 'sparse_diagnostic_only', 'status': 'processing', 'steps': [],
              'settings': {'max_side': args.max_side, 'threads': args.threads,
                           'features': 8192, 'affine': True, 'domain_size_pooling': True,
                           'guided_matching': True},
              'note': 'No GLB is generated or published; original files are read only.'}
    environment = tool_environment()
    for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
        environment[key] = str(args.threads)
    try:
        inputs = prepare_images(args.images.resolve(), folder / 'images', args.max_side)
        report['input_images'] = inputs['image_count']
        mask_options = []
        if args.mask_dir:
            report['feature_masks'] = prepare_feature_masks(inputs, args.mask_dir, folder / 'feature_masks')
            mask_options = ['--ImageReader.mask_path', folder / 'feature_masks']
        colmap = find_binary('colmap', 'colmap.exe')
        feature_help = colmap_options(colmap, 'feature_extractor', environment, folder)
        matching_help = colmap_options(colmap, 'exhaustive_matcher', environment, folder)
        extract_gpu = select_flag(feature_help, '--FeatureExtraction.use_gpu', '--SiftExtraction.use_gpu')
        extract_threads = select_flag(feature_help, '--FeatureExtraction.num_threads', '--SiftExtraction.num_threads')
        match_gpu = select_flag(matching_help, '--FeatureMatching.use_gpu', '--SiftMatching.use_gpu')
        match_threads = select_flag(matching_help, '--FeatureMatching.num_threads', '--SiftMatching.num_threads')
        guided = select_flag(matching_help, '--FeatureMatching.guided_matching', '--SiftMatching.guided_matching')
        database = folder / 'database.db'
        def run(name, *command):
            execute(name, [colmap, *command], folder, environment, report, timeout=600)
        run('01_features_detail', 'feature_extractor', '--database_path', database,
            '--image_path', folder / 'images', '--ImageReader.camera_model', 'SIMPLE_RADIAL',
            '--ImageReader.single_camera', '1' if inputs['all_same_dimensions'] and inputs.get('all_same_camera_metadata', True) else '0',
            extract_gpu, '0', extract_threads, str(args.threads),
            '--SiftExtraction.max_num_features', '8192',
            select_flag(feature_help, '--SiftExtraction.estimate_affine_shape'), '1',
            select_flag(feature_help, '--SiftExtraction.domain_size_pooling'), '1', *mask_options)
        run('02_matching_guided', 'exhaustive_matcher', '--database_path', database,
            match_gpu, '0', match_threads, str(args.threads), guided, '1')
        with sqlite3.connect(database) as connection:
            report['features_per_image'] = [dict(image_id=r[0], keypoints=r[1]) for r in connection.execute('SELECT image_id, rows FROM keypoints ORDER BY image_id')]
            report['verified_pairs'] = connection.execute('SELECT COUNT(*) FROM two_view_geometries WHERE rows > 0').fetchone()[0]
        (folder / 'sparse').mkdir()
        run('03_sparse', 'mapper', '--database_path', database, '--image_path', folder / 'images',
            '--output_path', folder / 'sparse', '--Mapper.num_threads', str(args.threads))
        models = []
        for image_file in (folder / 'sparse').glob('*/images.bin'):
            with image_file.open('rb') as stream:
                models.append(struct.unpack('<Q', stream.read(8))[0])
        report['registered_images'] = max(models, default=0)
        report['input_images'] = inputs['image_count']
        report['eligible_for_dense'] = report['registered_images'] >= max(6, (inputs['image_count'] * 8 + 9) // 10)
        report['status'] = 'sparse_registered' if report['eligible_for_dense'] else 'insufficient_registration'
    except Exception as error:
        report['status'] = 'failed'
        report['error'] = str(error)
        report['eligible_for_dense'] = False
    finally:
        report['seconds'] = round(time.monotonic() - started, 3)
        save_json(folder / 'report.json', report)
    print(json.dumps({k: v for k, v in report.items() if k not in ('steps', 'feature_masks')}, ensure_ascii=False, indent=2))
    return 0 if report.get('eligible_for_dense') else 1


if __name__ == '__main__':
    raise SystemExit(main())
