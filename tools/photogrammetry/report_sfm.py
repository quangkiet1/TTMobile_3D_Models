"""Audit existing COLMAP matches/models read-only; never publishes a GLB or modifies a run."""
import argparse
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess

from probe import find_binary, tool_environment
from support import save_json


def registered_names(path):
    """Read COLMAP's alternating pose/observation lines, preserving spaces in names."""
    lines = path.read_text(encoding='utf-8').splitlines()
    result = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line or line.startswith('#'):
            index += 1
            continue
        fields = line.split(maxsplit=9)
        if len(fields) != 10 or index + 1 >= len(lines):
            raise ValueError('Truncated COLMAP image pose/observation pair')
        int(fields[0])
        int(fields[8])
        if not all(math.isfinite(float(v)) for v in fields[1:8]):
            raise ValueError('Non-finite camera pose')
        result.append(fields[9])
        index += 2
    return result


def match_graph(database):
    with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as connection:
        images = dict(connection.execute('SELECT image_id, name FROM images'))
        pairs = []
        adjacency = {name: set() for name in images.values()}
        for pair_id, count in connection.execute('SELECT pair_id, rows FROM two_view_geometries WHERE rows > 0 ORDER BY rows DESC'):
            first, second = divmod(pair_id, 2147483647)
            if first not in images or second not in images:
                raise ValueError('Match references an unknown image ID')
            a, b = images[first], images[second]
            adjacency[a].add(b)
            adjacency[b].add(a)
            pairs.append({'first': a, 'second': b, 'inlier_matches': count})
    components = []
    remaining = set(adjacency)
    while remaining:
        pending = [min(remaining)]
        component = set()
        while pending:
            image = pending.pop()
            if image in component:
                continue
            component.add(image)
            pending.extend(adjacency[image] - component)
        remaining -= component
        components.append(sorted(component))
    return {
        'image_count': len(images), 'verified_pairs': pairs,
        'isolated_images': sorted(name for name, peers in adjacency.items() if not peers),
        'match_components': sorted(components, key=lambda c: (-len(c), c)),
    }


def audit(run, output):
    database = run / 'database.db'
    if not database.is_file():
        raise ValueError('The run has no COLMAP database.db')
    graph = match_graph(database)
    output.mkdir(parents=True, exist_ok=False)
    models = []
    converter = None
    for model in sorted((run / 'sparse').glob('*')):
        if not model.is_dir() or not (model / 'images.bin').is_file():
            continue
        converter = converter or find_binary('colmap', 'colmap.exe')
        target = output / ('model_' + model.name)
        target.mkdir()
        command = [str(converter), 'model_converter', '--input_path', str(model),
                   '--output_path', str(target), '--output_type', 'TXT']
        result = subprocess.run(command, env=tool_environment(), capture_output=True, timeout=60,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        (target / 'convert.log').write_bytes(result.stdout + result.stderr)
        if result.returncode:
            raise RuntimeError('Cannot export sparse model; see convert.log')
        names = registered_names(target / 'images.txt')
        if len(names) != len(set(names)) or any(name not in {p for c in graph['match_components'] for p in c} for name in names):
            raise ValueError('Sparse model contains duplicate or unknown image names')
        points = [line for line in (target / 'points3D.txt').read_text(encoding='utf-8').splitlines()
                  if line.strip() and not line.startswith('#')]
        errors = [float(line.split()[7]) for line in points]
        models.append({'model': model.name, 'registered_images': len(names), 'images': sorted(names),
                       'sparse_points': len(points),
                       'mean_reprojection_error_px': sum(errors) / len(errors) if errors else None,
                       'conversion_command': command})
    largest = max((model['registered_images'] for model in models), default=0)
    required = max(6, math.ceil(graph['image_count'] * 0.8))
    result = {
        'kind': 'capture_geometry_audit', 'source_run': str(run),
        **graph, 'models': models, 'largest_registered_model': largest,
        'required_registered_for_current_pipeline': required,
        'registration_gate_passed': largest >= required,
        'glb_created_by_audit': False,
        'notes': [
            'Verified matches are not proof of correct matches on the target object.',
            'Separate models must not be added together to claim one complete reconstruction.',
            'Registration alone is not proof of a valid mesh, texture or object-only output.',
            'Source database, images and models were read only; converted text goes to the new output.',
        ],
    }
    save_json(output / 'sfm_audit.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True, help='New folder; existing output is refused')
    args = parser.parse_args()
    result = audit(args.run_dir.resolve(), args.output_dir.resolve())
    print(json.dumps({key: result[key] for key in (
        'image_count', 'isolated_images', 'largest_registered_model',
        'required_registered_for_current_pipeline', 'registration_gate_passed',
    )}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
