import hashlib
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from report_sfm import audit, match_graph, registered_names


def database(path):
    with sqlite3.connect(path) as connection:
        connection.execute('CREATE TABLE images(image_id INTEGER, name TEXT)')
        connection.execute('CREATE TABLE two_view_geometries(pair_id INTEGER, rows INTEGER)')
        connection.executemany('INSERT INTO images VALUES(?, ?)', [(1, 'a.jpg'), (10, 'b.jpg'), (25, 'c.jpg')])
        connection.execute('INSERT INTO two_view_geometries VALUES(?, ?)', (1 * 2147483647 + 10, 80))


def test_colmap_image_text_handles_spaces_and_empty_observations(tmp_path):
    path = tmp_path / 'images.txt'
    path.write_text('# Header\n1 1 0 0 0 0 0 0 1 first photo.jpg\n\n10 1 0 0 0 0 0 0 1 second.jpg\n10 20 -1\n')
    assert registered_names(path) == ['first photo.jpg', 'second.jpg']


def test_truncated_pose_observation_pair_is_rejected(tmp_path):
    path = tmp_path / 'images.txt'
    path.write_text('1 1 0 0 0 0 0 0 1 photo.jpg\n')
    with pytest.raises(ValueError, match='Truncated'):
        registered_names(path)


def test_graph_accepts_noncontiguous_ids_and_keeps_source_database_bytes(tmp_path):
    path = tmp_path / 'database.db'
    database(path)
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    result = match_graph(path)
    assert result['match_components'] == [['a.jpg', 'b.jpg'], ['c.jpg']]
    assert result['isolated_images'] == ['c.jpg']
    assert result['verified_pairs'][0]['inlier_matches'] == 80
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before


def test_unknown_pair_ids_fail_instead_of_becoming_false_connections(tmp_path):
    path = tmp_path / 'database.db'
    database(path)
    with sqlite3.connect(path) as connection:
        connection.execute('INSERT INTO two_view_geometries VALUES(?, ?)', (1 * 2147483647 + 99, 20))
    with pytest.raises(ValueError, match='unknown image'):
        match_graph(path)


def test_no_sparse_model_cannot_pass_and_existing_output_is_preserved(tmp_path):
    run = tmp_path / 'run'
    run.mkdir()
    database(run / 'database.db')
    output = tmp_path / 'audit'
    result = audit(run, output)
    assert result['largest_registered_model'] == 0
    assert result['registration_gate_passed'] is False
    assert result['glb_created_by_audit'] is False
    original = (output / 'sfm_audit.json').read_bytes()
    with pytest.raises(FileExistsError):
        audit(run, output)
    assert (output / 'sfm_audit.json').read_bytes() == original
