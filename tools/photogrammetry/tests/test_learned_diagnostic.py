from pathlib import Path
import sqlite3
import sys
import hashlib
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from diagnose_learned import clone_features_database


def database(path):
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE keypoints(image_id INTEGER, data BLOB)')
        db.execute('CREATE TABLE descriptors(image_id INTEGER, data BLOB)')
        db.execute('CREATE TABLE matches(pair_id INTEGER)')
        db.execute('CREATE TABLE two_view_geometries(pair_id INTEGER)')
        db.execute('INSERT INTO keypoints VALUES(1,?)',(b'original keypoints',))
        db.execute('INSERT INTO descriptors VALUES(1,?)',(b'original descriptors',))
        db.execute('INSERT INTO matches VALUES(123)')
        db.execute('INSERT INTO two_view_geometries VALUES(123)')


def test_rematching_preserves_source_and_features_but_clears_pairs_in_new_copy(tmp_path):
    source=tmp_path/'original.db';target=tmp_path/'new.db';database(source)
    before=hashlib.sha256(source.read_bytes()).hexdigest()
    assert clone_features_database(source,target)==before
    assert hashlib.sha256(source.read_bytes()).hexdigest()==before
    with sqlite3.connect(source) as db:assert db.execute('SELECT COUNT(*) FROM matches').fetchone()[0]==1
    with sqlite3.connect(target) as db:
        assert db.execute('SELECT data FROM descriptors').fetchone()[0]==b'original descriptors'
        assert db.execute('SELECT data FROM keypoints').fetchone()[0]==b'original keypoints'
        assert db.execute('SELECT COUNT(*) FROM matches').fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM two_view_geometries').fetchone()[0]==0


def test_existing_diagnostic_database_is_never_overwritten(tmp_path):
    source=tmp_path/'source.db';target=tmp_path/'existing.db';database(source);target.write_bytes(b'keep')
    with pytest.raises(FileExistsError):clone_features_database(source,target)
    assert target.read_bytes()==b'keep'
